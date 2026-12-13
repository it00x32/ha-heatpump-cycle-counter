"""Binary sensor platform for Heat Pump Cycle Counter."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import HeatPumpConfigEntry
from .const import DOMAIN
from .coordinator import HeatPumpCycleCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatPumpConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor for Heat Pump Cycle Counter."""
    async_add_entities([HeatPumpRunningBinarySensor(entry.runtime_data)])


class HeatPumpRunningBinarySensor(RestoreEntity, BinarySensorEntity):
    """Indicates whether the heat pump compressor is currently running."""

    _attr_has_entity_name = True
    _attr_translation_key = "running"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: HeatPumpCycleCoordinator) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_running"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.name,
            manufacturer="Heat Pump Cycle Counter",
            model="Virtual Cycle Detector",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool:
        return self._coordinator.detector.state.is_running

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        st = self._coordinator.detector.state
        return {
            "mode": st.mode,
            "current_cycle_start": (
                st.current_cycle_start.isoformat() if st.current_cycle_start else None
            ),
            "current_cycle_peak_temp": st.current_cycle_peak_temp,
            "last_cycle_duration_min": st.last_cycle_duration_min,
            "last_cycle_mode": st.last_cycle_mode,
            "last_cycle_peak_temp": st.last_cycle_peak_temp,
            "detection_mode": self._coordinator.detector.config.detection_mode,
            "power_mode": self._coordinator.detector.config.power_mode,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == "on":
            self._coordinator.detector.state.is_running = True
            if mode := last_state.attributes.get("mode"):
                self._coordinator.detector.state.mode = mode
        self.async_on_remove(
            self._coordinator.async_add_listener(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
