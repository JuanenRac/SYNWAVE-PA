# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Added

- Host model of the standing-wave-ratio and temperature protection (`calculations/protection.py`): foldback of the allowed power, latched trips that need a deliberate reset, and unknown or stale readings that allow no power. Every limit is read from `data/protection.json` and none is an approved design value. Tests with fixed values.

- Tests of the limits and failures of the protection model (`tests/test_protection_limits.py`): readings exactly on and just beside every limit, infinite and not-a-number readings, reset limits, and configuration files that are not objects or not JSON.

### Fixed

- Readings that no working sensor can give (a standing-wave ratio below 1, a temperature outside the range of its sensor, a negative age) no longer give full power: the model allows none and latches until a deliberate reset. The temperature range is set in `data/protection.json` (`valid_min`, `valid_max`), placeholders like the other values. Regression tests in `tests/test_protection_limits.py`, in the host model only.
- A not-a-number power or return loss no longer gives a not-a-number standing-wave ratio, and a not-a-number power no longer gives a not-a-number level: all three are refused. A not-a-number rated power or stale limit in the protection configuration is refused.

### Changed

- The example standing-wave limits now trip at a reading of 1.86 (foldback from 1.3, reset at or below 1.5), so that a true ratio of 2 read through a coupler of limited directivity is not missed; before, the trip was at 3.5. Still example values, not approved ones.
- The gate list now covers G0 to G9, all open; a test keeps the ten of them listed. Fabrication stays blocked.
- README (eight languages) and architecture page regenerated from the shared sources.
- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- README (eight languages): SYNWAVE-UPDATER added to the related repositories.
- The workflows use the newer pinned versions of the actions they call.

### Known limitations

- The protection model (`calculations/protection.py`) takes physically impossible readings as good ones and can allow full power with them: a standing-wave ratio below 1 (zero and negative values included), a temperature far below any real one (minus infinity included) and a negative reading age. Missing, stale and not-a-number readings are still refused.

## [0.0.1]

- Repository skeleton: Design folders, decibel and watt calculation and gate list; tests.
