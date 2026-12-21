# pypilzoo

[![PyPI](https://img.shields.io/pypi/v/pypilzoo)](https://pypi.org/project/pypilzoo/)
[![Python](https://img.shields.io/pypi/pyversions/pypilzoo)](https://pypi.org/project/pypilzoo/)
[![Tests](https://github.com/cogneuro-uit/pypilzoo/actions/workflows/test.yml/badge.svg)](https://github.com/cogneuro-uit/pypilzoo/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/pypi/l/pypilzoo)](LICENSE)

Load the specimens and recordings of the [Pupil Zoo](https://cogneuro-uit.github.io/pupil-zoo/),
a visual field guide to artifacts in pupillometry data.

```sh
pip install pypilzoo
```

The plots need matplotlib, which is not installed with pypilzoo.

```python
import pypilzoo as pz

pz.animals()                      # the artifacts
pz.specimens("comb")              # the specimens of one artifact
pz.plot("comb")                   # one panel per specimen

c = pz.specimen("C-002")          # samples as a pandas DataFrame in c.data
c.pupil("right")                  # invalid samples as NaN

rec = pz.example("comb")          # the whole recording
rec.windows                       # the comb windows in it (ms)
rec.events, rec.setup, rec.units  # markers, setup values and column units
pz.recording_file("eyelink_01")   # the recording's file, downloaded if needed
pz.recordings()                   # their archives: url (DOI), license, authors
```

Files are downloaded once, checked against the zoo's checksums and kept in
`~/.local/share/pypilzoo`. Each download says where it goes.
`pz.set_data_dir("data")` keeps them in another folder, `pz.set_data_dir(".")`
in the current one. The catalog is read from the website. Offline, the last
copy is used. `pz.set_site("path/to/_site")` reads a local build of the zoo.

Each `Trace` has `data` with `time_ms`, `pupil_<eye>` and `valid_<eye>`
(1 = observed and unmasked), plus extra columns such as gaze or luminance.
Recordings can also carry events and setup values such as the screen size.
`pupil(eye)`
gives the pupil with invalid samples as NaN.

## Contribute a specimen

```python
s = pz.draft_contribution(time_ms=t, left=pupil_l, right=pupil_r,   # numpy arrays
                          window=("12.3 s", "12.9 s"), animal="blink",
                          note="Only in the left eye", tracker="Tobii Spectrum",
                          measure="Pupil diameter (mm)")
s.plot()      # check what the zoo will show
s.report()    # writes a zip and opens a prefilled issue on the zoo
```

Drag the zip into the issue form. Leave out `animal` if you are unsure what
it is. Instead of the keywords, `data` takes any columns by name, such as a
dict of arrays or a DataFrame with `time_ms`, `pupil_<eye>` and extra
columns like `gaze_x_left`, or a trace from the zoo. All samples given are kept.

### Send in the whole recording

The zoo can link the specimen to your whole recording. Write it as a zoo
HDF5 file, put it into your own archive item (Figshare, Zenodo, ...) and give
the item's URL and license:

```python
pz.write_zoo_hdf5("rec.h5", data, units={"gaze_x_left": "px"},
                  events=markers, tracker="Tobii Spectrum",
                  measure="Pupil diameter (mm)", sampling_rate=600)
s = pz.draft_contribution(data, window=("12.3 s", "12.9 s"), context="2 s",
                          animal="blink", recording=dict(
                              url="https://doi.org/10.6084/m9.figshare.123",
                              license="CC-BY-4.0", path="rec.h5"))
s.report()
```

The draft keeps `context` around the window, takes size and checksum from
`path` and checks that its samples are those of the file. `window` and
`time_ms` are on the recording's clock. `pz.read_zoo_hdf5("rec.h5")` reads
the file back as a `Trace`.

Curators can write a draft straight into a checkout of the zoo, or read a zip
from an issue and file it:

```python
pz.draft_contribution("contribution-20261221-101500.zip").save("../pupil-zoo", "B-009")
pz.draft_contribution(pz.recording("eyelink_04"), window=(52100, 52800),
                      animal="comb").save("../pupil-zoo", "C-006")
```

A draft taken from a zoo recording keeps `context` (300 ms) around the window
and refers to the recording instead of standing alone. A draft with an
external recording keeps that reference, or refers to a zoo recording once
the archive is registered as a zoo recording, with the same file:

```python
s.save("../pupil-zoo", "B-010", recording="smith_01")
```

## License

MIT. The zoo's data carry their own licenses, listed on the website.

## Development

```sh
pip install -e ".[test]"
pytest
```
