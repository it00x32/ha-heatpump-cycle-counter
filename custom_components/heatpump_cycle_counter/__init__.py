"""The Heat Pump Cycle Counter integration."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN, SERVICE_RESET_COUNTERS, SERVICE_SET_COUNTERS
from .coordinator import HeatPumpCycleCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

HeatPumpConfigEntry = ConfigEntry[HeatPumpCycleCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: HeatPumpConfigEntry) -> bool:
    """Set up Heat Pump Cycle Counter from a config entry."""
    coordinator = HeatPumpCycleCoordinator(hass, entry)
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_start()

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    _register_services(hass)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: HeatPumpConfigEntry
) -> None:
    """Handle options update by reloading the entry."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HeatPumpConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator: HeatPumpCycleCoordinator = entry.runtime_data
    coordinator.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_RESET_COUNTERS):
        return

    async def handle_reset_counters(call: ServiceCall) -> None:
        entry_id = call.data.get("entry_id")
        now = dt_util.now()
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry_id and entry.entry_id != entry_id:
                continue
            if hasattr(entry, "runtime_data") and entry.runtime_data:
                entry.runtime_data.reset_counters(now)

    async def handle_set_counters(call: ServiceCall) -> None:
        entry_id = call.data.get("entry_id")
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry_id and entry.entry_id != entry_id:
                continue
            if hasattr(entry, "runtime_data") and entry.runtime_data:
                entry.runtime_data.set_counters(
                    starts_total=call.data.get("starts_total"),
                    heating_starts_total=call.data.get("heating_starts_total"),
                    dhw_starts_total=call.data.get("dhw_starts_total"),
                )

    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_COUNTERS,
        handle_reset_counters,
        schema=vol.Schema({vol.Optional("entry_id"): cv.string}),
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_COUNTERS,
        handle_set_counters,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): cv.string,
                vol.Optional("starts_total"): vol.Coerce(int),
                vol.Optional("heating_starts_total"): vol.Coerce(int),
                vol.Optional("dhw_starts_total"): vol.Coerce(int),
            }
        ),
    )
