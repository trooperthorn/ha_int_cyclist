"""Services act on one config entry."""
from datetime import date

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cyclist.const import DOMAIN

START = "2026-12-01"


async def _add_entry(hass, title):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        data={"cycle_length": 28, "period_duration": 5, "last_period_start": START, "goal": "track"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def setup_deps(hass):
    # The frontend component needs the hass_frontend package, which the test
    # harness does not install; stand in for the part the integration uses.
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *args: None, [])
    assert await async_setup_component(hass, "http", {})


def _data(hass, entry):
    return hass.data[DOMAIN][entry.entry_id]


@pytest.mark.parametrize(
    ("service", "data", "check"),
    [
        ("log_period_start", {"date": "2026-12-10"}, lambda d: d.last_period_start == date(2026, 12, 10)),
        ("update_settings", {"cycle_length": 30}, lambda d: d.cycle_length == 30),
        ("log_symptom", {"symptom": "cramps"}, lambda d: "cramps" in d.symptoms),
        ("log_bbt", {"value": 97.5, "date": "2026-12-10"}, lambda d: d.daily_logs.get("2026-12-10", {}).get("bbt") == 97.5),
        ("log_cm", {"value": "dry", "date": "2026-12-10"}, lambda d: d.daily_logs.get("2026-12-10", {}).get("cm") == "dry"),
        ("log_lh", {"value": "positive", "date": "2026-12-10"}, lambda d: d.daily_logs.get("2026-12-10", {}).get("lh") == "positive"),
    ],
)
async def test_service_targets_one_entry(hass, setup_deps, service, data, check):
    alice = await _add_entry(hass, "Alice")
    bob = await _add_entry(hass, "Bob")

    await hass.services.async_call(
        DOMAIN, service, {"config_entry_id": alice.entry_id, **data}, blocking=True
    )

    assert check(_data(hass, alice))
    assert not check(_data(hass, bob))


async def test_no_entry_given_with_several_entries_is_an_error(hass, setup_deps):
    alice = await _add_entry(hass, "Alice")
    bob = await _add_entry(hass, "Bob")

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "log_period_start", {"date": "2026-12-10"}, blocking=True
        )

    assert _data(hass, alice).last_period_start == date.fromisoformat(START)
    assert _data(hass, bob).last_period_start == date.fromisoformat(START)


async def test_no_entry_given_with_one_entry_uses_it(hass, setup_deps):
    alice = await _add_entry(hass, "Alice")

    await hass.services.async_call(
        DOMAIN, "log_period_start", {"date": "2026-12-10"}, blocking=True
    )

    assert _data(hass, alice).last_period_start == date(2026, 12, 10)
