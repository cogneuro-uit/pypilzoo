import pandas as pd
import pytest

import pypilzoo as pz


def test_tables(site):
    assert pz.animals().loc["blink", "specimens"] == 1
    assert list(pz.specimens("blink").index) == ["B-001"]
    assert pz.recordings().loc["rec_01", "tracker"] == "Test tracker"
    assert pz.recordings().loc["rec_01", "bytes"] == (site / "site/data/rec_01.h5").stat().st_size
    test = pz.datasets().loc["test"]
    assert test.authors == ["A. Author"] and test.license == "CC BY 4.0" and test.doi == ""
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
    cached = pz.data_dir() / "recordings/test/rec_01.h5"
    assert cached.exists()
    pz._zoo._recordings.clear()
    cached.write_bytes(b"changed")
    assert len(pz.recording("rec_01").data) == 1000


def test_recording_file(site):
    path = pz.data_dir() / "recordings/test/rec_01.h5"
    assert pz.recording_file("rec_01", download=False) is None
    assert pz.recording_file("rec_01") == path and path.exists()
    assert pz.recording_file("rec_01", download=False) == path
    path.write_bytes(b"changed")
    assert pz.recording_file("rec_01", download=False) is None
    with pytest.raises(KeyError, match="No recording"):
        pz.recording_file("nothing")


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
        assert pz.catalog()["schema_version"] == 3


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
