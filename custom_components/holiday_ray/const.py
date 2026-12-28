"""Constants for the Holiday-Ray integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "holiday_ray"
NAME = "Holiday-Ray"

# Config entry data
CONF_API_KEY = "api_key"
CONF_COUNTRY = "country"
CONF_LANGUAGE = "language"
CONF_REGION = "region"
CONF_TIMEZONE = "timezone"

# Selector value for "no region": only the nationwide holidays.
REGION_NATIONWIDE = "nationwide"

# Options
CONF_NEXT_FILTER = "next_filter"

NEXT_FILTER_ANY = "any"
NEXT_FILTER_PUBLIC_HOLIDAY = "public_holiday"
NEXT_FILTER_DAY_OFF = "day_off"
NEXT_FILTERS = [NEXT_FILTER_ANY, NEXT_FILTER_PUBLIC_HOLIDAY, NEXT_FILTER_DAY_OFF]

API_URL = "https://api.holidayray.dev/v1"
# Where users sign up, log in and create API keys.
WEBSITE_URL = "https://holidayray.dev"

# Quota-aware refresh policy -------------------------------------------------
# One refresh per country-local day = 2 counted requests (dates + next).
# /usage and /countries are free and never counted by the API.
REFRESH_JITTER_SECONDS = 300  # spread load, stay clear of the midnight rollover
MIN_RETRY = timedelta(minutes=15)
MAX_RETRY = timedelta(hours=6)
MAX_RATE_LIMIT_WAIT = timedelta(hours=24)
REQUEST_TIMEOUT = 20

ATTR_HOLIDAY_NAME = "holiday_name"
ATTR_HOLIDAY_ID = "holiday_id"
ATTR_HOLIDAY_TYPE = "holiday_type"
ATTR_HOLIDAY_DATE = "holiday_date"
