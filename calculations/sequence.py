# =============================================================================
# SYNWAVE - calculations/sequence.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# CERN-OHL-S-2.0 - see LICENSE
# =============================================================================
"""States of a power amplifier from off to carrying RF.

A host model. Each step forward needs its own condition and nothing is skipped: identity of the modules, interlocks and cooling, supply, bias. The end of
the sequence is ready and muted; RF needs an explicit authorization. A lost condition once up latches a fault with the first cause; a reset leads to off,
never to RF. A time limit applies to every step. It commands nothing.
"""
from __future__ import annotations

OFF = "PA_OFF"
CONTROL_BOOT = "PA_CONTROL_BOOT"
INTERLOCK_CHECK = "PA_INTERLOCK_CHECK"
POWER_RAMP = "PA_POWER_RAMP"
BIAS_CHECK = "PA_BIAS_CHECK"
READY_MUTED = "PA_READY_MUTED"
RF_ACTIVE = "PA_RF_ACTIVE"
FAULT = "PA_FAULT_LATCHED"

# The step that each state waits for, and what comes after it.
STEPS = {CONTROL_BOOT: ("identity_ok", INTERLOCK_CHECK), INTERLOCK_CHECK: ("cooling_ok", POWER_RAMP),
         POWER_RAMP: ("supply_ok", BIAS_CHECK), BIAS_CHECK: ("bias_ok", READY_MUTED)}
# What has to stay true once it has been met.
ORDER = ("identity_ok", "cooling_ok", "supply_ok", "bias_ok")


class AmplifierSequence:
    def __init__(self, step_timeout_ms: int):
        if step_timeout_ms <= 0:
            raise ValueError("the step time limit must be above zero")
        self.step_timeout_ms = step_timeout_ms
        self.state = OFF
        self.cause = ""
        self._since = 0

    def power_up(self, now_ms: int) -> bool:
        if self.state != OFF:
            return False
        self.state, self._since = CONTROL_BOOT, now_ms
        return True

    def step(self, now_ms: int, inputs: dict[str, bool]) -> str:
        """Advance with the latest conditions. A condition that is absent counts as false."""
        if self.state in (OFF, FAULT):
            return self.state
        if inputs.get("interlock_closed") is not True:
            return self.fault("interlock_closed")
        for name in self._met():
            if inputs.get(name) is not True:
                return self.fault(name)
        if self.state in STEPS:
            name, following = STEPS[self.state]
            if inputs.get(name) is True:
                self.state, self._since = following, now_ms
            elif now_ms - self._since > self.step_timeout_ms:
                return self.fault(name + " timeout")
        return self.state

    def authorize_rf(self, inputs: dict[str, bool]) -> bool:
        """The explicit order to carry RF, only from ready and muted with everything true."""
        if self.state != READY_MUTED or not all(inputs.get(n) is True for n in (*ORDER, "interlock_closed")):
            return False
        self.state = RF_ACTIVE
        return True

    def mute(self) -> None:
        if self.state == RF_ACTIVE:
            self.state = READY_MUTED

    def power_down(self) -> None:
        if self.state != FAULT:
            self.state = OFF

    def fault(self, cause: str) -> str:
        if self.state != FAULT:
            self.state, self.cause = FAULT, cause
        return self.state

    def reset(self, inputs: dict[str, bool]) -> bool:
        if self.state != FAULT or inputs.get("interlock_closed") is not True:
            return False
        self.state, self.cause = OFF, ""
        return True

    def _met(self) -> tuple[str, ...]:
        """The conditions already passed in the current state."""
        if self.state in (READY_MUTED, RF_ACTIVE):
            return ORDER
        return ORDER[:list(STEPS).index(self.state)]
