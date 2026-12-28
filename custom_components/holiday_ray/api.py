"""Thin async client for the Holiday-Ray API.

No holiday logic lives here: every answer comes from the API.
"""

from __future__ import annotations

from typing import Any

import aiohttp

from .const import API_URL, REQUEST_TIMEOUT


class HolidayRayError(Exception):
    """Base error."""


class HolidayRayConnectionError(HolidayRayError):
    """Network problem or 5xx."""


class HolidayRayAuthError(HolidayRayError):
    """401: key missing, invalid or revoked."""


class HolidayRayForbiddenError(HolidayRayError):
    """403: endpoint not included in the plan."""


class HolidayRayNotFoundError(HolidayRayError):
    """404: unknown country or no matching holiday."""


class HolidayRayRateLimitError(HolidayRayError):
    """429: quota used up or burst limit."""

    def __init__(self, message: str, retry_after: int | None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class HolidayRayApi:
    """Client bound to one API key."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._api_key = api_key
        # Updated from X-RateLimit-Remaining on counted responses.
        self.last_remaining: int | None = None

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            async with self._session.get(
                f"{API_URL}{path}",
                params=params,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                remaining = resp.headers.get("X-RateLimit-Remaining")
                if remaining is not None and remaining.isdigit():
                    self.last_remaining = int(remaining)
                if resp.status == 200:
                    return await resp.json()
                message = await _error_message(resp)
                if resp.status == 401:
                    raise HolidayRayAuthError(message)
                if resp.status == 403:
                    raise HolidayRayForbiddenError(message)
                if resp.status == 404:
                    raise HolidayRayNotFoundError(message)
                if resp.status == 429:
                    retry_after = resp.headers.get("Retry-After", "")
                    raise HolidayRayRateLimitError(
                        message, int(retry_after) if retry_after.isdigit() else None
                    )
                raise HolidayRayConnectionError(f"HTTP {resp.status}: {message}")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise HolidayRayConnectionError(str(err)) from err

    async def countries(self) -> list[dict[str, Any]]:
        """GET /countries (free, not counted)."""
        return (await self._get("/countries"))["countries"]

    async def usage(self) -> dict[str, Any]:
        """GET /usage (free, not counted). Also validates the key."""
        return await self._get("/usage")

    async def date(
        self, country: str, day: str, lang: str, region: str | None = None
    ) -> dict[str, Any]:
        """GET /{cc}/dates/{date} (counted)."""
        params = {"lang": lang}
        if region:
            params["region"] = region
        return await self._get(f"/{country.lower()}/dates/{day}", params)

    async def next_holiday(
        self,
        country: str,
        lang: str,
        only: str,
        from_date: str | None = None,
        region: str | None = None,
    ) -> dict[str, Any]:
        """GET /{cc}/holidays/next (counted)."""
        params = {"lang": lang, "only": only}
        if from_date:
            params["from"] = from_date
        if region:
            params["region"] = region
        return await self._get(f"/{country.lower()}/holidays/next", params)


async def _error_message(resp: aiohttp.ClientResponse) -> str:
    try:
        body = await resp.json(content_type=None)
        if isinstance(body, dict) and "error" in body:
            return str(body["error"])
    except (aiohttp.ClientError, ValueError):
        pass
    return getattr(resp, "reason", None) or f"HTTP {resp.status}"
