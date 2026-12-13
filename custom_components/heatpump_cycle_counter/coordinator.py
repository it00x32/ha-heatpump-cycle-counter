"""Coordinator listening to source sensors and updating the cycle detector."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DELTA_FALL,
    CONF_DELTA_RISE,
    CONF_DETECTION_MODE,
    CONF_DHW_ENABLED,
    CONF_DHW_TEMP_THRESHOLD,
    CONF_FLOW_TEMP_ENTITY,
    CONF_MIN_PAUSE_MINUTES,
    CONF_NAME,
    CONF_POWER_ENTITY,
    CONF_POWER_MODE,
    CONF_POWER_OFF_W,
    CONF_POWER_ON_W,
    CONF_SETPOINT_ENTITY,
    CONF_SETPOINT_OFFSET_OFF,
    CONF_SETPOINT_OFFSET_ON,
    CONF_TEMP_OFF,
    CONF_TEMP_ON,
    DEFAULT_DELTA_FALL,
    DEFAULT_DELTA_RISE,
    DEFAULT_DETECTION_MODE,
    DEFAULT_DHW_ENABLED,
    DEFAULT_DHW_TEMP_THRESHOLD,
    DEFAULT_MIN_PAUSE_MINUTES,
    DEFAULT_NAME,
    DEFAULT_POWER_MODE,
    DEFAULT_POWER_OFF_W,
    DEFAULT_POWER_ON_W,
    DEFAULT_SETPOINT_OFFSET_OFF,
    DEFAULT_SETPOINT_OFFSET_ON,
    DEFAULT_TEMP_OFF,
    DEFAULT_TEMP_ON,
    POWER_MODE_NONE,
)
from .detector import DetectorConfig, HeatPumpCycleDetector

_LOGGER = logging.getLogger(__name__)


def _parse_float(state: State | None) -> float | None:
    """Safely parse a numeric Home Assistant state."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(state.state)
    except (ValueError, TypeError):
        return None


class HeatPumpCycleCoordinator:
    """Manages state tracking and entity notifications for one heat pump."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._listeners: list[Callable[[], None]] = []
        self._unsub_callbacks: list[Callable[[], None]] = []

        cfg = self._merged_config()
        self.name: str = cfg.get(CONF_NAME, entry.title or DEFAULT_NAME)
        self.flow_temp_entity: str | None = cfg.get(CONF_FLOW_TEMP_ENTITY) or None
        self.setpoint_entity: str | None = cfg.get(CONF_SETPOINT_ENTITY) or None
        self.power_entity: str | None = cfg.get(CONF_POWER_ENTITY) or None

        power_mode = cfg.get(CONF_POWER_MODE, DEFAULT_POWER_MODE)
        if not self.power_entity:
            power_mode = POWER_MODE_NONE

        detector_config = DetectorConfig(
            detection_mode=cfg.get(CONF_DETECTION_MODE, DEFAULT_DETECTION_MODE),
            temp_on=float(cfg.get(CONF_TEMP_ON, DEFAULT_TEMP_ON)),
            temp_off=float(cfg.get(CONF_TEMP_OFF, DEFAULT_TEMP_OFF)),
            delta_rise=float(cfg.get(CONF_DELTA_RISE, DEFAULT_DELTA_RISE)),
            delta_fall=float(cfg.get(CONF_DELTA_FALL, DEFAULT_DELTA_FALL)),
            setpoint_offset_on=float(
                cfg.get(CONF_SETPOINT_OFFSET_ON, DEFAULT_SETPOINT_OFFSET_ON)
            ),
            setpoint_offset_off=float(
                cfg.get(CONF_SETPOINT_OFFSET_OFF, DEFAULT_SETPOINT_OFFSET_OFF)
            ),
            dhw_enabled=bool(cfg.get(CONF_DHW_ENABLED, DEFAULT_DHW_ENABLED)),
            dhw_temp_threshold=float(
                cfg.get(CONF_DHW_TEMP_THRESHOLD, DEFAULT_DHW_TEMP_THRESHOLD)
            ),
            power_mode=power_mode,
            power_on_w=float(cfg.get(CONF_POWER_ON_W, DEFAULT_POWER_ON_W)),
            power_off_w=float(cfg.get(CONF_POWER_OFF_W, DEFAULT_POWER_OFF_W)),
            min_pause_minutes=int(
                cfg.get(CONF_MIN_PAUSE_MINUTES, DEFAULT_MIN_PAUSE_MINUTES)
            ),
        )
        self.detector = HeatPumpCycleDetector(detector_config)

    def _merged_config(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register an entity update callback."""
        self._listeners.append(listener)

        @callback
        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()

    async def async_start(self) -> None:
        """Start tracking source entities and midnight resets."""
        tracked_entities = [
            e
            for e in (self.flow_temp_entity, self.setpoint_entity, self.power_entity)
            if e
        ]

        # Seed initial readings without triggering a spurious start on reboot
        now = dt_util.now()
        self.detector.check_daily_reset(now)
        if self.setpoint_entity:
            val = _parse_float(self.hass.states.get(self.setpoint_entity))
            if val is not None:
                self.detector.state.last_setpoint = val
        if self.flow_temp_entity:
            val = _parse_float(self.hass.states.get(self.flow_temp_entity))
            if val is not None:
                self.detector.state.last_temp = val
                if self.detector.state.local_min is None:
                    self.detector.state.local_min = val
                if self.detector.state.local_max is None:
                    self.detector.state.local_max = val
        if self.power_entity:
            val = _parse_float(self.hass.states.get(self.power_entity))
            if val is not None:
                self.detector.state.last_power = val

        if tracked_entities:
            self._unsub_callbacks.append(
                async_track_state_change_event(
                    self.hass, tracked_entities, self._handle_state_change
                )
            )

        self._unsub_callbacks.append(
            async_track_time_change(
                self.hass, self._handle_midnight, hour=0, minute=0, second=1
            )
        )
        self._unsub_callbacks.append(
            async_track_time_interval(
                self.hass, self._handle_rolling_refresh, timedelta(minutes=15)
            )
        )
        self.detector.refresh_rolling_averages(now)
        self._notify_listeners()

    @callback
    def async_stop(self) -> None:
        """Unsubscribe all listeners."""
        for unsub in self._unsub_callbacks:
            unsub()
        self._unsub_callbacks.clear()

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        changed = self.detector.check_daily_reset(now)
        changed = self.detector.refresh_rolling_averages(now) or changed
        if changed:
            self._notify_listeners()

    @callback
    def _handle_rolling_refresh(self, now: datetime) -> None:
        if self.detector.refresh_rolling_averages(now):
            self._notify_listeners()

    @callback
    def _handle_state_change(self, event: Event) -> None:
        entity_id = event.data.get("entity_id")
        new_state: State | None = event.data.get("new_state")
        val = _parse_float(new_state)
        if val is None:
            return

        now = dt_util.now()
        changed = False

        if entity_id == self.setpoint_entity:
            changed = self.detector.update_setpoint(val, now)
        elif entity_id == self.power_entity:
            changed = self.detector.update_power(val, now)
        elif entity_id == self.flow_temp_entity:
            changed = self.detector.update_temperature(val, now)

        if changed:
            _LOGGER.debug(
                "[%s] Cycle state updated: running=%s mode=%s total=%s today=%s",
                self.name,
                self.detector.state.is_running,
                self.detector.state.mode,
                self.detector.state.starts_total,
                self.detector.state.starts_today,
            )
        # Always notify so attributes (peak temp, last temp, etc.) stay fresh
        self._notify_listeners()

    @callback
    def reset_counters(self, now: datetime) -> None:
        """Reset counters via service call."""
        self.detector.reset_counters(now)
        self._notify_listeners()

    @callback
    def set_counters(
        self,
        starts_total: int | None = None,
        heating_starts_total: int | None = None,
        dhw_starts_total: int | None = None,
    ) -> None:
        """Manually adjust counter values via service call."""
        if starts_total is not None:
            self.detector.state.starts_total = max(0, starts_total)
        if heating_starts_total is not None:
            self.detector.state.heating_starts_total = max(0, heating_starts_total)
        if dhw_starts_total is not None:
            self.detector.state.dhw_starts_total = max(0, dhw_starts_total)
        self._notify_listeners()
