"""Quota-aware data coordinator.

Refresh policy (see README, "Quota"):

* one refresh per day, shortly after local midnight in the *country's* time zone;
* each refresh costs 2 counted requests (``dates/today`` + ``holidays/next``) and one
  free ``/usage`` call;
* on failure back off (15 min doubling up to 6 h); on ``429`` honour ``Retry-After``
  (capped at 24 h so a stale value cannot park us for weeks); never a tight loop.
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    HolidayRayApi,
    HolidayRayAuthError,
    HolidayRayConnectionError,
    HolidayRayError,
    HolidayRayForbiddenError,
    HolidayRayNotFoundError,
    HolidayRayRateLimitError,
)
from .const import (
    CONF_COUNTRY,
    CONF_LANGUAGE,
    CONF_NEXT_FILTER,
    CONF_REGION,
    CONF_TIMEZONE,
    DOMAIN,
    MAX_RATE_LIMIT_WAIT,
    MAX_RETRY,
    MIN_RETRY,
    NEXT_FILTER_ANY,
    REFRESH_JITTER_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

type HolidayRayConfigEntry = ConfigEntry[HolidayRayCoordinator]


@dataclass
class HolidayRayData:
    """Everything the entities need, as returned by the API."""

    today: date
    is_public_holiday: bool
    is_day_off: bool
    is_weekend: bool
    holidays_today: list[dict[str, Any]]
    next_holiday: dict[str, Any] | None
    days_until_next: int | None
    plan_name: str | None
    quota_limit: int | None
    quota_remaining: int | None
    quota_resets_at: str | None


class HolidayRayCoordinator(DataUpdateCoordinator[HolidayRayData]):
    """Fetch once per local day."""

    config_entry: HolidayRayConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: HolidayRayConfigEntry, api: HolidayRayApi
    ) -> None:
        # update_interval is recomputed after every attempt (see _plan_next).
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=1),
        )
        self.api = api
        self.country: str = entry.data[CONF_COUNTRY]
        self.language: str = entry.data[CONF_LANGUAGE]
        # None: nationwide holidays only (also entries made before regions existed).
        self.region: str | None = entry.data.get(CONF_REGION)
        # "SE", or "DE-BY" with a region.
        self.area_code = f"{self.country}-{self.region}" if self.region else self.country
        self.next_filter: str = entry.options.get(CONF_NEXT_FILTER, NEXT_FILTER_ANY)
        self._tz = (
            dt_util.get_time_zone(entry.data.get(CONF_TIMEZONE, ""))
            or dt_util.get_default_time_zone()
        )
        self._failures = 0

    def country_now(self) -> datetime:
        """Current time in the country's own time zone."""
        return dt_util.now(self._tz)

    def _until_next_local_midnight(self) -> timedelta:
        now = self.country_now()
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return (midnight - now) + timedelta(seconds=random.randint(30, REFRESH_JITTER_SECONDS))

    def _plan_next(self, err: Exception | None) -> None:
        if err is None:
            self._failures = 0
            self.update_interval = self._until_next_local_midnight()
            return
        self._failures += 1
        if isinstance(err, HolidayRayRateLimitError):
            wait = timedelta(seconds=err.retry_after or MIN_RETRY.total_seconds())
            wait = min(max(wait, MIN_RETRY), MAX_RATE_LIMIT_WAIT)
        else:
            wait = min(MIN_RETRY * 2 ** (self._failures - 1), MAX_RETRY)
        self.update_interval = wait

    async def _async_update_data(self) -> HolidayRayData:
        try:
            data = await self._fetch()
        except HolidayRayAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except HolidayRayError as err:
            self._plan_next(err)
            raise UpdateFailed(f"Holiday-Ray API error: {err}") from err
        self._plan_next(None)
        return data

    async def _fetch(self) -> HolidayRayData:
        # Free call first: validates the key without spending quota.
        usage: dict[str, Any] = {}
        try:
            usage = await self.api.usage()
        except HolidayRayAuthError:
            raise
        except HolidayRayError as err:
            if isinstance(err, HolidayRayConnectionError | HolidayRayRateLimitError):
                raise
            _LOGGER.debug("Could not read /usage: %s", err)

        today = self.country_now().date()
        day = await self.api.date(self.country, today.isoformat(), self.language, self.region)

        next_holiday: dict[str, Any] | None = None
        days_until: int | None = None
        try:
            nxt = await self.api.next_holiday(
                self.country, self.language, self.next_filter, today.isoformat(), self.region
            )
            next_holiday = nxt.get("holiday")
        except HolidayRayNotFoundError:
            next_holiday = None
        except HolidayRayForbiddenError:
            _LOGGER.warning("Your plan does not include holidays/next")
        if next_holiday:
            days_until = (date.fromisoformat(next_holiday["date"]) - today).days

        plan = usage.get("plan", {})
        use = usage.get("usage", {})
        remaining = self.api.last_remaining
        if remaining is None:
            remaining = use.get("remaining")
        return HolidayRayData(
            today=today,
            is_public_holiday=bool(day["is_public_holiday"]),
            is_day_off=bool(day["is_day_off"]),
            is_weekend=bool(day["is_weekend"]),
            holidays_today=day.get("holidays", []),
            next_holiday=next_holiday,
            days_until_next=days_until,
            plan_name=plan.get("name"),
            quota_limit=plan.get("monthly_requests"),
            quota_remaining=remaining,
            quota_resets_at=use.get("resets_at"),
        )
