"""Einrichtungs- und Optionsflow der Integration."""

import asyncio

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac

from .client import TpLinkAuthError, TpLinkPoeClient, TpLinkPoeError
from .const import (
    CONF_CREATE_PORT_SENSORS,
    CONF_CREATE_PORT_SWITCHES,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
)

SCAN_INTERVAL_SCHEMA = vol.All(vol.Coerce(int), vol.Range(min=10, max=3600))

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_USERNAME, default="admin"): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): SCAN_INTERVAL_SCHEMA,
        vol.Required(CONF_CREATE_PORT_SWITCHES, default=True): bool,
        vol.Required(CONF_CREATE_PORT_SENSORS, default=True): bool,
    }
)

REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): str})


class TpLinkPoeRecoveryConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Benutzeroberfläche."""

    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        """Adresse und Zugangsdaten prüfen und den Eintrag anlegen."""
        errors: dict[str, str] = {}
        if user_input is not None:
            client = TpLinkPoeClient(
                user_input[CONF_HOST],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
                DEFAULT_TIMEOUT,
            )
            try:
                supported = await asyncio.to_thread(client.supports_poe_recovery)
                info = await asyncio.to_thread(client.get_device_info)
            except TpLinkAuthError:
                errors["base"] = "invalid_auth"
            except TpLinkPoeError:
                errors["base"] = "cannot_connect"
            else:
                if not supported:
                    errors["base"] = "recovery_not_supported"
                else:
                    mac = format_mac(info.mac)
                    await self.async_set_unique_id(mac)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=info.description or mac,
                        data={
                            CONF_HOST: user_input[CONF_HOST],
                            CONF_USERNAME: user_input[CONF_USERNAME],
                            CONF_PASSWORD: user_input[CONF_PASSWORD],
                        },
                        options={
                            CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                            CONF_CREATE_PORT_SWITCHES: user_input[CONF_CREATE_PORT_SWITCHES],
                            CONF_CREATE_PORT_SENSORS: user_input[CONF_CREATE_PORT_SENSORS],
                        },
                    )
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data) -> ConfigFlowResult:
        """Der Switch hat die Anmeldung abgelehnt."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        """Neues Passwort holen und den Eintrag neu laden."""
        entry = self._get_reauth_entry()
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm", data_schema=REAUTH_SCHEMA)

        client = TpLinkPoeClient(
            entry.data[CONF_HOST],
            entry.data[CONF_USERNAME],
            user_input[CONF_PASSWORD],
            DEFAULT_TIMEOUT,
        )
        try:
            await asyncio.to_thread(client.login)
        except TpLinkAuthError:
            return self.async_show_form(
                step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors={"base": "invalid_auth"}
            )
        except TpLinkPoeError:
            return self.async_show_form(
                step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors={"base": "cannot_connect"}
            )

        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
        )
        await self.hass.config_entries.async_reload(entry.entry_id)
        return self.async_abort(reason="reauth_successful")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Optionsflow bereitstellen."""
        return TpLinkPoeOptionsFlow()


class TpLinkPoeOptionsFlow(OptionsFlow):
    """Leseintervall und die optionalen Entitäten ändern."""

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        """Die Optionen speichern."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): SCAN_INTERVAL_SCHEMA,
                    vol.Required(
                        CONF_CREATE_PORT_SWITCHES,
                        default=options.get(CONF_CREATE_PORT_SWITCHES, True),
                    ): bool,
                    vol.Required(
                        CONF_CREATE_PORT_SENSORS,
                        default=options.get(CONF_CREATE_PORT_SENSORS, True),
                    ): bool,
                }
            ),
        )
