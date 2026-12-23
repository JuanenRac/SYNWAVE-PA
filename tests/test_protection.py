# =============================================================================
# SYNWAVE - tests/test_protection.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
import copy
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "calculations"))
import protection as p  # noqa: E402

SHIPPED = json.loads(p.DEFAULT_CONFIG.read_text(encoding="utf-8"))
# The arithmetic of the model is checked on round numbers of its own, so that the shipped example does not move it.
RAW = dict(SHIPPED, vswr={"foldback_start": 1.5, "foldback_end": 3.0, "trip": 3.5, "reset_below": 2.0})


def model() -> p.ProtectionModel:
    return p.ProtectionModel(p.parse_config(RAW))


class ConversionTest(unittest.TestCase):
    def test_known_ratios(self):
        self.assertAlmostEqual(p.vswr_from_powers(100, 0), 1.0)
        self.assertAlmostEqual(p.vswr_from_powers(100, 4), 1.5)
        self.assertAlmostEqual(p.vswr_from_powers(100, 25), 3.0)
        self.assertEqual(p.vswr_from_powers(100, 100), math.inf)

    def test_return_loss(self):
        self.assertAlmostEqual(p.vswr_from_return_loss(20), 1.2222222222222223)
        self.assertEqual(p.vswr_from_return_loss(0), math.inf)

    def test_bad_inputs(self):
        for args in ((0, 1), (-1, 0), (10, -1)):
            with self.assertRaises(ValueError):
                p.vswr_from_powers(*args)
        with self.assertRaises(ValueError):
            p.vswr_from_return_loss(-3)


class ConfigTest(unittest.TestCase):
    def test_shipped_values(self):
        c = p.load_config()
        self.assertEqual((c.rated_power_w, c.vswr_foldback_start, c.vswr_foldback_end, c.vswr_trip, c.vswr_reset), (100.0, 1.11, 1.22, 1.22, 1.07))
        self.assertEqual((c.temp_foldback_start_c, c.temp_foldback_end_c, c.temp_trip_c, c.temp_reset_c, c.stale_after_s), (70.0, 90.0, 95.0, 80.0, 2.0))

    def test_without_a_limits_file_no_power_is_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            for path in (None, Path(folder) / "missing.json"):
                with mock.patch.dict(os.environ, {}, clear=True):
                    unit = p.operating_model(path)
                decision = unit.step(p.Sample(1.0, 25.0))
                self.assertEqual((decision.state, decision.allowed_fraction, decision.allowed_power_w), (p.UNKNOWN, 0.0, 0.0))
                self.assertFalse(unit.reset(p.Sample(1.0, 25.0)))

    def test_the_limits_of_a_unit_come_from_the_named_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "limits.json"
            path.write_text(json.dumps(RAW), encoding="utf-8")
            with mock.patch.dict(os.environ, {p.LIMITS_VARIABLE: str(path)}):
                self.assertEqual(p.operating_model().step(p.Sample(1.0, 25.0)).state, p.OK)

    def test_rejects_disordered_limits(self):
        for path, value in (("vswr.foldback_start", 3.0), ("vswr.trip", 2.0), ("vswr.reset_below", 3.2),
                            ("temperature_c.foldback_start", 90.0), ("temperature_c.trip", 85.0), ("temperature_c.reset_below", 91.0)):
            raw = copy.deepcopy(RAW)
            group, key = path.split(".")
            raw[group][key] = value
            with self.assertRaises(ValueError, msg=path):
                p.parse_config(raw)

    def test_rejects_missing_or_non_positive(self):
        raw = copy.deepcopy(RAW)
        del raw["stale_after_s"]
        with self.assertRaises(ValueError):
            p.parse_config(raw)
        raw = copy.deepcopy(RAW)
        raw["rated_power_w"] = 0
        with self.assertRaises(ValueError):
            p.parse_config(raw)


class ProtectionTest(unittest.TestCase):
    def test_inside_limits(self):
        d = model().step(p.Sample(1.2, 40.0))
        self.assertEqual((d.state, d.allowed_fraction, d.allowed_power_w), (p.OK, 1.0, 100.0))

    def test_foldback_by_ratio(self):
        d = model().step(p.Sample(2.25, 40.0))
        self.assertEqual((d.state, d.allowed_fraction, d.allowed_power_w), (p.FOLDBACK, 0.5, 50.0))

    def test_foldback_by_temperature(self):
        d = model().step(p.Sample(1.0, 80.0))
        self.assertEqual((d.state, d.allowed_fraction), (p.FOLDBACK, 0.5))

    def test_the_stricter_limit_wins(self):
        d = model().step(p.Sample(2.25, 85.0))
        self.assertEqual((d.allowed_fraction, d.allowed_power_w), (0.25, 25.0))

    def test_end_of_foldback_allows_nothing_without_a_trip(self):
        m = model()
        d = m.step(p.Sample(3.0, 40.0))
        self.assertEqual((d.state, d.allowed_fraction), (p.FOLDBACK, 0.0))
        self.assertFalse(m.tripped)

    def test_ratio_trip_is_latched(self):
        m = model()
        self.assertEqual(m.step(p.Sample(3.5, 40.0)).state, p.TRIPPED)
        d = m.step(p.Sample(1.0, 25.0))
        self.assertEqual((d.state, d.allowed_fraction), (p.TRIPPED, 0.0))

    def test_temperature_trip(self):
        m = model()
        d = m.step(p.Sample(1.0, 95.0))
        self.assertEqual((d.state, d.allowed_power_w), (p.TRIPPED, 0.0))
        self.assertTrue(m.tripped)

    def test_reset_needs_readings_below_the_reset_limits(self):
        m = model()
        m.step(p.Sample(4.0, 40.0))
        self.assertFalse(m.reset(p.Sample(2.5, 40.0)))
        self.assertFalse(m.reset(p.Sample(1.2, 85.0)))
        self.assertFalse(m.reset(p.Sample(None, None)))
        self.assertFalse(m.reset(p.Sample(1.2, 40.0, age_s=9.0)))
        self.assertTrue(m.tripped)
        self.assertTrue(m.reset(p.Sample(2.0, 80.0)))
        self.assertEqual(m.step(p.Sample(1.2, 40.0)).state, p.OK)

    def test_unknown_readings_allow_no_power(self):
        for sample in (p.Sample(None, 40.0), p.Sample(1.2, None), p.Sample(math.nan, 40.0), p.Sample(1.2, 40.0, age_s=2.5), p.Sample(1.2, 40.0, age_s=math.nan)):
            d = model().step(sample)
            self.assertEqual((d.state, d.allowed_fraction, d.allowed_power_w), (p.UNKNOWN, 0.0, 0.0), sample)

    def test_age_exactly_at_the_limit_is_still_usable(self):
        self.assertEqual(model().step(p.Sample(1.2, 40.0, age_s=2.0)).state, p.OK)

    def test_unknown_does_not_clear_a_trip(self):
        m = model()
        m.step(p.Sample(3.6, 40.0))
        self.assertEqual(m.step(p.Sample(None, None)).state, p.TRIPPED)

    def test_same_sequence_same_answers(self):
        sequence = [p.Sample(1.0, 30.0), p.Sample(2.0, 75.0), p.Sample(3.2, 80.0), p.Sample(3.6, 80.0), p.Sample(1.0, 30.0)]
        first_model, second_model = model(), model()
        first = [first_model.step(s) for s in sequence]
        second = [second_model.step(s) for s in sequence]
        self.assertEqual(first, second)
        self.assertEqual([d.state for d in first], [p.OK, p.FOLDBACK, p.FOLDBACK, p.TRIPPED, p.TRIPPED])


if __name__ == "__main__":
    unittest.main()
