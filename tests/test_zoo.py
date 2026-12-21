import numpy as np
import pandas as pd
import pytest

import pypilzoo as pz
from conftest import entry


def test_tables(site):
    assert pz.animals().loc["blink", "specimens"] == 1
    assert list(pz.specimens("blink").index) == ["B-001"]
    assert pz.recordings().loc["rec_01", "tracker"] == "Test tracker"
    assert pz.recordings().loc["rec_01", "bytes"] == (site / "site/data/rec_01.h5").stat().st_size
    rec = pz.recordings().loc["rec_01"]
    assert rec.authors == ["A. Author"] and rec.license == "CC BY 4.0" and rec.url == "https://doi.org/10.1/rec"
    with pytest.raises(KeyError, match="No artifact"):
        pz.specimens("nothing")


def test_specimen_csv_and_alias(site):
    trace = pz.specimen("OLD1")
    assert trace.id == "B-001"
    assert trace.eyes == ["left"] and trace.channels == ["gaze_x_left", "gaze_y_left"]
    assert trace.pupil("left").isna().sum() == 30
    assert trace.windows.to_dict("records") == [dict(id="B-001", animal="blink", start=2000.0, end=2300.0)]
    assert trace.sampling_rate == 100.0


def test_specimen_with_context(site):
    trace = pz.specimen("B-001", context="1 s")
    assert trace.data.time_ms.iloc[0] == 1000.0 and trace.data.time_ms.iloc[-1] == 3290.0
    assert trace.eyes == ["left", "right"]


def test_recording_is_cached_and_checked(site):
    trace = pz.recording("rec_01")
    assert len(trace.data) == 1000 and list(trace.windows.id) == ["B-001", "D-001"]
    cached = pz.data_dir() / "recordings/rec_01/rec_01.h5"
    assert cached.exists()
    pz._zoo._recordings.clear()
    cached.write_bytes(b"changed")
    assert len(pz.recording("rec_01").data) == 1000


def test_specimen_from_an_external_recording(site):
    path = site / "site/data/rec_01.h5"
    external = dict(entry(path), url="https://doi.org/10.1/ext", download=path.as_uri(), format="zoo-hdf5",
                    license="CC0")
    pz.catalog()["specimens"][0].update(recording=None, source=dict(external=external))
    trace = pz.specimen("B-001", context="1 s")
    assert trace.data.time_ms.iloc[0] == 1000.0 and trace.data.time_ms.iloc[-1] == 3290.0
    assert (pz.data_dir() / "recordings/B-001/rec_01.h5").exists()
    del external["download"]
    pz.set_data_dir(site / "elsewhere")
    with pytest.raises(OSError, match="https://doi.org/10.1/ext"):
        pz.specimen("B-001", context="1 s")
    external.update(format="edf", download=path.as_uri())
    with pytest.raises(NotImplementedError, match="edf"):
        pz.specimen("B-001", context="1 s")


def test_recording_file(site):
    path = pz.data_dir() / "recordings/rec_01/rec_01.h5"
    assert pz.recording_file("rec_01", download=False) is None
    assert pz.recording_file("rec_01") == path and path.exists()
    assert pz.recording_file("rec_01", download=False) == path
    path.write_bytes(b"changed")
    assert pz.recording_file("rec_01", download=False) is None
    with pytest.raises(KeyError, match="No recording"):
        pz.recording_file("nothing")


def test_recording_without_download(site):
    del pz.catalog()["recordings"]["rec_01"]["download"]
    with pytest.raises(OSError, match="https://doi.org/10.1/rec"):
        pz.recording("rec_01")


def test_downloads_are_announced(site, capsys):
    pz.specimen("B-001")
    assert f"B-001.csv (0.0 MB) to {pz.data_dir() / 'specimens'}" in capsys.readouterr().err
    pz.recording("rec_01")
    assert "rec_01.h5" in capsys.readouterr().err
    pz.specimen("B-001")
    assert not capsys.readouterr().err


def test_set_data_dir(site, tmp_path):
    pz.set_data_dir(tmp_path / "elsewhere")
    pz.specimen("B-001")
    assert (tmp_path / "elsewhere/specimens/B-001.csv").exists()


def test_checksum_mismatch(site):
    (site / "site/data/B-001.csv").write_text("time_ms\n0\n")
    with pytest.raises(OSError, match="checksum"):
        pz.specimen("B-001")
    assert not list(pz.data_dir().glob("specimens/*"))


def test_example_keeps_the_artifact_windows(site):
    trace = pz.example("drift")
    assert trace.id == "rec_01" and list(trace.windows.id) == ["D-001"]


def test_offline_uses_the_cached_catalog(site, tmp_path):
    pz.data_dir().mkdir(parents=True, exist_ok=True)
    (pz.data_dir() / "catalog.json").write_text((site / "site/data/catalog.json").read_text())
    pz.set_site(tmp_path / "missing")
    with pytest.warns(UserWarning, match="Could not read"):
        assert pz.catalog()["schema_version"] == 4


def test_offline_without_a_cached_catalog(site, tmp_path):
    pz.set_site(tmp_path / "missing")
    with pytest.raises(OSError, match="online once"):
        pz.catalog()


def test_plot(site):
    pytest.importorskip("matplotlib")
    import matplotlib
    matplotlib.use("Agg")
    assert len(pz.plot("blink").axes) == 1
    assert len(pz.plot("drift").axes) == 1


def test_recording_extras(site):
    trace = pz.recording("rec_01")
    assert trace.channels == ["luminance"] and trace.units == {"luminance": "cd/m2"}
    assert list(trace.events.label) == ["start", "probe"]
    assert trace.setup["physical_screen_size"] == dict(value=[520.0, 330.0], unit="mm")
    assert pz.specimen("B-001").events.empty


def test_write_and_read_zoo_hdf5(tmp_path):
    time = np.arange(0, 1000, 2.0)
    pupil = np.where((time >= 300) & (time < 350), np.nan, 4.0)
    setup = dict(screen_resolution=dict(value=[1920, 1080], unit="px", description="Width and height"),
                 ipd=63.0)
    written = pz.write_zoo_hdf5(tmp_path / "rec.h5", dict(time_ms=time[::-1], pupil_right=pupil[::-1],
                                                          gaze_x_right=time[::-1] / 2),
                                units={"gaze_x_right": "px"}, labels={"gaze_x_right": "Gaze x"},
                                events=[(100.0, "onset"), (600.0, "probe")], setup=setup, tracker="Tobii",
                                sampling_rate=500, measure="Pupil diameter (mm)", time_origin="session start")
    assert written == entry(tmp_path / "rec.h5")

    trace = pz.read_zoo_hdf5(tmp_path / "rec.h5")
    assert trace.id == "rec" and list(trace.data) == ["time_ms", "pupil_right", "valid_right", "gaze_x_right"]
    assert trace.data.time_ms.is_monotonic_increasing and trace.data.valid_right.sum() == 475
    assert trace.units == {"gaze_x_right": "px"} and trace.info["labels"] == {"gaze_x_right": "Gaze x"}
    assert trace.events.to_dict("records") == [dict(time_ms=100.0, label="onset"), dict(time_ms=600.0, label="probe")]
    assert trace.setup == dict(screen_resolution=setup["screen_resolution"], ipd=dict(value=63.0, unit=None))
    assert (trace.info["tracker"], trace.sampling_rate, trace.info["measure"]) == ("Tobii", 500.0,
                                                                                   "Pupil diameter (mm)")
    assert trace.info["attrs"]["time_origin"] == "session start"
    assert trace.info["attrs"]["validity"] == "1 = observed and unmasked"

    pz.write_zoo_hdf5(tmp_path / "again.h5", trace)
    again = pz.read_zoo_hdf5(tmp_path / "again.h5")
    assert again.data.equals(trace.data) and again.events.equals(trace.events)
    assert {k: v for k, v in again.info.items() if k != "id"} == trace.info


def test_write_a_zoo_recording_again(site, tmp_path):
    trace = pz.recording("rec_01")
    assert trace.info["measure"] == "Area" and trace.info["attrs"]["pupil_measure"] == "Area (file)"
    assert trace.setup["camera_position"] == dict(value=[25.0, -90.0, 500.0], unit=["deg", "deg", "mm"],
                                                  description="Polar, azimuth, distance")
    pz.write_zoo_hdf5(tmp_path / "rec_01.h5", trace)
    again = pz.read_zoo_hdf5(tmp_path / "rec_01.h5")
    assert again.data.equals(trace.data)
    assert (again.units, again.setup, again.sampling_rate) == (trace.units, trace.setup, 100.0)
    assert again.events.equals(trace.events)
    assert again.info["measure"] == "Area" and again.info["attrs"]["time_origin"] == trace.info["attrs"]["time_origin"]
