# Changelog

## Unreleased

### Added

- `write_zoo_hdf5()`: write samples, events, setup and units as a zoo HDF5 file
- `read_zoo_hdf5()` is public and returns a `Trace`, with the file's attributes,
  column labels and setup descriptions
- `draft_contribution(recording=...)`: refer to the whole recording in another
  archive, checked against the local file
- `save(..., recording="eyelink_02")`: file such a draft under a registered zoo
  recording with the same file
- `specimen(sid, context=...)` also cuts from such an external recording
- `recordings()` has the archive of each recording: `url`, `license`, `authors`,
  `download`

### Changed

- Reads catalog version 4 (no datasets), older catalogs are refused
- Recordings are downloaded from `download` into `recordings/<id>/`
- Columns of zoo HDF5 files are read in zoo order (time, pupil, validity, rest)

### Removed

- `datasets()`

## 0.1.2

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

