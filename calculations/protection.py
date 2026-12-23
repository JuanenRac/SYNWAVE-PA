# =============================================================================
# SYNWAVE - calculations/protection.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""Model of the standing-wave-ratio and temperature protection of a power stage.

This is a host model, not a design: every threshold comes from data/protection.json and none of them is an approved value for a real amplifier. The model
turns a measured standing-wave ratio and a measured temperature into the share of the rated power that may be used. A reading that is missing, stale or
not a number counts as unknown and allows no power. A reading that no working sensor can give (a ratio below 1, a temperature outside the range of its
sensor, a negative age) is not trusted either and latches, as a trip does: it is never clamped to the range. A latch stays until it is reset on purpose
with readings back inside the reset limits.

The shipped file holds invented example values. A unit reads its own from a private file (operating_model); without it no power is allowed.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "data" / "protection.json"
# The limits of a unit: a file of the same shape, kept outside the repository.
LIMITS_VARIABLE = "SYNWAVE_PA_LIMITS"

OK = "ok"
FOLDBACK = "foldback"
TRIPPED = "tripped"
UNKNOWN = "unknown"

OUT_OF_RANGE = "a reading is outside the physical range of its sensor"


def vswr_from_powers(forward_w: float, reflected_w: float) -> float:
    """Standing-wave ratio from the forward and the reflected power; infinite when everything comes back."""
    if not (0 < forward_w < math.inf and reflected_w >= 0):
        raise ValueError("the forward power must be above zero and the reflected power cannot be negative")
    gamma = math.sqrt(reflected_w / forward_w)
    if gamma >= 1:
        return math.inf
    return (1 + gamma) / (1 - gamma)


def vswr_from_return_loss(return_loss_db: float) -> float:
    """Standing-wave ratio from a return loss in decibels (a positive number)."""
    if not return_loss_db >= 0:
        raise ValueError("a return loss cannot be negative")
    gamma = 10 ** (-return_loss_db / 20)
    if gamma >= 1:
        return math.inf
    return (1 + gamma) / (1 - gamma)


def reflected_trip_setting_w(forward_w: float, trip_vswr: float, directivity_db: float) -> float:
    """Reflected power at which to set a comparator so that a standing-wave ratio of `trip_vswr` cannot pass unseen.

    A coupler of limited directivity leaks part of the forward wave into the reflected port, and in the worst phase the two subtract: the port reads less
    than what comes back. The setting is that lowest reading.
    """
    if not (0 < forward_w < math.inf and 1 < trip_vswr < math.inf and directivity_db > 0):
        raise ValueError("the forward power, the trip ratio and the directivity must be possible values")
    lowest = (trip_vswr - 1) / (trip_vswr + 1) - 10 ** (-directivity_db / 20)
    if not lowest > 0:
        raise ValueError("this directivity cannot tell that standing-wave ratio from a matched load")
    return forward_w * lowest ** 2


def _ramp(value: float, start: float, end: float) -> float:
    """1 up to start, 0 from end on, a straight line between."""
    if value <= start:
        return 1.0
    if value >= end:
        return 0.0
    return (end - value) / (end - start)


@dataclass(frozen=True)
class Config:
    rated_power_w: float
    vswr_foldback_start: float
    vswr_foldback_end: float
    vswr_trip: float
    vswr_reset: float
    temp_foldback_start_c: float
    temp_foldback_end_c: float
    temp_trip_c: float
    temp_reset_c: float
    stale_after_s: float
    temp_valid_min_c: float
    temp_valid_max_c: float


def parse_config(raw: dict) -> Config:
    try:
        vswr, temp = raw["vswr"], raw["temperature_c"]
        config = Config(
            rated_power_w=float(raw["rated_power_w"]),
            vswr_foldback_start=float(vswr["foldback_start"]),
            vswr_foldback_end=float(vswr["foldback_end"]),
            vswr_trip=float(vswr["trip"]),
            vswr_reset=float(vswr["reset_below"]),
            temp_foldback_start_c=float(temp["foldback_start"]),
            temp_foldback_end_c=float(temp["foldback_end"]),
            temp_trip_c=float(temp["trip"]),
            temp_reset_c=float(temp["reset_below"]),
            stale_after_s=float(raw["stale_after_s"]),
            temp_valid_min_c=float(temp["valid_min"]),
            temp_valid_max_c=float(temp["valid_max"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"protection model configuration is incomplete: {error}") from error
    if not (config.rated_power_w > 0 and config.stale_after_s > 0):
        raise ValueError("the rated power and the stale limit must be above zero")
    if not 1 <= config.vswr_foldback_start < config.vswr_foldback_end <= config.vswr_trip:
        raise ValueError("standing-wave limits must satisfy 1 <= foldback start < foldback end <= trip")
    if not 1 <= config.vswr_reset <= config.vswr_foldback_end:
        raise ValueError("the standing-wave reset limit must lie between 1 and the end of the foldback")
    if not config.temp_foldback_start_c < config.temp_foldback_end_c <= config.temp_trip_c:
        raise ValueError("temperature limits must satisfy foldback start < foldback end <= trip")
    if not config.temp_reset_c <= config.temp_foldback_end_c:
        raise ValueError("the temperature reset limit cannot be above the end of the foldback")
    if not (-math.inf < config.temp_valid_min_c < min(config.temp_foldback_start_c, config.temp_reset_c)
            and config.temp_trip_c <= config.temp_valid_max_c < math.inf):
        raise ValueError("the range of the temperature sensor must be finite and hold the foldback, reset and trip limits")
    return config


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    return parse_config(json.loads(Path(path).read_text(encoding="utf-8")))


def operating_model(path: str | Path | None = None) -> ProtectionModel:
    """The model with the limits of this unit, from `path` or the file named by SYNWAVE_PA_LIMITS.

    Without a file the model allows no power. A file that is there but wrong raises ValueError.
    """
    path = path or os.environ.get(LIMITS_VARIABLE)
    if not path or not Path(path).is_file():
        return ProtectionModel(None)
    return ProtectionModel(load_config(Path(path)))


@dataclass(frozen=True)
class Sample:
    """One reading. None means that nothing was heard; age_s is how old the reading is."""
    vswr: float | None
    temp_c: float | None
    age_s: float = 0.0


@dataclass(frozen=True)
class Decision:
    state: str
    allowed_fraction: float
    allowed_power_w: float
    reason: str


class ProtectionModel:
    def __init__(self, config: Config | None):
        self.config = config
        self._latched = ""

    @property
    def tripped(self) -> bool:
        return bool(self._latched)

    def _decision(self, state: str, fraction: float, reason: str) -> Decision:
        return Decision(state, fraction, fraction * self.config.rated_power_w if self.config else 0.0, reason)

    def _impossible(self, sample: Sample) -> bool:
        """True when a value that is there cannot come from a working sensor. A not-a-number compares false and is left to _usable."""
        c = self.config
        return ((sample.vswr is not None and sample.vswr < 1)
                or (sample.temp_c is not None and (sample.temp_c < c.temp_valid_min_c or sample.temp_c > c.temp_valid_max_c))
                or (sample.age_s is not None and sample.age_s < 0))

    def _usable(self, sample: Sample) -> bool:
        values = (sample.vswr, sample.temp_c, sample.age_s)
        if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in values):
            return False
        return sample.age_s <= self.config.stale_after_s

    def step(self, sample: Sample) -> Decision:
        if self.config is None:
            return self._decision(UNKNOWN, 0.0, "no limits file is loaded")
        if self._latched:
            return self._decision(TRIPPED, 0.0, self._latched)
        if self._impossible(sample):
            self._latched = OUT_OF_RANGE
            return self._decision(TRIPPED, 0.0, self._latched)
        if not self._usable(sample):
            return self._decision(UNKNOWN, 0.0, "a reading is missing, stale or not a number")
        c = self.config
        assert sample.vswr is not None and sample.temp_c is not None
        if sample.vswr >= c.vswr_trip:
            self._latched = "standing-wave ratio reached the trip limit"
            return self._decision(TRIPPED, 0.0, self._latched)
        if sample.temp_c >= c.temp_trip_c:
            self._latched = "temperature reached the trip limit"
            return self._decision(TRIPPED, 0.0, self._latched)
        fraction = min(_ramp(sample.vswr, c.vswr_foldback_start, c.vswr_foldback_end),
                       _ramp(sample.temp_c, c.temp_foldback_start_c, c.temp_foldback_end_c))
        if fraction >= 1.0:
            return self._decision(OK, 1.0, "inside every limit")
        return self._decision(FOLDBACK, fraction, "power reduced by the standing-wave ratio or the temperature")

    def reset(self, sample: Sample) -> bool:
        """Clear a latched trip, but only with usable and possible readings below the reset limits."""
        if self.config is None:
            return False
        if not self._latched:
            return True
        if self._impossible(sample) or not self._usable(sample):
            return False
        assert sample.vswr is not None and sample.temp_c is not None
        if sample.vswr <= self.config.vswr_reset and sample.temp_c <= self.config.temp_reset_c:
            self._latched = ""
            return True
        return False
