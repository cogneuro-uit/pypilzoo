# Changelog

## Unreleased

### Added

- `datasets()`: the datasets the recordings come from
- `recordings()` has a column `bytes`

### Changed

- Updated docstrings of `catalog()` and `Trace.info` 

## 0.1.1

### Added

- `recording_file(rid, download=True)`: the local file of a recording

## 0.1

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

