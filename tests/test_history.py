"""Period start history, learned cycle length and storage migration."""
from datetime import date

import pytest
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cyclist.const import DOMAIN, STORAGE_KEY

ENTRY_START = "2026-12-01"


@pytest.fixture
async def setup_deps(hass):
    # The frontend component needs the hass_frontend package, which the test
    # harness does not install; stand in for the part the integration uses.
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *args: None, [])
    assert await async_setup_component(hass, "http", {})


def _entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Alice",
        entry_id="alice",
        data={"cycle_length": 28, "period_duration": 5, "last_period_start": ENTRY_START, "goal": "track"},
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.data[DOMAIN][entry.entry_id]


async def test_log_period_start_keeps_history(hass, setup_deps):
    data = await _setup(hass, _entry(hass))
    for day in ("2026-10-05", "2026-11-03"):
        await hass.services.async_call(DOMAIN, "log_period_start", {"date": day}, blocking=True)

    assert data.period_starts == ["2026-10-05", "2026-11-03", ENTRY_START]
    assert data.last_period_start == date(2026, 12, 1)


async def test_remove_period_start(hass, setup_deps):
    data = await _setup(hass, _entry(hass))
    await hass.services.async_call(DOMAIN, "log_period_start", {"date": "2026-11-03"}, blocking=True)
    await hass.services.async_call(DOMAIN, "remove_period_start", {"date": ENTRY_START}, blocking=True)

    assert data.period_starts == ["2026-11-03"]
    assert data.last_period_start == date(2026, 11, 3)


async def test_learned_mode_uses_history(hass, setup_deps):
    data = await _setup(hass, _entry(hass))
    for day in ("2026-10-01", "2026-10-31"):
        await hass.services.async_call(DOMAIN, "log_period_start", {"date": day}, blocking=True)
    # Intervals 30 and 31 -> 30.5 rounds to 30 (banker's rounding is fine either way).
    assert data.cycle_length == 28

    await hass.services.async_call(DOMAIN, "update_settings", {"cycle_length_mode": "learned"}, blocking=True)
    assert data.cycle_length in (30, 31)
    assert data.configured_cycle_length == 28


async def test_restart_keeps_logged_start(hass, setup_deps, hass_storage):
    entry = _entry(hass)
    hass_storage[f"{STORAGE_KEY}_alice"] = {
        "version": 1,
        "minor_version": 2,
        "key": f"{STORAGE_KEY}_alice",
        "data": {
            "version": 1,
            "last_period_start": "2026-12-10",
            "period_starts": ["2026-12-10"],
            "settings": {"cycle_length": 28, "period_duration": 5, "goal": "track", "cycle_length_mode": "fixed"},
            "symptoms": {},
            "daily_logs": {},
        },
    }
    data = await _setup(hass, entry)

    # The config entry still says 2026-12-01; the logged 2026-12-10 must win.
    assert data.last_period_start == date(2026, 12, 10)
    assert data.period_starts == ["2026-12-10"]


async def test_migrates_v1_1_storage(hass, setup_deps, hass_storage):
    entry = _entry(hass)
    hass_storage[f"{STORAGE_KEY}_alice"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{STORAGE_KEY}_alice",
        "data": {
            "version": 1,
            "last_period_start": "2026-11-20",
            "settings": {"cycle_length": 30, "period_duration": 4, "goal": "avoid"},
            "symptoms": {"cramps": "2026-11-21T08:00:00"},
            "daily_logs": {"2026-11-22": {"bbt": 97.1}},
        },
    }
    data = await _setup(hass, entry)
    await hass.async_block_till_done()

    assert data.period_starts == ["2026-11-20"]
    assert data.last_period_start == date(2026, 11, 20)
    assert data.symptoms == {"cramps": "2026-11-21T08:00:00"}
    assert data.daily_logs == {"2026-11-22": {"bbt": 97.1}}
    saved = hass_storage[f"{STORAGE_KEY}_alice"]
    assert saved["minor_version"] == 2
    assert saved["data"]["last_period_start"] == "2026-11-20"
    assert saved["data"]["settings"]["cycle_length_mode"] == "fixed"
