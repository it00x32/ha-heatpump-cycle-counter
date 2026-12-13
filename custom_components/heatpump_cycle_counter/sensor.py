"""Sensor platform for Heat Pump Cycle Counter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import HeatPumpConfigEntry
from .const import DOMAIN, MODE_DHW, MODE_HEATING, MODE_IDLE
from .coordinator import HeatPumpCycleCoordinator
from .detector import DetectorState


@dataclass(frozen=True, kw_only=True)
class HeatPumpSensorDescription(SensorEntityDescription):
    """Describes a Heat Pump Cycle Counter sensor."""

    value_fn: Callable[[DetectorState], Any]
    restore_attr: str | None = None
    is_daily: bool = False


SENSOR_DESCRIPTIONS: tuple[HeatPumpSensorDescription, ...] = (
    HeatPumpSensorDescription(
        key="starts_total",
        translation_key="starts_total",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.starts_total,
        restore_attr="starts_total",
    ),
    HeatPumpSensorDescription(
        key="heating_starts_total",
        translation_key="heating_starts_total",
        icon="mdi:radiator",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.heating_starts_total,
        restore_attr="heating_starts_total",
    ),
    HeatPumpSensorDescription(
        key="dhw_starts_total",
        translation_key="dhw_starts_total",
        icon="mdi:water-boiler",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.dhw_starts_total,
        restore_attr="dhw_starts_total",
    ),
    HeatPumpSensorDescription(
        key="starts_today",
        translation_key="starts_today",
        icon="mdi:calendar-today",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.starts_today,
        restore_attr="starts_today",
        is_daily=True,
    ),
    HeatPumpSensorDescription(
        key="heating_starts_today",
        translation_key="heating_starts_today",
        icon="mdi:radiator",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.heating_starts_today,
        restore_attr="heating_starts_today",
        is_daily=True,
    ),
    HeatPumpSensorDescription(
        key="dhw_starts_today",
        translation_key="dhw_starts_today",
        icon="mdi:water-boiler",
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement="starts",
        value_fn=lambda s: s.dhw_starts_today,
        restore_attr="dhw_starts_today",
        is_daily=True,
    ),
    HeatPumpSensorDescription(
        key="mode",
        translation_key="mode",
        icon="mdi:heat-pump",
        device_class=SensorDeviceClass.ENUM,
        options=[MODE_IDLE, MODE_HEATING, MODE_DHW],
        value_fn=lambda s: s.mode,
    ),
    HeatPumpSensorDescription(
        key="last_cycle_duration",
        translation_key="last_cycle_duration",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda s: s.last_cycle_duration_min,
        restore_attr="last_cycle_duration_min",
    ),
    HeatPumpSensorDescription(
        key="avg_cycle_duration_24h",
        translation_key="avg_cycle_duration_24h",
        icon="mdi:chart-timeline-variant",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda s: s.avg_cycle_duration_24h_min,
    ),
    HeatPumpSensorDescription(
        key="avg_cycle_duration_7d",
        translation_key="avg_cycle_duration_7d",
        icon="mdi:calendar-week",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda s: s.avg_cycle_duration_7d_min,
    ),
    HeatPumpSensorDescription(
        key="last_start_time",
        translation_key="last_start_time",
        icon="mdi:clock-start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: s.last_start_time,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatPumpConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors for Heat Pump Cycle Counter."""
    coordinator = entry.runtime_data
    async_add_entities(
        HeatPumpCycleSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class HeatPumpCycleSensor(RestoreSensor):
    """Representation of a Heat Pump Cycle Counter sensor."""

    entity_description: HeatPumpSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: HeatPumpCycleCoordinator,
        description: HeatPumpSensorDescription,
    ) -> None:
        self._coordinator = coordinator
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.name,
            manufacturer="Heat Pump Cycle Counter",
            model="Virtual Cycle Detector",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._coordinator.detector.state)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "avg_cycle_duration_7d":
            return {
                "cycle_count_7d": len(self._coordinator.detector.state.completed_cycles),
                "recent_cycles": self._coordinator.detector.export_completed_cycles(),
            }
        return None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        restore_attr = self.entity_description.restore_attr
        if restore_attr:
            last_data = await self.async_get_last_sensor_data()
            last_state = await self.async_get_last_state()
            if last_data is not None and last_data.native_value is not None:
                should_restore = True
                if self.entity_description.is_daily and last_state is not None:
                    # Only restore daily counters if last update was today
                    last_date = dt_util.as_local(last_state.last_updated).date()
                    if last_date != dt_util.now().date():
                        should_restore = False

                if should_restore:
                    try:
                        val = (
                            float(last_data.native_value)
                            if restore_attr == "last_cycle_duration_min"
                            else int(float(last_data.native_value))
                        )
                        setattr(self._coordinator.detector.state, restore_attr, val)
                    except (ValueError, TypeError):
                        pass

        elif self.entity_description.key == "avg_cycle_duration_7d":
            last_state = await self.async_get_last_state()
            if last_state is not None:
                recent = last_state.attributes.get("recent_cycles")
                if isinstance(recent, list):
                    self._coordinator.detector.restore_completed_cycles(
                        recent, dt_util.now()
                    )

        elif self.entity_description.key == "last_start_time":
            last_state = await self.async_get_last_state()
            if last_state is not None and last_state.state not in (
                "unknown",
                "unavailable",
            ):
                parsed = dt_util.parse_datetime(last_state.state)
                if isinstance(parsed, datetime):
                    self._coordinator.detector.state.last_start_time = parsed

        self.async_on_remove(
            self._coordinator.async_add_listener(self._handle_update)
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
