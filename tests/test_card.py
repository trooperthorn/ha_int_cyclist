"""The integration serves the Lovelace card and loads it on dashboards."""
from http import HTTPStatus

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cyclist import CARD_URL
from custom_components.cyclist.const import DOMAIN


async def test_card_is_served(hass, hass_client):
    # The frontend component needs the hass_frontend package, which the test
    # harness does not install; stand in for the part the integration uses.
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *args: None, [])
    assert await async_setup_component(hass, "http", {})

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test",
        data={"cycle_length": 28, "period_duration": 5, "last_period_start": "2026-12-01", "goal": "track"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert CARD_URL in hass.data[DATA_EXTRA_MODULE_URL].urls
    client = await hass_client()
    resp = await client.get(CARD_URL)
    assert resp.status == HTTPStatus.OK
    assert "customElements.define('cyclist-card'" in await resp.text()
