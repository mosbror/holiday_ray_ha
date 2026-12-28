"""Shared fixtures."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.holiday_ray.const import (
    API_URL,
    CONF_API_KEY,
    CONF_COUNTRY,
    CONF_LANGUAGE,
    CONF_TIMEZONE,
    DOMAIN,
)

BASE = API_URL
KEY = "hrk_test_placeholder"  # placeholder, not a real key

COUNTRIES = {
    "countries": [
        {
            "code": "SE",
            "timezone": "Europe/Stockholm",
            "languages": ["sv", "en"],
            "default_language": "sv",
            "first_year": 1953,
            "last_year": 2100,
        },
        {
            "code": "FI",
            "timezone": "Europe/Helsinki",
            "languages": ["fi", "sv", "en"],
            "default_language": "fi",
            "first_year": 2000,
            "last_year": 2100,
        },
        {
            "code": "DE",
            "timezone": "Europe/Berlin",
            "languages": ["de", "en"],
            "default_language": "de",
            "first_year": 2000,
            "last_year": 2100,
            "regions": [{"code": "BY", "name": "Bavaria"}, {"code": "BE", "name": "Berlin"}],
        },
    ]
}
USAGE = {
    "plan": {
        "name": "Free",
        "monthly_requests": 300,
        "max_keys": 1,
        "endpoints": ["dates", "next"],
    },
    "usage": {
        "period": "2026-12",
        "used": 1,
        "remaining": 299,
        "resets_at": "2027-01-01T00:00:00+00:00",
    },
}
CHRISTMAS_EVE = {
    "id": "christmas_eve",
    "date": "2026-12-24",
    "observed_date": None,
    "name": "Christmas Eve",
    "names": {"sv": "Julafton", "en": "Christmas Eve"},
    "type": "eve",
    "is_public_holiday": False,
    "is_day_off": True,
}
DATE_RESPONSE = {
    "country": "SE",
    "date": "2026-12-24",
    "weekday": 4,
    "is_weekend": False,
    "is_public_holiday": False,
    "is_day_off": True,
    "holidays": [CHRISTMAS_EVE],
    "day_off_in_lieu_of": [],
}
NEXT_RESPONSE = {
    "country": "SE",
    "from": "2026-12-24",
    "holiday": {
        **CHRISTMAS_EVE,
        "id": "christmas_day",
        "date": "2026-12-25",
        "name": "Christmas Day",
        "type": "public_holiday",
        "is_public_holiday": True,
    },
}
COUNTED_HEADERS = {"X-RateLimit-Remaining": "298"}


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Allow loading custom_components in every test."""


@pytest.fixture
def mock_api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Happy-path API, with today = 2026-12-24 in Sweden."""
    aioclient_mock.get(f"{BASE}/countries", json=COUNTRIES)
    aioclient_mock.get(f"{BASE}/usage", json=USAGE)
    aioclient_mock.get(f"{BASE}/se/dates/2026-12-24", json=DATE_RESPONSE, headers=COUNTED_HEADERS)
    aioclient_mock.get(f"{BASE}/se/holidays/next", json=NEXT_RESPONSE, headers=COUNTED_HEADERS)
    return aioclient_mock


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """A configured Swedish entry."""
    e = MockConfigEntry(
        domain=DOMAIN,
        unique_id="se",
        title="Holiday-Ray SE",
        data={
            CONF_API_KEY: KEY,
            CONF_COUNTRY: "SE",
            CONF_LANGUAGE: "en",
            CONF_TIMEZONE: "Europe/Stockholm",
        },
    )
    e.add_to_hass(hass)
    return e
