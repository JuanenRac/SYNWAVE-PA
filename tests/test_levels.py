# =============================================================================
# SYNWAVE - tests/test_levels.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "calculations"))
from levels import dbm_to_watts, watts_to_dbm  # noqa: E402


class LevelsTest(unittest.TestCase):
    def test_known_points(self):
        self.assertAlmostEqual(dbm_to_watts(30), 1.0)
        self.assertAlmostEqual(watts_to_dbm(1000), 60.0)

    def test_zero_watts_has_no_level(self):
        with self.assertRaises(ValueError):
            watts_to_dbm(0)


if __name__ == "__main__":
    unittest.main()
