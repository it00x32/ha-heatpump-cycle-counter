"""Unit tests for HeatPumpCycleDetector (no Home Assistant runtime required)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
import types
import unittest

# Load const.py and detector.py without importing Home Assistant in __init__.py
PKG_DIR = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "heatpump_cycle_counter"
)
pkg = types.ModuleType("heatpump_cycle_counter")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["heatpump_cycle_counter"] = pkg

for mod_name in ("const", "detector"):
    spec = importlib.util.spec_from_file_location(
        f"heatpump_cycle_counter.{mod_name}", PKG_DIR / f"{mod_name}.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"heatpump_cycle_counter.{mod_name}"] = mod
    spec.loader.exec_module(mod)

from heatpump_cycle_counter.const import (  # noqa: E402
    DETECTION_MODE_DELTA,
    DETECTION_MODE_HYSTERESIS,
    DETECTION_MODE_SETPOINT,
    MODE_DHW,
    MODE_HEATING,
    MODE_IDLE,
    POWER_MODE_DEDICATED,
    POWER_MODE_HOUSE_TOTAL,
)
from heatpump_cycle_counter.detector import (  # noqa: E402
    DetectorConfig,
    HeatPumpCycleDetector,
)


class TestHeatPumpCycleDetector(unittest.TestCase):
    """Tests for all detection modes and power fusion."""

    def setUp(self) -> None:
        self.t0 = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)

    def test_hysteresis_heating_and_dhw(self) -> None:
        det = HeatPumpCycleDetector(
            DetectorConfig(
                detection_mode=DETECTION_MODE_HYSTERESIS,
                temp_on=29.0,
                temp_off=27.5,
                dhw_enabled=True,
                dhw_temp_threshold=40.0,
            )
        )

        # Idle at 26.0 C
        det.update_temperature(26.0, self.t0)
        self.assertFalse(det.state.is_running)
        self.assertEqual(det.state.mode, MODE_IDLE)

        # Heating cycle starts
        det.update_temperature(32.5, self.t0 + timedelta(minutes=30))
        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.mode, MODE_HEATING)
        self.assertEqual(det.state.starts_total, 1)
        self.assertEqual(det.state.heating_starts_total, 1)

        # Heating cycle stops
        det.update_temperature(26.5, self.t0 + timedelta(minutes=90))
        self.assertFalse(det.state.is_running)
        self.assertEqual(det.state.last_cycle_duration_min, 60.0)

        # DHW cycle starts at 32 C and climbs to 56 C -> reclassified to DHW
        det.update_temperature(32.0, self.t0 + timedelta(minutes=120))
        self.assertEqual(det.state.mode, MODE_HEATING)
        self.assertEqual(det.state.heating_starts_total, 2)
        det.update_temperature(56.0, self.t0 + timedelta(minutes=150))
        self.assertEqual(det.state.mode, MODE_DHW)
        self.assertEqual(det.state.starts_total, 2)
        self.assertEqual(det.state.heating_starts_total, 1)
        self.assertEqual(det.state.dhw_starts_total, 1)

        # Stop DHW
        det.update_temperature(27.0, self.t0 + timedelta(minutes=180))
        self.assertFalse(det.state.is_running)
        self.assertEqual(det.state.last_cycle_mode, MODE_DHW)

    def test_delta_mode_low_seasonal_curve(self) -> None:
        det = HeatPumpCycleDetector(
            DetectorConfig(
                detection_mode=DETECTION_MODE_DELTA,
                delta_rise=2.0,
                delta_fall=2.0,
            )
        )
        # Spring curve: idle 23.0 C, running 26.0 C (would fail fixed 29 C hysteresis!)
        det.update_temperature(23.5, self.t0)
        det.update_temperature(23.0, self.t0 + timedelta(minutes=30))
        self.assertFalse(det.state.is_running)

        det.update_temperature(25.5, self.t0 + timedelta(minutes=60))
        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.starts_total, 1)

        det.update_temperature(26.0, self.t0 + timedelta(minutes=90))
        det.update_temperature(23.5, self.t0 + timedelta(minutes=120))
        self.assertFalse(det.state.is_running)

    def test_setpoint_mode(self) -> None:
        det = HeatPumpCycleDetector(
            DetectorConfig(
                detection_mode=DETECTION_MODE_SETPOINT,
                setpoint_offset_on=0.5,
                setpoint_offset_off=1.0,
            )
        )
        det.update_setpoint(28.0, self.t0)
        det.update_temperature(26.0, self.t0)
        self.assertFalse(det.state.is_running)

        det.update_temperature(29.0, self.t0 + timedelta(minutes=30))
        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.starts_total, 1)

        # Setpoint drops to 0 (off/setback)
        det.update_setpoint(0.0, self.t0 + timedelta(minutes=60))
        det.update_temperature(27.0, self.t0 + timedelta(minutes=60))
        self.assertFalse(det.state.is_running)

    def test_house_total_power_fusion_refines_duration(self) -> None:
        det = HeatPumpCycleDetector(
            DetectorConfig(
                detection_mode=DETECTION_MODE_HYSTERESIS,
                temp_on=29.0,
                temp_off=27.5,
                power_mode=POWER_MODE_HOUSE_TOTAL,
                power_on_w=800.0,
                power_off_w=300.0,
            )
        )
        # Idle baseline ~300 W
        for m in (0, 5, 10, 15):
            det.update_power(300.0, self.t0 + timedelta(minutes=m))
        det.update_temperature(25.5, self.t0 + timedelta(minutes=15))

        # Oven spike at t+20..t+25 WITHOUT temperature rise -> NO false start!
        det.update_power(2500.0, self.t0 + timedelta(minutes=20))
        det.update_power(300.0, self.t0 + timedelta(minutes=25))
        self.assertEqual(det.state.starts_total, 0)

        # Heat pump starts at t+35 (power jumps to 1400 W), cloud temp polls at t+50
        det.update_power(1400.0, self.t0 + timedelta(minutes=35))
        det.update_power(1450.0, self.t0 + timedelta(minutes=45))
        det.update_temperature(32.5, self.t0 + timedelta(minutes=50))
        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.current_cycle_start, self.t0 + timedelta(minutes=35))

        # Heat pump stops at t+80 (power drops to 320 W), cloud temp polls at t+95
        det.update_power(320.0, self.t0 + timedelta(minutes=80))
        det.update_temperature(26.0, self.t0 + timedelta(minutes=95))
        self.assertFalse(det.state.is_running)
        # Refined duration should be 45 min (35 -> 80), NOT 45 or 60 from cloud poll
        self.assertEqual(det.state.last_cycle_duration_min, 45.0)

    def test_dedicated_power_mode_with_dhw_classification(self) -> None:
        det = HeatPumpCycleDetector(
            DetectorConfig(
                power_mode=POWER_MODE_DEDICATED,
                power_on_w=400.0,
                power_off_w=150.0,
                dhw_enabled=True,
                dhw_temp_threshold=40.0,
            )
        )
        det.update_power(50.0, self.t0)
        self.assertFalse(det.state.is_running)

        det.update_power(1200.0, self.t0 + timedelta(minutes=5))
        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.mode, MODE_HEATING)

        det.update_temperature(55.0, self.t0 + timedelta(minutes=20))
        self.assertEqual(det.state.mode, MODE_DHW)
        self.assertEqual(det.state.dhw_starts_total, 1)
        self.assertEqual(det.state.heating_starts_total, 0)

        det.update_power(40.0, self.t0 + timedelta(minutes=50))
        self.assertFalse(det.state.is_running)
        self.assertEqual(det.state.last_cycle_duration_min, 45.0)

    def test_midnight_daily_reset(self) -> None:
        det = HeatPumpCycleDetector(DetectorConfig())
        det.update_temperature(25.0, datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc))
        det.update_temperature(32.0, datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc))
        self.assertEqual(det.state.starts_today, 1)
        self.assertEqual(det.state.starts_total, 1)

        reset = det.check_daily_reset(datetime(2026, 12, 13, 0, 0, 1, tzinfo=timezone.utc))
        self.assertTrue(reset)
        self.assertEqual(det.state.starts_today, 0)
        self.assertEqual(det.state.starts_total, 1)

    def test_rolling_average_durations_24h_and_7d(self) -> None:
        det = HeatPumpCycleDetector(DetectorConfig())
        # Cycle 1: 8 days ago (40 min) -> should be pruned once current cycle ends
        t_8d = self.t0 - timedelta(days=8)
        det.update_temperature(32.0, t_8d)
        det.update_temperature(26.0, t_8d + timedelta(minutes=40))

        # Cycle 2: 3 days ago (60 min) -> included in 7d, excluded from 24h
        t_3d = self.t0 - timedelta(days=3)
        det.update_temperature(32.0, t_3d)
        det.update_temperature(26.0, t_3d + timedelta(minutes=60))

        # Cycle 3: 2 hours ago (30 min) -> included in both 24h and 7d
        t_2h = self.t0 - timedelta(hours=2)
        det.update_temperature(32.0, t_2h)
        det.update_temperature(26.0, t_2h + timedelta(minutes=30))

        # Cycle 4: now (50 min) -> included in both 24h and 7d
        det.update_temperature(32.0, self.t0)
        det.update_temperature(26.0, self.t0 + timedelta(minutes=50))

        # 24h avg = (30 + 50) / 2 = 40.0 min
        self.assertEqual(det.state.avg_cycle_duration_24h_min, 40.0)
        # 7d avg = (60 + 30 + 50) / 3 = 46.7 min (8-day-old cycle pruned)
        self.assertEqual(det.state.avg_cycle_duration_7d_min, 46.7)
        self.assertEqual(len(det.state.completed_cycles), 3)

        # Verify export & restore preserves exact averages
        exported = det.export_completed_cycles()
        det2 = HeatPumpCycleDetector(DetectorConfig())
        det2.restore_completed_cycles(exported, self.t0 + timedelta(minutes=50))
        self.assertEqual(det2.state.avg_cycle_duration_24h_min, 40.0)
        self.assertEqual(det2.state.avg_cycle_duration_7d_min, 46.7)

    def test_high_frequency_house_power_does_not_corrupt_baseline(self) -> None:
        """Regression test for v1.1.1: 5-second smart meter updates must not poison baseline."""
        det = HeatPumpCycleDetector(
            DetectorConfig(
                detection_mode=DETECTION_MODE_DELTA,
                delta_rise=2.0,
                delta_fall=2.0,
                power_mode=POWER_MODE_HOUSE_TOTAL,
                power_on_w=700.0,
                power_off_w=300.0,
            )
        )
        # 20 minutes of idle at 300 W, updated every 5 seconds (240 samples!)
        for sec in range(0, 20 * 60, 5):
            det.update_power(300.0, self.t0 + timedelta(seconds=sec))
        det.update_temperature(25.5, self.t0 + timedelta(minutes=20))

        # Heat pump runs for 50 minutes (t+20..t+70) at 1350 W, updated every 5 seconds (600 samples!)
        for sec in range(20 * 60, 70 * 60, 5):
            ts = self.t0 + timedelta(seconds=sec)
            det.update_power(1350.0, ts)
            if sec == 40 * 60:
                # Cloud temp poll confirms start 20 min after power rose
                det.update_temperature(32.5, ts)

        self.assertTrue(det.state.is_running)
        self.assertEqual(det.state.current_cycle_start, self.t0 + timedelta(minutes=20))

        # Heat pump stops at t+70 (back to 300 W), cloud temp polls at t+85
        for sec in range(70 * 60, 85 * 60 + 1, 5):
            det.update_power(300.0, self.t0 + timedelta(seconds=sec))
        det.update_temperature(26.0, self.t0 + timedelta(minutes=85))

        self.assertFalse(det.state.is_running)
        self.assertEqual(det.state.last_cycle_duration_min, 50.0)
        self.assertEqual(det.state.avg_cycle_duration_24h_min, 50.0)


if __name__ == "__main__":
    unittest.main()
