"""Settings changed after setup survive a restart."""
import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cyclist.const import DOMAIN


@pytest.fixture
async def entry(hass):
    # The frontend component needs the hass_frontend package, which the test
    # harness does not install; stand in for the part the integration uses.
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *args: None, [])
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Alice",
        data={"cycle_length": 28, "period_duration": 5, "last_period_start": "2026-12-01", "goal": "track"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_update_settings_survives_reload(hass, entry):
    await hass.services.async_call(
        DOMAIN, "update_settings", {"cycle_length": 31, "period_duration": 6, "goal": "plan"}, blocking=True
    )

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    data = hass.data[DOMAIN][entry.entry_id]
    assert (data.cycle_length, data.period_duration, data.goal) == (31, 6, "plan")


async def test_options_form_shows_stored_values(hass, entry):
    await hass.services.async_call(DOMAIN, "update_settings", {"cycle_length": 31}, blocking=True)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults["cycle_length"] == 31


async def test_options_save_applies(hass, entry):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"cycle_length": 33, "period_duration": 5, "last_period_start": "2026-12-01", "goal": "avoid"},
    )
    await hass.async_block_till_done()

    data = hass.data[DOMAIN][entry.entry_id]
    assert (data.cycle_length, data.goal) == (33, "avoid")


async def test_options_form_shows_configured_length_in_learned_mode(hass, entry):
    for day in ("2026-10-01", "2026-10-31"):
        await hass.services.async_call(DOMAIN, "log_period_start", {"date": day}, blocking=True)
    await hass.services.async_call(DOMAIN, "update_settings", {"cycle_length_mode": "learned"}, blocking=True)
    assert hass.data[DOMAIN][entry.entry_id].cycle_length != 28

    result = await hass.config_entries.options.async_init(entry.entry_id)
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults["cycle_length"] == 28
    assert defaults["cycle_length_mode"] == "learned"
