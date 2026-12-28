"""Config, reauth and options flows."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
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
    CONF_COUNTRY,
    CONF_LANGUAGE,
    CONF_NEXT_FILTER,
    CONF_REGION,
    CONF_TIMEZONE,
    DOMAIN,
    NEXT_FILTER_ANY,
    NEXT_FILTERS,
    REGION_NATIONWIDE,
    WEBSITE_URL,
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

    def _api(self, api_key: str) -> HolidayRayApi:
        return HolidayRayApi(async_get_clientsession(self.hass), api_key)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: API key. Validated with /countries (free, not counted)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                countries = await self._api(user_input[CONF_API_KEY]).countries()
            except HolidayRayAuthError:
                errors["base"] = "invalid_auth"
            except HolidayRayConnectionError:
                errors["base"] = "cannot_connect"
            except HolidayRayError:
                _LOGGER.exception("Unexpected Holiday-Ray error")
                errors["base"] = "unknown"
            else:
                self._countries = {c["code"]: c for c in countries}
                self._user_input = {CONF_API_KEY: user_input[CONF_API_KEY]}
                return await self.async_step_country()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            description_placeholders={"website": WEBSITE_URL},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change country, region or language of an entry. The API key is kept."""
        api_key = self._get_reconfigure_entry().data[CONF_API_KEY]
        try:
            countries = await self._api(api_key).countries()
        except HolidayRayAuthError:
            return self.async_abort(reason="invalid_auth")
        except HolidayRayError:
            return self.async_abort(reason="cannot_connect")
        self._countries = {c["code"]: c for c in countries}
        self._user_input = {CONF_API_KEY: api_key}
        return await self.async_step_country()

    def _current(self) -> Mapping[str, Any]:
        """Data of the entry being reconfigured; empty for a new one."""
        if self.source == SOURCE_RECONFIGURE:
            return self._get_reconfigure_entry().data
        return {}

    async def _claim_area(self, unique_id: str) -> None:
        """One entry per country or region."""
        await self.async_set_unique_id(unique_id)
        if self.source != SOURCE_RECONFIGURE:
            self._abort_if_unique_id_configured()
            return
        own = self._get_reconfigure_entry().entry_id
        if any(
            e.unique_id == unique_id and e.entry_id != own for e in self._async_current_entries()
        ):
            raise AbortFlow("already_configured")

    def _update_and_finish(
        self, entry: ConfigEntry, reason: str, **changes: Any
    ) -> ConfigFlowResult:
        """Save, and reload unless the entry's update listener already does."""
        changed = self.hass.config_entries.async_update_entry(entry, **changes)
        # A failed setup has no listener, and unchanged data does not call it.
        if not changed or not entry.update_listeners:
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
        return self.async_abort(reason=reason)

    async def async_step_country(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: country."""
        if user_input is not None:
            code = user_input[CONF_COUNTRY].upper()
            self._user_input[CONF_COUNTRY] = code
            self._user_input[CONF_TIMEZONE] = self._countries[code]["timezone"]
            if self._countries[code].get("regions"):
                return await self.async_step_region()
            await self._claim_area(code.lower())
            return await self.async_step_language()

        current = self._current().get(CONF_COUNTRY)
        return self.async_show_form(
            step_id="country",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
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
                {CONF_COUNTRY: current.lower()} if current else {},
            ),
        )

    async def async_step_region(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 3, only for countries with regions: a state, or nationwide."""
        country = self._countries[self._user_input[CONF_COUNTRY]]
        if user_input is not None:
            unique_id = country["code"].lower()
            if (region := user_input[CONF_REGION]) != REGION_NATIONWIDE:
                self._user_input[CONF_REGION] = region
                unique_id = f"{unique_id}_{region.lower()}"
            await self._claim_area(unique_id)
            return await self.async_step_language()

        data = self._current()
        default = REGION_NATIONWIDE
        if data.get(CONF_COUNTRY) == country["code"]:
            default = data.get(CONF_REGION, REGION_NATIONWIDE)
        options = [SelectOptionDict(value=REGION_NATIONWIDE, label="Nationwide")]
        options += [
            SelectOptionDict(value=r["code"], label=r["name"])
            for r in sorted(country["regions"], key=lambda r: r["name"])
        ]
        return self.async_show_form(
            step_id="region",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REGION, default=default): SelectSelector(
                        SelectSelectorConfig(
                            options=options,
                            mode=SelectSelectorMode.DROPDOWN,
                            # Translates "nationwide"; region names come from the API.
                            translation_key="region",
                        )
                    )
                }
            ),
        )

    async def async_step_language(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Last step: language for holiday names (the country's languages)."""
        country = self._countries[self._user_input[CONF_COUNTRY]]
        if user_input is not None:
            region = self._user_input.get(CONF_REGION)
            area = f"{country['code']}-{region}" if region else country["code"]
            title = f"Holiday-Ray {area}"
            data = {**self._user_input, CONF_LANGUAGE: user_input[CONF_LANGUAGE]}
            if self.source == SOURCE_RECONFIGURE:
                return self._update_and_finish(
                    self._get_reconfigure_entry(),
                    "reconfigure_successful",
                    title=title,
                    unique_id=self.unique_id,
                    data=data,
                )
            return self.async_create_entry(title=title, data=data)

        language = self._current().get(CONF_LANGUAGE)
        if language not in country["languages"]:
            language = country["default_language"]
        return self.async_show_form(
            step_id="language",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LANGUAGE, default=language): SelectSelector(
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
            api = self._api(user_input[CONF_API_KEY])
            try:
                await api.usage()
            except HolidayRayAuthError:
                errors["base"] = "invalid_auth"
            except HolidayRayError:
                errors["base"] = "cannot_connect"
            else:
                return self._update_and_finish(
                    entry,
                    "reauth_successful",
                    data={**entry.data, CONF_API_KEY: user_input[CONF_API_KEY]},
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
            description_placeholders={"country": entry.data[CONF_COUNTRY], "website": WEBSITE_URL},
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
