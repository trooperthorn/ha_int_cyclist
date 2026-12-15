"""The Cyclist integration."""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_get_config_entry
from homeassistant.helpers.typing import ConfigType

from .const import (
    DOMAIN, 
    CONF_CYCLE_LENGTH, 
    CONF_PERIOD_DURATION, 
    CONF_LAST_PERIOD_START, 
    CONF_GOAL,
    CONF_CYCLE_LENGTH_MODE,
    CONF_PERIOD_SOON_DAYS,
    CYCLE_LENGTH_FIXED,
    CYCLE_LENGTH_LEARNED,
    DEFAULT_GOAL,
    SYMPTOMS,
    ATTR_BBT,
    ATTR_CM,
    ATTR_LH,
    CM_TYPES,
    LH_RESULTS,
)
from .storage import CyclistData

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.CALENDAR]

SERVICE_LOG_PERIOD_START = "log_period_start"
SERVICE_REMOVE_PERIOD_START = "remove_period_start"
SERVICE_UPDATE_SETTINGS = "update_settings"
SERVICE_LOG_SYMPTOM = "log_symptom"
SERVICE_LOG_BBT = "log_bbt"
SERVICE_LOG_CM = "log_cm"
SERVICE_LOG_LH = "log_lh"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

TARGET_SCHEMA = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}


def _target_data(hass: HomeAssistant, call: ServiceCall) -> CyclistData:
    """Return the data of the entry a service call targets.

    Without config_entry_id this is the only loaded entry; with several
    loaded entries the call is rejected instead of updating them all.
    """
    entry = async_get_config_entry(hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID))
    return hass.data[DOMAIN][entry.entry_id]

CARD_URL = "/cyclist/cyclist-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and load it on every dashboard."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(Path(__file__).parent / "www" / "cyclist-card.js"), False)]
    )
    add_extra_js_url(hass, CARD_URL)
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Cyclist from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    # Pass entry_id to storage for isolation
    cyclist_data = CyclistData(hass, entry.entry_id)
    await cyclist_data.async_load()

    # Apply settings from config entry or options
    cycle_length = entry.options.get(CONF_CYCLE_LENGTH, entry.data.get(CONF_CYCLE_LENGTH, 28))
    period_duration = entry.options.get(CONF_PERIOD_DURATION, entry.data.get(CONF_PERIOD_DURATION, 5))
    goal = entry.options.get(CONF_GOAL, entry.data.get(CONF_GOAL, DEFAULT_GOAL))
    
    # Get last period start
    last_start_val = entry.options.get(CONF_LAST_PERIOD_START)
    if not last_start_val:
        last_start_val = entry.data.get(CONF_LAST_PERIOD_START)
        
    if last_start_val and not cyclist_data.period_starts:
        if isinstance(last_start_val, str):
            last_start_date = date.fromisoformat(last_start_val)
        else:
            last_start_date = last_start_val
        await cyclist_data.async_add_period_start(last_start_date)
    
    # Stored settings win after the first start, so changes made by
    # update_settings survive a restart; the options form applies its own.
    if cyclist_data.is_new:
        await cyclist_data.async_set_settings(
            cycle_length, period_duration, goal, entry.options.get(CONF_CYCLE_LENGTH_MODE)
        )

    hass.data[DOMAIN][entry.entry_id] = cyclist_data

    entry.async_on_unload(entry.add_update_listener(update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register services
    if not hass.services.has_service(DOMAIN, SERVICE_LOG_PERIOD_START):
        async def handle_log_period_start(call: ServiceCall) -> None:
            log_date = call.data.get("date", date.today())
            if log_date > date.today():
                raise ValueError("Cannot log a period start in the future")
            
            data = _target_data(hass, call)
            await data.async_add_period_start(log_date)

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_PERIOD_START,
            handle_log_period_start,
            schema=vol.Schema({vol.Optional("date"): cv.date, **TARGET_SCHEMA}),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_REMOVE_PERIOD_START):
        async def handle_remove_period_start(call: ServiceCall) -> None:
            await _target_data(hass, call).async_remove_period_start(call.data["date"])

        hass.services.async_register(
            DOMAIN,
            SERVICE_REMOVE_PERIOD_START,
            handle_remove_period_start,
            schema=vol.Schema({vol.Required("date"): cv.date, **TARGET_SCHEMA}),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_UPDATE_SETTINGS):
        async def handle_update_settings(call: ServiceCall) -> None:
            data = _target_data(hass, call)
            c_len = call.data.get("cycle_length", data.configured_cycle_length)
            p_dur = call.data.get("period_duration", data.period_duration)
            goal_val = call.data.get("goal", data.goal)
            if c_len <= p_dur:
                return
            await data.async_set_settings(
                c_len, p_dur, goal_val, call.data.get(CONF_CYCLE_LENGTH_MODE), call.data.get(CONF_PERIOD_SOON_DAYS)
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_UPDATE_SETTINGS,
            handle_update_settings,
            schema=vol.Schema({
                **TARGET_SCHEMA,
                vol.Optional("cycle_length"): vol.All(vol.Coerce(int), vol.Range(min=15, max=60)),
                vol.Optional("period_duration"): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
                vol.Optional("goal"): vol.In(["track", "avoid", "plan"]),
                vol.Optional(CONF_CYCLE_LENGTH_MODE): vol.In([CYCLE_LENGTH_FIXED, CYCLE_LENGTH_LEARNED]),
                vol.Optional(CONF_PERIOD_SOON_DAYS): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
            }),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_LOG_SYMPTOM):
        async def handle_log_symptom(call: ServiceCall) -> None:
            symptom = call.data["symptom"]
            data = _target_data(hass, call)
            await data.async_log_symptom(symptom)

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_SYMPTOM,
            handle_log_symptom,
            schema=vol.Schema({vol.Required("symptom"): vol.In(SYMPTOMS), **TARGET_SCHEMA}),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_LOG_BBT):
        async def handle_log_bbt(call: ServiceCall) -> None:
            log_date = call.data.get("date", date.today())
            value = call.data["value"]
            data = _target_data(hass, call)
            await data.async_log_daily_data(log_date, ATTR_BBT, value)

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_BBT,
            handle_log_bbt,
            schema=vol.Schema({
                **TARGET_SCHEMA,
                vol.Required("value"): vol.Coerce(float),
                vol.Optional("date"): cv.date,
            }),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_LOG_CM):
        async def handle_log_cm(call: ServiceCall) -> None:
            log_date = call.data.get("date", date.today())
            value = call.data["value"]
            data = _target_data(hass, call)
            await data.async_log_daily_data(log_date, ATTR_CM, value)

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_CM,
            handle_log_cm,
            schema=vol.Schema({
                **TARGET_SCHEMA,
                vol.Required("value"): vol.In(CM_TYPES),
                vol.Optional("date"): cv.date,
            }),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_LOG_LH):
        async def handle_log_lh(call: ServiceCall) -> None:
            log_date = call.data.get("date", date.today())
            value = call.data["value"]
            data = _target_data(hass, call)
            await data.async_log_daily_data(log_date, ATTR_LH, value)

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_LH,
            handle_log_lh,
            schema=vol.Schema({
                **TARGET_SCHEMA,
                vol.Required("value"): vol.In(LH_RESULTS),
                vol.Optional("date"): cv.date,
            }),
        )

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    if not hass.data[DOMAIN]:
        hass.services.async_remove(DOMAIN, SERVICE_LOG_PERIOD_START)
        hass.services.async_remove(DOMAIN, SERVICE_REMOVE_PERIOD_START)
        hass.services.async_remove(DOMAIN, SERVICE_UPDATE_SETTINGS)
        hass.services.async_remove(DOMAIN, SERVICE_LOG_SYMPTOM)
        hass.services.async_remove(DOMAIN, SERVICE_LOG_BBT)
        hass.services.async_remove(DOMAIN, SERVICE_LOG_CM)
        hass.services.async_remove(DOMAIN, SERVICE_LOG_LH)

    return unload_ok

async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update."""
    cyclist_data: CyclistData = hass.data[DOMAIN][entry.entry_id]
    
    cycle_length = entry.options.get(CONF_CYCLE_LENGTH, entry.data.get(CONF_CYCLE_LENGTH, 28))
    period_duration = entry.options.get(CONF_PERIOD_DURATION, entry.data.get(CONF_PERIOD_DURATION, 5))
    goal = entry.options.get(CONF_GOAL, entry.data.get(CONF_GOAL, DEFAULT_GOAL))
    
    # Handle date from options
    last_start_val = entry.options.get(CONF_LAST_PERIOD_START)
    if last_start_val:
        if isinstance(last_start_val, str):
            last_start_date = date.fromisoformat(last_start_val)
        else:
            last_start_date = last_start_val
        await cyclist_data.async_add_period_start(last_start_date)
    
    await cyclist_data.async_set_settings(
        cycle_length,
        period_duration,
        goal,
        entry.options.get(CONF_CYCLE_LENGTH_MODE),
        entry.options.get(CONF_PERIOD_SOON_DAYS),
    )
