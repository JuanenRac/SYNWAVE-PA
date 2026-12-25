# Changelog

All notable changes to this project are documented here.

## [Unreleased]

- CI: the CodeQL actions are updated to their current revision.

## [0.0.2] - Up to date project information

- CI: a push starts the workflow only on `main`, so a pull request is checked once.
- Project manifest: `evidence` is now `simulator`, from `tests/test_protection.py` and `tests/test_modules_and_sequence.py` (the models of the amplifier protection and of its states fed with simulated values, `unittest`). The maturity does not change; nothing has run on hardware.
- The project manifest and the texts of the README files (eight languages) describe what the repository does today in place of calling it a skeleton.
- README (eight languages): the quick facts give the number of automated tests. The list of repositories includes SYNWAVE-IOS.

## [0.0.1] - Amplifier module and protection models

- Repository skeleton: Design folders, decibel and watt calculation and gate list; tests.

### Added

- Host models of the descriptor of an amplifier module and of which modules may work together (`calculations/modules.py`), and of the amplifier states from off to ready and muted, with RF only by an explicit authorization and latched faults (`calculations/sequence.py`). The setting of a reflected-power comparator for a coupler of limited directivity (`reflected_trip_setting_w`). Invented example figures; simulation only, with tests.

- Host model of the standing-wave-ratio and temperature protection (`calculations/protection.py`): foldback of the allowed power, latched trips that need a deliberate reset, and unknown or stale readings that allow no power. Every limit is read from `data/protection.json` and none is an approved design value. Tests with fixed values.

- Tests of the limits and failures of the protection model (`tests/test_protection_limits.py`): readings exactly on and just beside every limit, infinite and not-a-number readings, reset limits, and configuration files that are not objects or not JSON.

### Fixed

- Readings that no working sensor can give (a standing-wave ratio below 1, a temperature outside the range of its sensor, a negative age) no longer give full power: the model allows none and latches until a deliberate reset. The temperature range is set in `data/protection.json` (`valid_min`, `valid_max`), placeholders like the other values. Regression tests in `tests/test_protection_limits.py`, in the host model only.
- A not-a-number power or return loss no longer gives a not-a-number standing-wave ratio, and a not-a-number power no longer gives a not-a-number level: all three are refused. A not-a-number rated power or stale limit in the protection configuration is refused.

### Changed

- README (eight languages) brought up to date from the shared sources: what is here today and the features row of the status table now say what is in the repository.
- The limits of a unit are read from a private file outside the repository (`operating_model`, or the `SYNWAVE_PA_LIMITS` variable); without it no power is allowed. The standing-wave values in `data/protection.json` are now invented examples set low.
- The gate list now covers G0 to G9, all open; a test keeps the ten of them listed. Fabrication stays blocked.
- README (eight languages) and architecture page regenerated from the shared sources.
- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- README (eight languages): SYNWAVE-UPDATER added to the related repositories.
- The workflows use the newer pinned versions of the actions they call.

### Known limitations

- The protection model (`calculations/protection.py`) takes physically impossible readings as good ones and can allow full power with them: a standing-wave ratio below 1 (zero and negative values included), a temperature far below any real one (minus infinity included) and a negative reading age. Missing, stale and not-a-number readings are still refused.
