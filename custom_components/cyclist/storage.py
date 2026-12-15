"""Storage layer for Cyclist."""
from __future__ import annotations

import logging
from typing import Any, TypedDict, cast
from datetime import date, datetime

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    CYCLE_LENGTH_FIXED,
    DEFAULT_PERIOD_SOON_DAYS,
    CYCLE_LENGTH_LEARNED,
    GOAL_TRACK,
    STORAGE_KEY,
    STORAGE_MINOR_VERSION,
    STORAGE_VERSION,
)
from .cycle_math import learned_cycle_length

_LOGGER = logging.getLogger(__name__)

class CyclistSettings(TypedDict):
    cycle_length: int
    period_duration: int
    goal: str
    cycle_length_mode: str

class CyclistStorageData(TypedDict):
    version: int
    # Kept equal to the newest of period_starts so older releases still read it.
    last_period_start: str | None
    period_starts: list[str]
    settings: CyclistSettings
    symptoms: dict[str, str] # symptom_name -> iso_timestamp
    daily_logs: dict[str, dict[str, Any]] # date_str -> {bbt, cm, lh}

class CyclistStore(Store):
    """Store that migrates older Cyclist data."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        """1.1 to 1.2: seed the period start history from the single start."""
        if old_minor_version < 2:
            last = old_data.get("last_period_start")
            old_data["period_starts"] = [last] if last else []
            old_data.setdefault("settings", {})["cycle_length_mode"] = CYCLE_LENGTH_FIXED
        return old_data


class CyclistData:
    """Manages Cyclist data."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Initialize."""
        self.hass = hass
        # Unique storage key per instance
        self.store = CyclistStore(
            hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry_id}", minor_version=STORAGE_MINOR_VERSION
        )
        self.data: CyclistStorageData | None = None
        # True when no stored data existed, so settings come from the config entry.
        self.is_new = False
        self._listeners: list[callable] = []

    async def async_load(self) -> None:
        """Load data from storage."""
        data = await self.store.async_load()
        self.is_new = data is None
        if data is None:
            self.data = {
                "version": STORAGE_VERSION,
                "last_period_start": None,
                "period_starts": [],
                "settings": {
                    "cycle_length": 28,
                    "period_duration": 5,
                    "goal": GOAL_TRACK,
                    "cycle_length_mode": CYCLE_LENGTH_FIXED,
                },
                "symptoms": {},
                "daily_logs": {}
            }
            await self.async_save()
        else:
            self.data = cast(CyclistStorageData, data)
            # Migration/Defaults
            if "goal" not in self.data["settings"]:
                self.data["settings"]["goal"] = GOAL_TRACK
            if "symptoms" not in self.data:
                self.data["symptoms"] = {}
            if "daily_logs" not in self.data:
                self.data["daily_logs"] = {}

    async def async_save(self) -> None:
        """Save data to storage."""
        if self.data is not None:
            await self.store.async_save(self.data)
            self._notify_listeners()

    def add_listener(self, listener: callable) -> callable:
        """Add a listener."""
        self._listeners.append(listener)
        def remove_listener():
            if listener in self._listeners:
                self._listeners.remove(listener)
        return remove_listener

    def _notify_listeners(self) -> None:
        """Notify listeners of changes."""
        for listener in self._listeners:
            listener()

    @property
    def last_period_start(self) -> date | None:
        """Get last period start date."""
        if self.data and self.data["last_period_start"]:
            return date.fromisoformat(self.data["last_period_start"])
        return None

    @property
    def period_starts(self) -> list[str]:
        """Logged period starts, oldest first."""
        return list(self.data.get("period_starts", [])) if self.data else []

    @property
    def configured_cycle_length(self) -> int:
        """Cycle length set by the user."""
        return self.data["settings"]["cycle_length"] if self.data else 28

    @property
    def cycle_length_mode(self) -> str:
        """Whether the cycle length is fixed or learned from history."""
        return self.data["settings"].get("cycle_length_mode", CYCLE_LENGTH_FIXED) if self.data else CYCLE_LENGTH_FIXED

    @property
    def period_soon_days(self) -> int:
        """Days before the predicted start that count as coming soon."""
        return self.data["settings"].get("period_soon_days", DEFAULT_PERIOD_SOON_DAYS) if self.data else DEFAULT_PERIOD_SOON_DAYS

    @property
    def learned_cycle_length(self) -> int | None:
        """Cycle length learned from the period start history, if any."""
        return learned_cycle_length(self.period_starts)

    @property
    def cycle_length(self) -> int:
        """Cycle length used for predictions."""
        if self.cycle_length_mode == CYCLE_LENGTH_LEARNED and (learned := self.learned_cycle_length):
            return learned
        return self.configured_cycle_length

    @property
    def period_duration(self) -> int:
        """Get period duration."""
        return self.data["settings"]["period_duration"] if self.data else 5

    @property
    def goal(self) -> str:
        """Get goal."""
        return self.data["settings"].get("goal", GOAL_TRACK) if self.data else GOAL_TRACK

    @property
    def symptoms(self) -> dict[str, str]:
        """Get logged symptoms."""
        return self.data.get("symptoms", {}) if self.data else {}

    def _set_period_starts(self, starts: set[str]) -> None:
        self.data["period_starts"] = sorted(starts)
        self.data["last_period_start"] = self.data["period_starts"][-1] if starts else None

    async def async_add_period_start(self, new_date: date) -> None:
        """Add a period start to the history."""
        if self.data:
            self._set_period_starts(set(self.period_starts) | {new_date.isoformat()})
            await self.async_save()

    async def async_remove_period_start(self, old_date: date) -> None:
        """Remove a period start from the history."""
        if self.data:
            self._set_period_starts(set(self.period_starts) - {old_date.isoformat()})
            await self.async_save()

    async def async_set_settings(
        self, cycle_length: int, period_duration: int, goal: str | None = None, cycle_length_mode: str | None = None,
        period_soon_days: int | None = None,
    ) -> None:
        """Set settings."""
        if self.data:
            self.data["settings"]["cycle_length"] = cycle_length
            self.data["settings"]["period_duration"] = period_duration
            if goal:
                self.data["settings"]["goal"] = goal
            if cycle_length_mode:
                self.data["settings"]["cycle_length_mode"] = cycle_length_mode
            if period_soon_days:
                self.data["settings"]["period_soon_days"] = period_soon_days
            await self.async_save()

    async def async_log_symptom(self, symptom: str) -> None:
        """Log a symptom with current timestamp."""
        if self.data:
            if "symptoms" not in self.data:
                self.data["symptoms"] = {}
            self.data["symptoms"][symptom] = datetime.now().isoformat()
            await self.async_save()

    @property
    def daily_logs(self) -> dict[str, dict[str, Any]]:
        """Get daily logs."""
        return self.data.get("daily_logs", {}) if self.data else {}

    async def async_log_daily_data(self, log_date: date, key: str, value: Any) -> None:
        """Log daily data for a specific date."""
        if not self.data:
            return
            
        date_str = log_date.isoformat()
        if "daily_logs" not in self.data:
            self.data["daily_logs"] = {}
            
        if date_str not in self.data["daily_logs"]:
            self.data["daily_logs"][date_str] = {}
            
        self.data["daily_logs"][date_str][key] = value
        await self.async_save()
