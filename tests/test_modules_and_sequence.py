# =============================================================================
# SYNWAVE - tests/test_modules_and_sequence.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""Module descriptors, sets of modules, the amplifier sequence and the setting of the reflected-power comparator. Invented figures."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "calculations"))
import modules as m  # noqa: E402
import protection as p  # noqa: E402
import sequence as s  # noqa: E402

RAW = {"module_id": "example-1", "band": "fm", "supply_v": 40.0, "rated_power_w": 100.0, "input_min_dbm": 0.0, "input_max_dbm": 6.0,
       "firmware_version": "0.0.1", "calibration_id": "example"}
ALL = {"interlock_closed": True, "identity_ok": True, "cooling_ok": True, "supply_ok": True, "bias_ok": True}


def module(**changes) -> m.Module:
    return m.parse_module(dict(RAW, **changes))


def ready() -> s.AmplifierSequence:
    amp = s.AmplifierSequence(500)
    amp.power_up(0)
    for now in range(1, 5):
        amp.step(now, ALL)
    return amp


class ModuleTest(unittest.TestCase):
    def test_a_complete_set_is_accepted(self):
        pair = [module(), module(module_id="example-2")]
        self.assertEqual(m.set_problems(pair, "fm", 40.0, m.allowed_counts()), [])

    def test_every_mismatch_is_named(self):
        bad = [module(), module(), module(module_id="x", band="dab", supply_v=50.0)]
        found = " ".join(m.set_problems(bad, "fm", 40.0, (1, 2)))
        for text in ("not an allowed number", "appears twice", "another band", "supply voltage"):
            self.assertIn(text, found)
        self.assertTrue(m.set_problems([module()], "fm", math.nan, (1,)))
        self.assertTrue(m.set_problems([], "fm", 40.0, (1,)))

    def test_incomplete_or_impossible_descriptors_are_refused(self):
        missing = dict(RAW)
        del missing["calibration_id"]
        for raw in (missing, dict(RAW, extra=1), dict(RAW, band="am"), dict(RAW, supply_v=0), dict(RAW, rated_power_w=math.inf),
                    dict(RAW, module_id=""), dict(RAW, supply_v=True), dict(RAW, input_max_dbm=-1.0)):
            with self.assertRaises(ValueError):
                m.parse_module(raw)


class SequenceTest(unittest.TestCase):
    def test_goes_step_by_step_and_ends_muted(self):
        amp = s.AmplifierSequence(500)
        self.assertTrue(amp.power_up(0))
        seen = [amp.step(now, ALL) for now in range(1, 6)]
        self.assertEqual(seen, [s.INTERLOCK_CHECK, s.POWER_RAMP, s.BIAS_CHECK, s.READY_MUTED, s.READY_MUTED])

    def test_rf_only_by_authorization(self):
        amp = ready()
        self.assertFalse(amp.authorize_rf({}))
        self.assertTrue(amp.authorize_rf(ALL))
        amp.mute()
        self.assertEqual(amp.state, s.READY_MUTED)

    def test_a_lost_condition_latches_the_first_cause(self):
        for name in ALL:
            amp = ready()
            amp.authorize_rf(ALL)
            self.assertEqual(amp.step(10, dict(ALL, **{name: False})), s.FAULT)
            self.assertEqual(amp.cause, name)
            amp.fault("later")
            amp.power_down()
            self.assertEqual((amp.state, amp.cause), (s.FAULT, name))

    def test_a_step_has_a_time_limit_and_reset_leads_to_off(self):
        amp = s.AmplifierSequence(500)
        amp.power_up(0)
        self.assertEqual(amp.step(501, {"interlock_closed": True}), s.FAULT)
        self.assertEqual(amp.cause, "identity_ok timeout")
        self.assertFalse(amp.reset({}))
        self.assertTrue(amp.reset(ALL))
        self.assertEqual(amp.state, s.OFF)
        self.assertFalse(amp.authorize_rf(ALL))


class ComparatorTest(unittest.TestCase):
    def test_the_directivity_of_the_coupler_lowers_the_setting(self):
        ideal = p.reflected_trip_setting_w(100.0, 3.0, math.inf)
        self.assertAlmostEqual(ideal, 25.0)
        self.assertAlmostEqual(p.reflected_trip_setting_w(100.0, 3.0, 20.0), 16.0)

    def test_a_coupler_that_cannot_see_the_trip_is_refused(self):
        for args in ((100.0, 1.2, 10.0), (0.0, 3.0, 20.0), (100.0, 1.0, 20.0), (100.0, 3.0, math.nan)):
            with self.assertRaises(ValueError):
                p.reflected_trip_setting_w(*args)


if __name__ == "__main__":
    unittest.main()
