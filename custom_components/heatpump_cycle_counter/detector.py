"""Pure-Python cycle detection logic for heat pump start counting."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .const import (
    DEFAULT_DELTA_FALL,
    DEFAULT_DELTA_RISE,
    DEFAULT_DHW_ENABLED,
    DEFAULT_DHW_TEMP_THRESHOLD,
    DEFAULT_MIN_PAUSE_MINUTES,
    DEFAULT_POWER_MODE,
    DEFAULT_POWER_OFF_W,
    DEFAULT_POWER_ON_W,
    DEFAULT_SETPOINT_OFFSET_OFF,
    DEFAULT_SETPOINT_OFFSET_ON,
    DEFAULT_TEMP_OFF,
    DEFAULT_TEMP_ON,
    DETECTION_MODE_DELTA,
    DETECTION_MODE_HYSTERESIS,
    DETECTION_MODE_SETPOINT,
    MODE_DHW,
    MODE_HEATING,
    MODE_IDLE,
    POWER_MODE_DEDICATED,
    POWER_MODE_HOUSE_TOTAL,
    POWER_MODE_NONE,
)


@dataclass
class DetectorConfig:
    """Configuration parameters for the cycle detector."""

    detection_mode: str = DETECTION_MODE_HYSTERESIS
    temp_on: float = DEFAULT_TEMP_ON
    temp_off: float = DEFAULT_TEMP_OFF
    delta_rise: float = DEFAULT_DELTA_RISE
    delta_fall: float = DEFAULT_DELTA_FALL
    setpoint_offset_on: float = DEFAULT_SETPOINT_OFFSET_ON
    setpoint_offset_off: float = DEFAULT_SETPOINT_OFFSET_OFF
    dhw_enabled: bool = DEFAULT_DHW_ENABLED
    dhw_temp_threshold: float = DEFAULT_DHW_TEMP_THRESHOLD
    power_mode: str = DEFAULT_POWER_MODE
    power_on_w: float = DEFAULT_POWER_ON_W
    power_off_w: float = DEFAULT_POWER_OFF_W
    min_pause_minutes: int = DEFAULT_MIN_PAUSE_MINUTES


@dataclass
class DetectorState:
    """Mutable runtime state of the cycle detector."""

    is_running: bool = False
    mode: str = MODE_IDLE
    starts_total: int = 0
    heating_starts_total: int = 0
    dhw_starts_total: int = 0
    starts_today: int = 0
    heating_starts_today: int = 0
    dhw_starts_today: int = 0
    last_reset_date: str | None = None

    current_cycle_start: datetime | None = None
    current_cycle_peak_temp: float | None = None
    current_cycle_is_dhw: bool = False

    last_cycle_duration_min: float | None = None
    avg_cycle_duration_24h_min: float | None = None
    avg_cycle_duration_7d_min: float | None = None
    completed_cycles: list[tuple[datetime, float]] = field(default_factory=list)
    last_cycle_end: datetime | None = None
    last_cycle_mode: str | None = None
    last_cycle_peak_temp: float | None = None
    last_start_time: datetime | None = None

    last_temp: float | None = None
    last_setpoint: float | None = None
    last_power: float | None = None

    # Internal tracking for delta mode & house_total power fusion
    local_min: float | None = None
    local_max: float | None = None
    _power_window: deque[tuple[datetime, float]] = field(
        default_factory=lambda: deque(maxlen=240)
    )
    _power_elevated_since: datetime | None = None
    _power_dropped_at: datetime | None = None
    _power_baseline_w: float | None = None


class HeatPumpCycleDetector:
    """Detects heat pump compressor cycles from flow temperature and optional power."""

    def __init__(
        self,
        config: DetectorConfig,
        state: DetectorState | None = None,
    ) -> None:
        self.config = config
        self.state = state or DetectorState()

    def _ensure_daily_reset(self, now: datetime) -> None:
        today = now.date().isoformat()
        if self.state.last_reset_date is None:
            self.state.last_reset_date = today
        elif self.state.last_reset_date != today:
            self.state.starts_today = 0
            self.state.heating_starts_today = 0
            self.state.dhw_starts_today = 0
            self.state.last_reset_date = today

    def check_daily_reset(self, now: datetime) -> bool:
        """Reset daily counters if date changed. Returns True if reset occurred."""
        today = now.date().isoformat()
        if self.state.last_reset_date is not None and self.state.last_reset_date != today:
            self._ensure_daily_reset(now)
            return True
        self._ensure_daily_reset(now)
        return False

    def _can_start(self, now: datetime) -> bool:
        if self.config.min_pause_minutes <= 0 or self.state.last_cycle_end is None:
            return True
        elapsed = (now - self.state.last_cycle_end).total_seconds()
        return elapsed >= self.config.min_pause_minutes * 60

    def _estimate_house_baseline(self, now: datetime) -> float | None:
        """Estimate idle house baseload using 20th percentile of recent 4h idle power."""
        cutoff = now - timedelta(hours=4)
        while self.state._power_window and self.state._power_window[0][0] < cutoff:
            self.state._power_window.popleft()
        if not self.state._power_window:
            return self.state._power_baseline_w
        # Freeze baseline while a cycle is running so compressor load never contaminates it
        if self.state.is_running and self.state._power_baseline_w is not None:
            return self.state._power_baseline_w
        values = sorted(val for _, val in self.state._power_window)
        idx = max(0, int(len(values) * 0.2) - 1)
        self.state._power_baseline_w = values[idx]
        return self.state._power_baseline_w

    def _start_cycle(
        self,
        now: datetime,
        temp: float | None = None,
        refined_start: datetime | None = None,
    ) -> bool:
        if self.state.is_running or not self._can_start(now):
            return False

        self._ensure_daily_reset(now)
        start_ts = refined_start if refined_start is not None else now
        is_dhw = (
            self.config.dhw_enabled
            and temp is not None
            and temp >= self.config.dhw_temp_threshold
        )

        self.state.is_running = True
        self.state.current_cycle_start = start_ts
        self.state.last_start_time = start_ts
        self.state.current_cycle_peak_temp = temp
        self.state.current_cycle_is_dhw = is_dhw
        self.state.mode = MODE_DHW if is_dhw else MODE_HEATING
        self.state._power_dropped_at = None

        self.state.starts_total += 1
        self.state.starts_today += 1
        if is_dhw:
            self.state.dhw_starts_total += 1
            self.state.dhw_starts_today += 1
        else:
            self.state.heating_starts_total += 1
            self.state.heating_starts_today += 1

        if temp is not None:
            self.state.local_max = temp
        return True

    def _upgrade_to_dhw_if_needed(self, temp: float) -> bool:
        """Reclassify an ongoing heating cycle as DHW if peak temp crosses threshold."""
        if not self.state.is_running:
            return False
        if self.state.current_cycle_peak_temp is None or temp > self.state.current_cycle_peak_temp:
            self.state.current_cycle_peak_temp = temp

        if (
            self.config.dhw_enabled
            and not self.state.current_cycle_is_dhw
            and temp >= self.config.dhw_temp_threshold
        ):
            self.state.current_cycle_is_dhw = True
            self.state.mode = MODE_DHW
            if self.state.heating_starts_total > 0:
                self.state.heating_starts_total -= 1
            self.state.dhw_starts_total += 1
            if self.state.heating_starts_today > 0:
                self.state.heating_starts_today -= 1
            self.state.dhw_starts_today += 1
            return True
        return False

    def _stop_cycle(
        self,
        now: datetime,
        temp: float | None = None,
        refined_end: datetime | None = None,
    ) -> bool:
        if not self.state.is_running:
            return False

        end_ts = refined_end if refined_end is not None else now
        if self.state.current_cycle_start is not None:
            if end_ts < self.state.current_cycle_start:
                end_ts = now
            raw_dur_min = (now - self.state.current_cycle_start).total_seconds() / 60.0
            refined_dur_min = (end_ts - self.state.current_cycle_start).total_seconds() / 60.0
            # Guard against implausibly short refined durations caused by brief power dips
            if refined_end is not None and refined_dur_min < 5.0 and raw_dur_min >= 10.0:
                end_ts = now
            dur_min = max(0.0, (end_ts - self.state.current_cycle_start).total_seconds() / 60.0)
            dur_rounded = round(dur_min, 1)
            self.state.last_cycle_duration_min = dur_rounded
            self.state.completed_cycles.append((end_ts, dur_rounded))
            self.refresh_rolling_averages(end_ts)

        self.state.last_cycle_end = end_ts
        self.state.last_cycle_mode = self.state.mode
        self.state.last_cycle_peak_temp = self.state.current_cycle_peak_temp

        self.state.is_running = False
        self.state.mode = MODE_IDLE
        self.state.current_cycle_start = None
        self.state.current_cycle_peak_temp = None
        self.state.current_cycle_is_dhw = False
        self.state._power_dropped_at = None

        if temp is not None:
            self.state.local_min = temp
        return True

    def update_setpoint(self, setpoint: float, now: datetime) -> bool:
        """Record a new flow temperature setpoint value."""
        self._ensure_daily_reset(now)
        self.state.last_setpoint = setpoint
        return False

    def update_power(self, power_w: float, now: datetime) -> bool:
        """Process a new power reading (W). Returns True if state changed."""
        self._ensure_daily_reset(now)
        self.state.last_power = power_w

        if self.config.power_mode == POWER_MODE_DEDICATED:
            if not self.state.is_running and power_w >= self.config.power_on_w:
                return self._start_cycle(now, temp=self.state.last_temp)
            if self.state.is_running and power_w <= self.config.power_off_w:
                return self._stop_cycle(now, temp=self.state.last_temp)
            return False

        if self.config.power_mode == POWER_MODE_HOUSE_TOTAL:
            # Downsample to at most 1 sample/min so high-frequency smart meters don't overflow the window
            if (
                not self.state.is_running
                and (
                    not self.state._power_window
                    or (now - self.state._power_window[-1][0]).total_seconds() >= 60
                )
            ):
                self.state._power_window.append((now, power_w))
            elif not self.state._power_window:
                self.state._power_window.append((now, power_w))

            baseline = self._estimate_house_baseline(now)
            if baseline is None:
                return False

            delta_w = power_w - baseline
            if delta_w >= self.config.power_on_w:
                if self.state._power_elevated_since is None:
                    self.state._power_elevated_since = now
                self.state._power_dropped_at = None
            elif delta_w <= self.config.power_off_w:
                if (
                    self.state.is_running
                    and self.state._power_dropped_at is None
                    and self.state.current_cycle_start is not None
                    and (now - self.state.current_cycle_start) >= timedelta(minutes=5)
                ):
                    self.state._power_dropped_at = now
                self.state._power_elevated_since = None
            return False

        return False

    def update_temperature(self, temp: float, now: datetime) -> bool:
        """Process a new flow temperature reading (°C). Returns True if state changed."""
        self._ensure_daily_reset(now)
        self.state.last_temp = temp

        # If a dedicated power sensor drives start/stop, temperature only classifies DHW
        if self.config.power_mode == POWER_MODE_DEDICATED:
            return self._upgrade_to_dhw_if_needed(temp)

        changed = False
        if self.state.is_running:
            if self._upgrade_to_dhw_if_needed(temp):
                changed = True

        # Determine refined timestamps when house_total power fusion is active
        refined_start: datetime | None = None
        refined_end: datetime | None = None
        if self.config.power_mode == POWER_MODE_HOUSE_TOTAL:
            if (
                self.state._power_elevated_since is not None
                and (now - self.state._power_elevated_since) <= timedelta(minutes=45)
            ):
                refined_start = self.state._power_elevated_since
            if (
                self.state._power_dropped_at is not None
                and (now - self.state._power_dropped_at) <= timedelta(minutes=45)
            ):
                refined_end = self.state._power_dropped_at

        mode = self.config.detection_mode

        if mode == DETECTION_MODE_HYSTERESIS:
            if not self.state.is_running and temp >= self.config.temp_on:
                return self._start_cycle(now, temp=temp, refined_start=refined_start) or changed
            if self.state.is_running and temp <= self.config.temp_off:
                return self._stop_cycle(now, temp=temp, refined_end=refined_end) or changed
            return changed

        if mode == DETECTION_MODE_DELTA:
            if not self.state.is_running:
                if self.state.local_min is None or temp < self.state.local_min:
                    self.state.local_min = temp
                if temp - self.state.local_min >= self.config.delta_rise:
                    return self._start_cycle(now, temp=temp, refined_start=refined_start) or changed
            else:
                if self.state.local_max is None or temp > self.state.local_max:
                    self.state.local_max = temp
                if self.state.local_max - temp >= self.config.delta_fall:
                    return self._stop_cycle(now, temp=temp, refined_end=refined_end) or changed
            return changed

        if mode == DETECTION_MODE_SETPOINT:
            sp = self.state.last_setpoint
            # Fallback to DHW threshold if DHW spike occurs while heating setpoint is 0
            dhw_spike = self.config.dhw_enabled and temp >= self.config.dhw_temp_threshold
            if not self.state.is_running:
                if dhw_spike or (
                    sp is not None
                    and sp > 0
                    and temp >= sp + self.config.setpoint_offset_on
                ):
                    return self._start_cycle(now, temp=temp, refined_start=refined_start) or changed
            else:
                if not dhw_spike and (
                    sp is None
                    or sp <= 0
                    or temp <= sp - self.config.setpoint_offset_off
                ):
                    return self._stop_cycle(now, temp=temp, refined_end=refined_end) or changed
            return changed

        return changed

    def refresh_rolling_averages(self, now: datetime) -> bool:
        """Prune cycles older than 7 days and recompute 24h and 7d average durations."""
        cutoff_7d = now - timedelta(days=7)
        cutoff_24h = now - timedelta(hours=24)

        self.state.completed_cycles = [
            (ts, dur) for ts, dur in self.state.completed_cycles if ts >= cutoff_7d
        ]

        durs_7d = [dur for _, dur in self.state.completed_cycles]
        durs_24h = [dur for ts, dur in self.state.completed_cycles if ts >= cutoff_24h]

        new_7d = round(sum(durs_7d) / len(durs_7d), 1) if durs_7d else None
        new_24h = round(sum(durs_24h) / len(durs_24h), 1) if durs_24h else None

        changed = (
            new_7d != self.state.avg_cycle_duration_7d_min
            or new_24h != self.state.avg_cycle_duration_24h_min
        )
        self.state.avg_cycle_duration_7d_min = new_7d
        self.state.avg_cycle_duration_24h_min = new_24h
        return changed

    def export_completed_cycles(self) -> list[dict[str, float | str]]:
        """Serialize recent completed cycles for state restoration across restarts."""
        return [
            {"end": ts.isoformat(), "duration_min": dur}
            for ts, dur in self.state.completed_cycles
        ]

    def restore_completed_cycles(
        self, items: list[dict[str, object]], now: datetime
    ) -> None:
        """Restore completed cycles from persisted attributes and recompute averages."""
        restored: list[tuple[datetime, float]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            end_raw = item.get("end")
            dur_raw = item.get("duration_min")
            if not isinstance(end_raw, str) or dur_raw is None:
                continue
            try:
                ts = datetime.fromisoformat(end_raw)
                dur = float(dur_raw)  # type: ignore[arg-type]
            except (ValueError, TypeError):
                continue
            # Filter out bogus 0.0 / <1.0 min artifacts from earlier versions
            if dur < 1.0:
                continue
            restored.append((ts, dur))
        if restored:
            self.state.completed_cycles = restored
            self.refresh_rolling_averages(now)

    def reset_counters(self, now: datetime) -> None:
        """Reset all start counters to zero."""
        self.state.starts_total = 0
        self.state.heating_starts_total = 0
        self.state.dhw_starts_total = 0
        self.state.starts_today = 0
        self.state.heating_starts_today = 0
        self.state.dhw_starts_today = 0
        self.state.last_reset_date = now.date().isoformat()
