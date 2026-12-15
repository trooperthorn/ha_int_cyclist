"""Binary sensor platform for Cyclist."""
from __future__ import annotations

from datetime import date
import logging

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .cycle_math import calculate_cycle_day, calculate_days_until_next_period, is_period_active
from .storage import CyclistData

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary sensor platform."""
    cyclist_data: CyclistData = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        [
            PeriodActiveSensor(cyclist_data, entry.entry_id, entry.title),
            PeriodSoonSensor(cyclist_data, entry.entry_id, entry.title),
        ]
    )


class PeriodActiveSensor(BinarySensorEntity):
    """Binary sensor for ongoing period."""

    _attr_has_entity_name = True
    _attr_translation_key = "period_active"
    _attr_icon = "mdi:water"

    def __init__(self, data: CyclistData, entry_id: str, name: str) -> None:
        """Initialize the sensor."""
        self.cyclist_data = data
        self._attr_unique_id = f"{entry_id}_period_active"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry_id)},
            "name": name,
        }

    async def async_added_to_hass(self) -> None:
        """When entity is added to hass."""
        self.async_on_remove(
            self.cyclist_data.add_listener(self.async_write_ha_state)
        )

    @property
    def is_on(self) -> bool | None:
        """Return true if period is currently active."""
        last_start = self.cyclist_data.last_period_start
        if not last_start:
            return None
        cycle_day = calculate_cycle_day(date.today(), last_start)
        return is_period_active(cycle_day, self.cyclist_data.period_duration)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        if not self.cyclist_data.last_period_start:
            return {"status": "no data — call cyclist.log_period_start"}
        return {}


class PeriodSoonSensor(PeriodActiveSensor):
    """On during the set number of days before the predicted next period."""

    _attr_translation_key = "period_soon"
    _attr_icon = "mdi:calendar-alert"

    def __init__(self, data: CyclistData, entry_id: str, name: str) -> None:
        """Initialize the sensor."""
        super().__init__(data, entry_id, name)
        self._attr_unique_id = f"{entry_id}_period_soon"

    @property
    def is_on(self) -> bool | None:
        """Return true when the next period is due within the window."""
        last_start = self.cyclist_data.last_period_start
        if not last_start:
            return None
        days = calculate_days_until_next_period(date.today(), last_start, self.cyclist_data.cycle_length)
        return 1 <= days <= self.cyclist_data.period_soon_days

    @property
    def extra_state_attributes(self) -> dict[str, str | int]:
        return {**super().extra_state_attributes, "days_before": self.cyclist_data.period_soon_days}
