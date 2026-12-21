"""A small zoo website in a temporary folder, read through file:// URLs."""
import hashlib
import json

import h5py
import numpy as np
import pytest

import pypilzoo as pz


def entry(path):
    data = path.read_bytes()
    return dict(file=path.name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


@pytest.fixture
def site(tmp_path, monkeypatch):
    pz.set_data_dir(tmp_path / "data")
    data = tmp_path / "site/data"
    data.mkdir(parents=True)
    time = np.arange(0, 10000, 10.0)
    with h5py.File(data / "rec_01.h5", "w") as h5:
        samples = h5.create_group("samples")
        samples["time_ms"] = time
        for eye, size in (("left", 400.0), ("right", 380.0)):
            pupil = np.full(time.size, size)
            valid = np.ones(time.size, np.uint8)
            valid[200:230] = 0
            samples[f"pupil_{eye}"], samples[f"valid_{eye}"] = pupil, valid
        samples["luminance"] = np.linspace(10, 20, time.size)
        samples["luminance"].attrs["unit"] = "cd/m2"
        h5["events/time_ms"] = [1000.0, 5000.0]
        h5["events/label"] = [b"start", b"probe"]
        h5["setup/screen_resolution"] = [1920, 1200]
        h5["setup/screen_resolution"].attrs["unit"] = "px"
        h5["setup/physical_screen_size"] = [520.0, 330.0]
        h5["setup/physical_screen_size"].attrs["unit"] = "mm"
        h5["setup/camera_position"] = [25.0, -90.0, 500.0]
        h5["setup/camera_position"].attrs.update(unit=["deg", "deg", "mm"], description="Polar, azimuth, distance")
        h5.attrs.update(pupil_measure="Area (file)", time_origin="source recording, milliseconds")
    rows = [f"{t},{400 - (2000 <= t < 2300) * 300},{int(not 2000 <= t < 2300)},{t / 10},540"
            for t in time[150:270]]
    (data / "B-001.csv").write_text("time_ms,pupil_left,valid_left,gaze_x_left,gaze_y_left\n"
                                    + "\n".join(rows) + "\n")
    (data / "D-001.csv").write_text("time_ms,pupil_left,valid_left,pupil_right,valid_right\n" + "\n".join(
        f"{t},400,1,380,1" for t in time[450:950]) + "\n")
    recording = dict(entry(data / "rec_01.h5"), id="rec_01", format="zoo-hdf5", dataset="test",
                     url=(data / "rec_01.h5").as_uri(), tracker="Test tracker", sampling_rate=100.0,
                     measure="Area", eyes=["left", "right"], start=0.0, end=9990.0,
                     description="Test session")

    def specimen(sid, animal, start, end, **fields):
        return dict(dict(id=sid, animals=[dict(id=animal, role="example")], signature=animal,
                         recording="rec_01", kind="trace", start=start, end=end, pad=500,
                         channels={}, events=[], views=[]), **fields)

    catalog = dict(schema_version=3, animals={
        "blink": dict(id="blink", title="Blink", subtitle="Brief loss", eye="both"),
        "drift": dict(id="drift", title="Drift", subtitle="Ratio", eye="ratio")},
        datasets={"test": dict(id="test", title="Test recordings", authors=["A. Author"], license="CC BY 4.0",
                               url="https://example.org/test")}, recordings={"rec_01": recording}, specimens=[
            specimen("B-001", "blink", 2000.0, 2300.0, featured=True, aliases=["OLD1"], description="A clean gap",
                     **entry(data / "B-001.csv")),
            specimen("D-001", "drift", 5000.0, 9000.0, **entry(data / "D-001.csv"))])
    (data / "catalog.json").write_text(json.dumps(catalog))
    pz.set_site(tmp_path / "site")
    pz._zoo._recordings.clear()
    yield tmp_path
    pz.set_site()
    pz.set_data_dir()
