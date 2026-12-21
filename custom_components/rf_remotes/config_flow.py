"""UI configuration: add a remote by its code, pick the ESPHome node."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from . import loratap
from .const import (
    ACTION_SUFFIX,
    CONF_CHANNELS,
    CONF_PROTOCOL,
    CONF_REMOTE_CODE,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    DOMAIN,
    PROTOCOL_LORATAP,
)

CHANNEL_OPTIONS = ["1", "2", "3", "4"]


def _transmitters(hass: HomeAssistant) -> list[str]:
    """ESPHome actions named <node>_rf_send."""
    return sorted(
        name
        for name in hass.services.async_services().get("esphome", {})
        if name.endswith(ACTION_SUFFIX)
    )


def _transmitter_selector(options: list[str]) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=o, label=f"esphome.{o}") for o in options
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _channels_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=CHANNEL_OPTIONS,
            multiple=True,
            mode=selector.SelectSelectorMode.LIST,
        )
    )


class RfRemotesConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        transmitters = _transmitters(self.hass)
        if not transmitters:
            return self.async_abort(reason="no_transmitter")

        if user_input is not None:
            try:
                block = loratap.block_from_code(user_input[CONF_REMOTE_CODE])
            except ValueError:
                errors[CONF_REMOTE_CODE] = "invalid_code"
            else:
                if not user_input[CONF_CHANNELS]:
                    errors[CONF_CHANNELS] = "no_channel"
                else:
                    code = loratap.remote_code(block)  # normalised spelling
                    await self.async_set_unique_id(f"{PROTOCOL_LORATAP}:{code}")
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=user_input[CONF_NAME].strip(),
                        data={
                            CONF_PROTOCOL: PROTOCOL_LORATAP,
                            CONF_REMOTE_CODE: code,
                            CONF_TRANSMITTER: user_input[CONF_TRANSMITTER],
                        },
                        options={
                            CONF_TRANSMITTER: user_input[CONF_TRANSMITTER],
                            CONF_CHANNELS: sorted(user_input[CONF_CHANNELS]),
                            CONF_REPEATS: 1,
                        },
                    )

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Shutters")): str,
                vol.Required(
                    CONF_REMOTE_CODE, default=defaults.get(CONF_REMOTE_CODE, "")
                ): str,
                vol.Required(
                    CONF_TRANSMITTER,
                    default=defaults.get(CONF_TRANSMITTER, transmitters[0]),
                ): _transmitter_selector(transmitters),
                vol.Required(
                    CONF_CHANNELS, default=defaults.get(CONF_CHANNELS, CHANNEL_OPTIONS)
                ): _channels_selector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RfRemotesOptionsFlow()


class RfRemotesOptionsFlow(OptionsFlow):
    """Change node, channels or repeat count after creation."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        opts = self.config_entry.options
        current = opts.get(CONF_TRANSMITTER, self.config_entry.data[CONF_TRANSMITTER])
        transmitters = _transmitters(self.hass)
        if current not in transmitters:
            transmitters.append(current)  # node offline: keep it selectable

        if user_input is not None:
            if not user_input[CONF_CHANNELS]:
                errors[CONF_CHANNELS] = "no_channel"
            else:
                user_input[CONF_CHANNELS] = sorted(user_input[CONF_CHANNELS])
                user_input[CONF_REPEATS] = int(user_input[CONF_REPEATS])
                return self.async_create_entry(data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_TRANSMITTER, default=current): _transmitter_selector(
                    sorted(transmitters)
                ),
                vol.Required(
                    CONF_CHANNELS, default=opts.get(CONF_CHANNELS, CHANNEL_OPTIONS)
                ): _channels_selector(),
                vol.Required(CONF_REPEATS, default=opts.get(CONF_REPEATS, 1)): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=5, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "code": self.config_entry.data[CONF_REMOTE_CODE]
            },
        )
