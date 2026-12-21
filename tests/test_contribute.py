import zipfile
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pytest
import yaml

import pypilzoo as pz


@pytest.fixture
def zoo(tmp_path):
    (tmp_path / "zoo/collection/specimens").mkdir(parents=True)
    return tmp_path / "zoo"


def front(folder):
    return yaml.safe_load((folder / "index.md").read_text().split("---\n")[1])


def arrays():
    time = np.arange(0, 2000, 4.0)
    left = np.full(time.size, 5.0)
    left[100:120] = np.nan
    return dict(time_ms=time, pupil_left=left, gaze_x_left=time / 10)


def test_draft_from_arrays(zoo):
    draft = pz.draft_contribution(arrays(), window=("0.4 s", 480), animal="blink", note="Short gap",
                                  measure="Pupil diameter (mm)", units={"gaze_x_left": "px"})
    assert list(draft.data) == ["time_ms", "pupil_left", "valid_left", "gaze_x_left"]
    assert draft.data.valid_left.sum() == 480 and draft.sampling_rate == 250.0
    assert draft.windows.to_dict("records") == [dict(id="draft", animal="blink", start=400.0, end=480.0)]

    folder = draft.save(zoo, "B-009")
    assert front(folder) == dict(id="B-009", animals=[dict(id="blink", role="example")],
                                 measure="Pupil diameter (mm)", sampling_rate=250.0, window_ms=[400.0, 480.0],
                                 channels=dict(gaze_x_left=dict(label="gaze_x_left", unit="px")))
    assert (folder / "index.md").read_text().endswith("Short gap\n")
    assert (folder / "samples.csv").read_text().splitlines()[101] == "400.0,,0,40.0"
    with pytest.raises(FileExistsError):
        draft.save(zoo, "B-009")
    with pytest.raises(ValueError, match="B-009"):
        draft.save(zoo, "b9")


def test_report_and_read_back(tmp_path, zoo, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    time = np.arange(0, 1000, 2.0)
    draft = pz.draft_contribution(time_ms=time, left=np.ones(time.size), right=np.ones(time.size),
                                  tracker="Tobii", events=[(100.0, "onset")], note="Odd dip")
    path = draft.report(browser=False)
    assert sorted(zipfile.ZipFile(path).namelist()) == ["events.csv", "index.md", "samples.csv"]
    query = parse_qs(urlsplit(capsys.readouterr().out.split()[-1]).query)
    assert query["template"] == ["sighting.yml"] and query["title"] == ["Sighting: new specimen"]
    assert query["tracker"] == ["Tobii, 500 Hz"] and query["observation"] == ["Odd dip"]
    assert path.name in query["figure"][0]

    relabelled = pz.draft_contribution(pz.draft_contribution(path, animal="comb"), role="uncertain")
    assert relabelled.info["animals"] == [dict(id="comb", role="uncertain")]
    again = pz.draft_contribution(path, animal="comb", role="uncertain")
    assert again.data.equals(draft.data) and list(again.events.label) == ["onset"]
    assert again.info["note"] == "Odd dip" and again.info["tracker"] == "Tobii"
    assert front(again.save(zoo, "C-006"))["animals"] == [dict(id="comb", role="uncertain")]


def test_draft_from_a_recording(site, zoo):
    draft = pz.draft_contribution(pz.recording("rec_01"), window=(4000, 4500), animal="blink", context="1 s")
    assert draft.data.time_ms.iloc[0] == 3000.0 and draft.data.time_ms.iloc[-1] == 5490.0
    assert draft.info["measure"] == "Area" and list(draft.events.label) == ["probe"]
    assert "note" not in draft.info
    folder = draft.save(zoo, "B-002")
    assert front(folder)["source"] == dict(recording="rec_01", window_ms=[4000.0, 4500.0], context_ms=1000.0)
    assert front(folder)["channels"] == dict(luminance=dict(label="luminance", unit="cd/m2"))
    assert pz.draft_contribution(folder).data.equals(draft.data)


def test_draft_from_a_specimen(site):
    draft = pz.draft_contribution(pz.specimen("B-001"))
    assert draft.info["note"] == "A clean gap" and draft.info["window_ms"] == [2000.0, 2300.0]


def test_needs_time_and_pupil():
    with pytest.raises(ValueError, match="time_ms"):
        pz.draft_contribution(dict(time_ms=[0, 1]))


def test_draft_with_an_external_recording(tmp_path, zoo, capsys):
    whole = arrays()
    written = pz.write_zoo_hdf5(tmp_path / "rec.h5", whole, units={"gaze_x_left": "px"})
    url = "https://doi.org/10.1234/rec"
    draft = pz.draft_contribution(whole, window=(400, 480), context=100, animal="blink", tracker="Tobii",
                                  measure="Pupil diameter (mm)", recording=dict(url=url, license="CC-BY-4.0", path=tmp_path / "rec.h5"))
    external = dict(url=url, file="rec.h5", bytes=written["bytes"], sha256=written["sha256"], format="zoo-hdf5",
                    license="CC-BY-4.0")
    assert draft.info["external"] == external and draft.info["context_ms"] == 100.0
    assert draft.data.time_ms.iloc[0] == 300.0 and draft.data.time_ms.iloc[-1] == 576.0

    path = draft.report(tmp_path, browser=False)
    figure = parse_qs(urlsplit(capsys.readouterr().out.split()[-1]).query)["figure"][0]
    assert f"Recording: {url} (rec.h5, 0.0 MB, license CC-BY-4.0)" in figure
    again = pz.draft_contribution(path)
    assert again.info["external"] == external and again.data.equals(draft.data)

    source = dict(external=external, window_ms=[400.0, 480.0], context_ms=100.0)
    assert front(again.save(zoo, "B-010")) == dict(id="B-010", animals=[dict(id="blink", role="example")],
                                                   tracker="Tobii", measure="Pupil diameter (mm)",
                                                   sampling_rate=250.0, source=source)
    (zoo / "collection/recordings").mkdir()
    with pytest.raises(FileNotFoundError, match="Register"):
        again.save(zoo, "B-011", recording="smith_01")
    (zoo / "collection/recordings/smith_01.yaml").write_text(f"id: smith_01\nsha256: {'0' * 64}\n")
    with pytest.raises(ValueError, match="sha256 differ"):
        again.save(zoo, "B-011", recording="smith_01")
    (zoo / "collection/recordings/smith_01.yaml").write_text(f"id: smith_01\nsha256: {written['sha256']}\n")
    registered = front(again.save(zoo, "B-011", recording="smith_01"))
    assert registered["source"] == dict(recording="smith_01", window_ms=[400.0, 480.0], context_ms=100.0)
    assert "tracker" not in registered and "measure" not in registered


def test_external_recording_is_checked(tmp_path, zoo):
    pz.write_zoo_hdf5(tmp_path / "rec.h5", arrays())
    other = dict(arrays(), pupil_left=np.full(500, 6.0))
    recording = dict(url="https://example.org/rec", license="CC0", path=tmp_path / "rec.h5")
    given = dict(window=(400, 480), measure="Area", recording=recording)
    with pytest.raises(ValueError, match="not those of"):
        pz.draft_contribution(other, **given)
    with pytest.raises(ValueError, match="window"):
        pz.draft_contribution(arrays(), **dict(given, window=None))
    with pytest.raises(ValueError, match="measure"):
        pz.draft_contribution(arrays(), **dict(given, measure=None))
    with pytest.raises(ValueError, match="does not match"):
        pz.draft_contribution(arrays(), **dict(given, recording=dict(recording, bytes=1)))
    with pytest.raises(ValueError, match="license"):
        pz.draft_contribution(arrays(), **dict(given, recording=dict(url="https://x", file="r.h5", bytes=1, sha256="0")))
    with pytest.raises(ValueError, match="https"):
        pz.draft_contribution(arrays(), **dict(given, recording=dict(recording, download="http://x/rec.h5")))
    with pytest.raises(ValueError, match="Unknown"):
        pz.draft_contribution(arrays(), **dict(given, recording=dict(recording, doi="x")))
    draft = pz.draft_contribution(arrays(), **dict(given, recording=dict(recording, authors=["A. Person"])))
    assert draft.info["external"]["authors"] == ["A. Person"]
    with pytest.raises(ValueError, match="external"):
        pz.draft_contribution(arrays(), window=(400, 480)).save(zoo, "B-012", recording="smith_01")
    with pytest.raises(ValueError, match="eyelink_02"):
        draft.save(zoo, "B-012", recording="contrib/rec")
