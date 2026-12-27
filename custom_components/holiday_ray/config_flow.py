"""Config, reauth and options flows."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    HolidayRayApi,
    HolidayRayAuthError,
    HolidayRayConnectionError,
    HolidayRayError,
)
from .const import (
    CONF_API_KEY,
    CONF_BASE_URL,
    CONF_COUNTRY,
    CONF_LANGUAGE,
    CONF_NEXT_FILTER,
    CONF_TIMEZONE,
    CONF_VERIFY_SSL,
    DEFAULT_BASE_URL,
    DOMAIN,
    NEXT_FILTER_ANY,
    NEXT_FILTERS,
)

_LOGGER = logging.getLogger(__name__)


class HolidayRayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._user_input: dict[str, Any] = {}
        self._countries: dict[str, dict[str, Any]] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> HolidayRayOptionsFlow:
        return HolidayRayOptionsFlow()

    def _api(self, api_key: str, base_url: str, verify_ssl: bool) -> HolidayRayApi:
        return HolidayRayApi(
            async_get_clientsession(self.hass), base_url, api_key, verify_ssl=verify_ssl
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: API key. Validated with /countries (free, not counted)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = user_input.get(CONF_BASE_URL) or DEFAULT_BASE_URL
            verify_ssl = user_input.get(CONF_VERIFY_SSL, True)
            try:
                countries = await self._api(
                    user_input[CONF_API_KEY], base_url, verify_ssl
                ).countries()
            except HolidayRayAuthError:
                errors["base"] = "invalid_auth"
            except HolidayRayConnectionError:
                errors["base"] = "cannot_connect"
            except HolidayRayError:
                _LOGGER.exception("Unexpected Holiday-Ray error")
                errors["base"] = "unknown"
            else:
                self._countries = {c["code"]: c for c in countries}
                self._user_input = {
                    CONF_API_KEY: user_input[CONF_API_KEY],
                    CONF_BASE_URL: base_url,
                    CONF_VERIFY_SSL: verify_ssl,
                }
                return await self.async_step_country()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
                    vol.Optional(CONF_VERIFY_SSL, default=True): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_country(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: country."""
        if user_input is not None:
            code = user_input[CONF_COUNTRY].upper()
            await self.async_set_unique_id(code.lower())
            self._abort_if_unique_id_configured()
            self._user_input[CONF_COUNTRY] = code
            self._user_input[CONF_TIMEZONE] = self._countries[code]["timezone"]
            return await self.async_step_language()

        return self.async_show_form(
            step_id="country",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_COUNTRY): SelectSelector(
                        SelectSelectorConfig(
                            # Translation keys must be lower case.
                            options=sorted(code.lower() for code in self._countries),
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key="country",
                        )
                    )
                }
            ),
        )

    async def async_step_language(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: language for holiday names (the country's languages)."""
        country = self._countries[self._user_input[CONF_COUNTRY]]
        if user_input is not None:
            return self.async_create_entry(
                title=f"Holiday-Ray {country['code']}",
                data={**self._user_input, CONF_LANGUAGE: user_input[CONF_LANGUAGE]},
            )

        return self.async_show_form(
            step_id="language",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LANGUAGE, default=country["default_language"]
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=country["languages"],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauth after a 401."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new key and check it with /usage (free)."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api = self._api(
                user_input[CONF_API_KEY],
                entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
                entry.data.get(CONF_VERIFY_SSL, True),
            )
            try:
                await api.usage()
            except HolidayRayAuthError:
                errors["base"] = "invalid_auth"
            except HolidayRayError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"country": entry.data[CONF_COUNTRY]},
            errors=errors,
        )


class HolidayRayOptionsFlow(OptionsFlow):
    """Options: which holidays count for the 'next holiday' sensors."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NEXT_FILTER,
                        default=self.config_entry.options.get(CONF_NEXT_FILTER, NEXT_FILTER_ANY),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=NEXT_FILTERS,
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key="next_filter",
                        )
                    )
                }
            ),
        )
