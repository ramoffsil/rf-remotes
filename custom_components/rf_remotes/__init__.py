"""RF Remotes: virtual RF remotes sent through an ESPHome node.

Each config entry is one physical remote (identified by the code RF Studio
shows). Its channels become cover entities; pressing Up/Stop/Down rebuilds the
radio frame and asks the chosen ESPHome node to transmit it via its
`rf_send` action.
"""
from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import loratap
from .const import (
    ACTION_FIELD,
    CONF_REMOTE_CODE,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.COVER]


class RemoteSender:
    """Builds the frames of one remote and sends them through ESPHome."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.block = loratap.block_from_code(entry.data[CONF_REMOTE_CODE])

    @property
    def transmitter(self) -> str:
        return self.entry.options.get(CONF_TRANSMITTER, self.entry.data[CONF_TRANSMITTER])

    @property
    def repeats(self) -> int:
        return int(self.entry.options.get(CONF_REPEATS, 1))

    async def async_send(self, channel: int, command: str) -> None:
        frame = loratap.build_frame(self.block, channel, command)
        seq = loratap.pulses(frame) * self.repeats
        service = self.transmitter
        if not self.hass.services.has_service("esphome", service):
            raise HomeAssistantError(
                f"ESPHome action esphome.{service} not found: is the node online "
                "and does its YAML declare the rf_send action?"
            )
        # one transmission at a time per node, so presses never overlap on air
        locks: dict[str, asyncio.Lock] = self.hass.data[DOMAIN].setdefault("_locks", {})
        async with locks.setdefault(service, asyncio.Lock()):
            _LOGGER.debug("%s: channel %s %s via esphome.%s", self.entry.title, channel, command, service)
            await self.hass.services.async_call(
                "esphome", service, {ACTION_FIELD: seq}, blocking=True
            )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = RemoteSender(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return ok
