# SYNWAVE-PA architecture

The design of separate FM and DAB power amplifier stages with their filters and cooling.

It is fed by the low-level RF output of the carrier. Transistors are candidates, not approved parts, and no power rating is claimed.

Flow: RF output (low level) -> SYNWAVE-PA (FM and DAB stages) -> Antenna (through filters).

## Today

Empty design folders, a decibel and watt calculation with tests, a host model of the standing-wave-ratio and temperature protection (foldback, latched trips, unknown readings allow no power) with tests, and a gate list with every gate open.

![Architecture](../images/architecture.svg)
