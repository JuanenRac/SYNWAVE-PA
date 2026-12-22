# =============================================================================
# SYNWAVE - tests/test_protection_limits.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""Limits and failures of the protection model: values exactly on a limit, readings that are not numbers, and configuration that is not usable."""
import copy
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "calculations"))
import levels  # noqa: E402
import protection as p  # noqa: E402

SHIPPED = json.loads(p.DEFAULT_CONFIG.read_text(encoding="utf-8"))
# The arithmetic of the model is checked on round standing-wave limits of its own, so that tuning the shipped file does not move it.
RAW = dict(SHIPPED, vswr={"foldback_start": 1.5, "foldback_end": 3.0, "trip": 3.5, "reset_below": 2.0})


def model() -> p.ProtectionModel:
    return p.ProtectionModel(p.parse_config(RAW))


class NotANumberTest(unittest.TestCase):
    def test_ratio_from_powers_refuses_values_that_are_not_numbers(self):
        for args in ((math.nan, 1.0), (10.0, math.nan), (math.nan, math.nan), (math.inf, 1.0), (math.inf, math.inf), (-math.inf, 0.0)):
            with self.assertRaises(ValueError, msg=args):
                p.vswr_from_powers(*args)

    def test_everything_reflected_or_more_is_infinite(self):
        self.assertEqual(p.vswr_from_powers(10.0, 10.0), math.inf)
        self.assertEqual(p.vswr_from_powers(10.0, 40.0), math.inf)
        self.assertEqual(p.vswr_from_powers(10.0, math.inf), math.inf)

    def test_return_loss_refuses_values_that_are_not_numbers(self):
        for value in (math.nan, -math.inf, -0.001):
            with self.assertRaises(ValueError, msg=value):
                p.vswr_from_return_loss(value)

    def test_return_loss_extremes(self):
        self.assertEqual(p.vswr_from_return_loss(math.inf), 1.0)
        self.assertEqual(p.vswr_from_return_loss(0.0), math.inf)
        self.assertAlmostEqual(p.vswr_from_return_loss(40.0), 1.0202020202020203)

    def test_level_conversion_refuses_nan_and_non_positive_power(self):
        for watts in (math.nan, 0.0, -1.0, -math.inf):
            with self.assertRaises(ValueError, msg=watts):
                levels.watts_to_dbm(watts)
        self.assertAlmostEqual(levels.watts_to_dbm(0.001), 0.0)


class LimitValuesTest(unittest.TestCase):
    def test_exactly_at_the_start_of_the_foldback_is_full_power(self):
        for sample in (p.Sample(1.5, 70.0), p.Sample(1.0, 70.0), p.Sample(1.5, 20.0)):
            d = model().step(sample)
            self.assertEqual((d.state, d.allowed_fraction), (p.OK, 1.0), sample)

    def test_just_over_the_start_is_foldback(self):
        for sample in (p.Sample(1.5001, 20.0), p.Sample(1.0, 70.0001)):
            d = model().step(sample)
            self.assertEqual(d.state, p.FOLDBACK, sample)
            self.assertTrue(0.99 < d.allowed_fraction < 1.0, sample)

    def test_just_below_the_trip_is_foldback_with_no_power(self):
        for sample in (p.Sample(3.4999, 20.0), p.Sample(1.0, 94.9999)):
            m = model()
            d = m.step(sample)
            self.assertEqual((d.state, d.allowed_fraction), (p.FOLDBACK, 0.0), sample)
            self.assertFalse(m.tripped)

    def test_exactly_at_a_trip_limit_trips_and_says_why(self):
        m = model()
        self.assertEqual(m.step(p.Sample(3.5, 20.0)).reason, "standing-wave ratio reached the trip limit")
        m = model()
        self.assertEqual(m.step(p.Sample(1.0, 95.0)).reason, "temperature reached the trip limit")

    def test_ratio_trip_wins_when_both_limits_are_reached(self):
        d = model().step(p.Sample(9.0, 120.0))
        self.assertEqual((d.state, d.reason), (p.TRIPPED, "standing-wave ratio reached the trip limit"))

    def test_infinite_readings_trip(self):
        for sample in (p.Sample(math.inf, 20.0), p.Sample(1.0, math.inf)):
            m = model()
            self.assertEqual(m.step(sample).state, p.TRIPPED, sample)
            self.assertTrue(m.tripped)

    def test_a_trip_keeps_its_first_reason(self):
        m = model()
        m.step(p.Sample(4.0, 20.0))
        d = m.step(p.Sample(1.0, 99.0))
        self.assertEqual((d.state, d.reason), (p.TRIPPED, "standing-wave ratio reached the trip limit"))

    def test_a_reading_that_is_not_a_number_does_not_trip_but_allows_nothing(self):
        m = model()
        d = m.step(p.Sample(9.0, math.nan))
        self.assertEqual((d.state, d.allowed_power_w), (p.UNKNOWN, 0.0))
        self.assertFalse(m.tripped)
        self.assertEqual(m.step(p.Sample(1.0, 20.0)).state, p.OK)

    def test_age_just_over_the_limit_is_unknown(self):
        self.assertEqual(model().step(p.Sample(1.2, 40.0, age_s=2.0001)).state, p.UNKNOWN)

    def test_reset_limits_are_inclusive_and_both_must_hold(self):
        for sample, expected in ((p.Sample(2.0, 80.0), True), (p.Sample(2.0001, 80.0), False), (p.Sample(2.0, 80.0001), False)):
            m = model()
            m.step(p.Sample(5.0, 20.0))
            self.assertEqual(m.reset(sample), expected, sample)
            self.assertEqual(m.tripped, not expected, sample)

    def test_reset_with_nothing_latched_succeeds_whatever_the_reading(self):
        m = model()
        self.assertTrue(m.reset(p.Sample(None, None)))
        self.assertFalse(m.tripped)

    def test_reset_with_a_reading_that_is_not_a_number_is_refused(self):
        m = model()
        m.step(p.Sample(5.0, 20.0))
        self.assertFalse(m.reset(p.Sample(math.nan, 20.0)))
        self.assertFalse(m.reset(p.Sample(1.0, 20.0, age_s=math.nan)))
        self.assertTrue(m.tripped)

    def test_trips_again_after_a_reset(self):
        m = model()
        m.step(p.Sample(5.0, 20.0))
        self.assertTrue(m.reset(p.Sample(1.0, 20.0)))
        self.assertEqual(m.step(p.Sample(1.0, 20.0)).state, p.OK)
        self.assertEqual(m.step(p.Sample(1.0, 96.0)).state, p.TRIPPED)

    def test_power_follows_the_rated_power(self):
        raw = copy.deepcopy(RAW)
        raw["rated_power_w"] = 250.0
        d = p.ProtectionModel(p.parse_config(raw)).step(p.Sample(2.25, 20.0))
        self.assertEqual((d.allowed_fraction, d.allowed_power_w), (0.5, 125.0))


class ImpossibleReadingTest(unittest.TestCase):
    """A dead or broken sensor must never give power."""

    IMPOSSIBLE = (p.Sample(0.0, 40.0), p.Sample(0.999, 40.0), p.Sample(-math.inf, 40.0), p.Sample(1.2, -200.0),
                  p.Sample(1.2, -40.001), p.Sample(1.2, 150.001), p.Sample(1.2, -math.inf), p.Sample(1.2, 40.0, age_s=-0.001),
                  p.Sample(0.0, None), p.Sample(None, -200.0), p.Sample(1.2, -200.0, age_s=9.0))

    def test_no_power_and_latched(self):
        for sample in self.IMPOSSIBLE:
            m = model()
            d = m.step(sample)
            self.assertEqual((d.state, d.allowed_fraction, d.allowed_power_w, d.reason), (p.TRIPPED, 0.0, 0.0, p.OUT_OF_RANGE), sample)
            self.assertTrue(m.tripped, sample)
            self.assertEqual(m.step(p.Sample(1.2, 40.0)).allowed_power_w, 0.0, sample)

    def test_reset_refuses_an_impossible_reading(self):
        for sample in self.IMPOSSIBLE:
            m = model()
            m.step(p.Sample(1.2, -200.0))
            self.assertFalse(m.reset(sample), sample)
            self.assertTrue(m.tripped, sample)
        self.assertTrue(m.reset(p.Sample(1.2, 40.0)))
        self.assertEqual(m.step(p.Sample(1.2, 40.0)).state, p.OK)

    def test_the_edges_of_the_sensor_range_are_possible(self):
        for sample in (p.Sample(1.0, -40.0), p.Sample(1.0, 20.0, age_s=0.0)):
            self.assertEqual(model().step(sample).state, p.OK, sample)

    def test_a_range_that_does_not_hold_the_limits_is_refused(self):
        for key, value in (("valid_min", 70.0), ("valid_min", -math.inf), ("valid_max", 94.0), ("valid_max", math.inf), ("valid_max", math.nan)):
            raw = copy.deepcopy(RAW)
            raw["temperature_c"][key] = value
            with self.assertRaises(ValueError, msg=(key, value)):
                p.parse_config(raw)
        raw = copy.deepcopy(RAW)
        del raw["temperature_c"]["valid_min"]
        with self.assertRaises(ValueError):
            p.parse_config(raw)


class ConfigurationFailureTest(unittest.TestCase):
    def broken(self, change):
        raw = copy.deepcopy(RAW)
        change(raw)
        with self.assertRaises(ValueError):
            p.parse_config(raw)

    def test_rejects_values_that_are_not_numbers(self):
        self.broken(lambda r: r.update(rated_power_w=math.nan))
        self.broken(lambda r: r.update(stale_after_s=math.nan))
        self.broken(lambda r: r["vswr"].update(trip=math.nan))
        self.broken(lambda r: r["temperature_c"].update(reset_below=math.nan))

    def test_rejects_text_and_missing_groups(self):
        self.broken(lambda r: r.update(rated_power_w="a lot"))
        self.broken(lambda r: r.update(stale_after_s=None))
        self.broken(lambda r: r.pop("vswr"))
        self.broken(lambda r: r.pop("temperature_c"))
        self.broken(lambda r: r["vswr"].pop("trip"))
        self.broken(lambda r: r.update(vswr=[1.5, 3.0]))

    def test_rejects_negative_values(self):
        self.broken(lambda r: r.update(rated_power_w=-1.0))
        self.broken(lambda r: r.update(stale_after_s=-1.0))

    def test_rejects_a_ratio_below_one(self):
        self.broken(lambda r: r["vswr"].update(foldback_start=0.9))
        self.broken(lambda r: r["vswr"].update(reset_below=0.9))

    def test_accepts_the_edges_that_are_allowed(self):
        raw = copy.deepcopy(RAW)
        raw["vswr"].update(foldback_start=1.0, foldback_end=3.5, trip=3.5, reset_below=1.0)
        raw["temperature_c"].update(foldback_end=95.0, trip=95.0, reset_below=95.0)
        c = p.parse_config(raw)
        self.assertEqual((c.vswr_foldback_end, c.vswr_trip, c.temp_foldback_end_c, c.temp_trip_c), (3.5, 3.5, 95.0, 95.0))

    def test_equal_foldback_end_and_trip_trips_at_that_value(self):
        raw = copy.deepcopy(RAW)
        raw["vswr"].update(foldback_end=3.5)
        self.assertEqual(p.ProtectionModel(p.parse_config(raw)).step(p.Sample(3.5, 20.0)).state, p.TRIPPED)

    def test_a_file_that_is_not_an_object_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            for text in ("[]", "42", '"text"', "null"):
                path = Path(folder) / "protection.json"
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError, msg=text):
                    p.load_config(path)

    def test_a_file_that_is_not_json_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "protection.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                p.load_config(path)

    def test_a_missing_file_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            p.load_config(Path(tempfile.gettempdir()) / "synwave_no_such_protection_file.json")


if __name__ == "__main__":
    unittest.main()
