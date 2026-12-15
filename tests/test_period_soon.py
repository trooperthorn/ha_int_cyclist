"""The period coming soon binary sensor."""
from datetime import date, timedelta

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cyclist.const import DOMAIN

ENTITY = "binary_sensor.alice_period_coming_soon"


async def _setup(hass, days_since_start):
    # The frontend component needs the hass_frontend package, which the test
    # harness does not install; stand in for the part the integration uses.
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *args: None, [])
    assert await async_setup_component(hass, "http", {})
    start = (date.today() - timedelta(days=days_since_start)).isoformat()
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Alice",
        data={"cycle_length": 28, "period_duration": 5, "last_period_start": start, "goal": "track"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


# 28-day cycle: next start is 28 days after the last one.
@pytest.mark.parametrize(
    ("days_since_start", "expected"),
    [(10, "off"), (24, "off"), (25, "on"), (27, "on"), (28, "off"), (30, "off")],
)
async def test_default_window_is_three_days(hass, days_since_start, expected):
    await _setup(hass, days_since_start)
    state = hass.states.get(ENTITY)
    assert state.state == expected
    assert state.attributes["days_before"] == 3


async def test_window_is_configurable(hass):
    await _setup(hass, 22)
    assert hass.states.get(ENTITY).state == "off"

    await hass.services.async_call(DOMAIN, "update_settings", {"period_soon_days": 6}, blocking=True)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY)
    assert state.state == "on"
    assert state.attributes["days_before"] == 6
