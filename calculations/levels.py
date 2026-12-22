# =============================================================================
# SYNWAVE - calculations/levels.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""Conversion between decibels relative to one milliwatt and watts."""
from __future__ import annotations

import math


def dbm_to_watts(dbm: float) -> float:
    return 10 ** (dbm / 10) / 1000


def watts_to_dbm(watts: float) -> float:
    if not watts > 0:
        raise ValueError("a power level in dBm needs more than zero watts")
    return 10 * math.log10(watts * 1000)
