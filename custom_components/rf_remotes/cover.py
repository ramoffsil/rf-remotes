"""One cover entity per channel of a remote (Up / Stop / Down)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_CLOSED, STATE_OPEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import CONF_CHANNELS, CONF_REMOTE_CODE, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    sender = hass.data[DOMAIN][entry.entry_id]
    channels = entry.options.get(CONF_CHANNELS, ["1", "2", "3", "4"])
    async_add_entities(RfShutter(sender, entry, int(ch)) for ch in channels)


class RfShutter(CoverEntity, RestoreEntity):
    """A shutter driven blind (no feedback): the state is the last command sent."""

    _attr_has_entity_name = True
    _attr_assumed_state = True
    _attr_device_class = CoverDeviceClass.SHUTTER
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )

    def __init__(self, sender, entry: ConfigEntry, channel: int) -> None:
        self._sender = sender
        self._channel = channel
        code = entry.data[CONF_REMOTE_CODE]
        self._attr_unique_id = f"{code}-ch{channel}"
        self._attr_translation_key = "channel"
        self._attr_translation_placeholders = {"channel": str(channel)}
        self._attr_extra_state_attributes = {"remote_code": code, "channel": channel}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, code)},
            name=entry.title,
            manufacturer="LoraTap",
            model="868 MHz RF remote (virtual)",
        )
        self._closed: bool | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in (STATE_OPEN, STATE_CLOSED):
            self._closed = last.state == STATE_CLOSED

    @property
    def is_closed(self) -> bool | None:
        return self._closed

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._sender.async_send(self._channel, "Up")
        self._closed = False
        self.async_write_ha_state()

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._sender.async_send(self._channel, "Down")
        self._closed = True
        self.async_write_ha_state()

    async def async_stop_cover(self, **kwargs: Any) -> None:
        await self._sender.async_send(self._channel, "Stop")
        # stopped half-way: treat as open so both arrows stay usable
        self._closed = False
        self.async_write_ha_state()
