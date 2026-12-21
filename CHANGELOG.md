# Changelog

All notable changes to pypilzoo. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `datasets()`: the datasets the recordings come from, with title, authors,
  DOI, license, URL and description, for citing them.
- `recordings()` has a column `bytes`, the size of each recording's file.

### Changed

- The docstrings of `catalog()` and `Trace.info` say that they are the zoo's
  raw data and change with its catalog format. Use the other functions for a
  stable interface.

## [0.1.1] - 2026-12-21

### Added

- `recording_file(rid, download=True)`: the local file of a recording,
  downloaded and checked if needed. With `download=False`, the file if it is
  already here and checked, otherwise `None`.

## [0.1] - 2026-12-21

First release.

### Added

- Browse the zoo with `animals()`, `specimens()` and `recordings()`.
- Load samples as a `Trace` with `specimen()`, `recording()` and `example()`,
  including events, setup values, column units and the specimen windows.
- `plot()` draws one panel per specimen of an artifact (needs matplotlib).
- `draft_contribution()` prepares a new specimen as a zip and a prefilled
  issue, or writes it into a checkout of the zoo.
- Downloads are checked against the zoo's checksums and kept in
  `~/.local/share/pypilzoo`, or in a folder set with `set_data_dir()`.
- `set_site()` reads another copy of the zoo, such as a local build.

[Unreleased]: https://github.com/cogneuro-uit/pypilzoo/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/cogneuro-uit/pypilzoo/compare/v0.1...v0.1.1
[0.1]: https://github.com/cogneuro-uit/pypilzoo/releases/tag/v0.1
