# =============================================================================
# SYNWAVE - calculations/modules.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""The descriptor of an amplifier module and whether a set of modules may work together.

A host model. A module declares what it is; a set is accepted only when every module is complete, of the band the profile asks for, built for the voltage
the supply gives, not repeated, and there is an allowed number of them. No total power is computed: the sum of the ratings is not the power of a combined
stage. The allowed numbers come from data/modules.json, invented examples.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "data" / "modules.json"
BANDS = ("fm", "dab")


@dataclass(frozen=True)
class Module:
    module_id: str
    band: str
    supply_v: float
    rated_power_w: float
    input_min_dbm: float
    input_max_dbm: float
    firmware_version: str
    calibration_id: str


def parse_module(raw: dict) -> Module:
    """A module from its descriptor. Every field is required and nothing else is taken."""
    names = {f.name for f in fields(Module)}
    if not isinstance(raw, dict) or set(raw) != names:
        raise ValueError("a descriptor has exactly these fields: " + ", ".join(sorted(names)))
    text = ("module_id", "band", "firmware_version", "calibration_id")
    if not all(isinstance(raw[n], str) and raw[n] for n in text):
        raise ValueError("the identifiers of a descriptor cannot be empty")
    numbers = [raw[n] for n in names - set(text)]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in numbers):
        raise ValueError("a figure of a descriptor is not a number")
    module = Module(**raw)
    if module.band not in BANDS or module.supply_v <= 0 or module.rated_power_w <= 0 or module.input_min_dbm >= module.input_max_dbm:
        raise ValueError(f"module {module.module_id} has a figure that is not allowed")
    return module


def allowed_counts(path: Path = DEFAULT_CONFIG) -> tuple[int, ...]:
    return tuple(int(n) for n in json.loads(Path(path).read_text(encoding="utf-8"))["allowed_module_counts"])


def set_problems(modules: list[Module], band: str, supply_v: float, counts: tuple[int, ...], tolerance_pct: float = 2.0) -> list[str]:
    """Why the set may not work together; an empty list when it may."""
    found: list[str] = []
    if len(modules) not in counts:
        found.append(f"{len(modules)} modules is not an allowed number")
    if len({m.module_id for m in modules}) != len(modules):
        found.append("a module appears twice")
    for m in modules:
        if m.band != band:
            found.append(f"module {m.module_id} is of another band")
        if not abs(supply_v - m.supply_v) <= m.supply_v * tolerance_pct / 100:
            found.append(f"module {m.module_id} is not built for this supply voltage")
    return found
