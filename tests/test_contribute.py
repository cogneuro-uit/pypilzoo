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
    assert front(folder)["source"] == dict(recording="test/rec_01", window_ms=[4000.0, 4500.0], context_ms=1000.0)
    assert front(folder)["channels"] == dict(luminance=dict(label="luminance", unit="cd/m2"))
    assert pz.draft_contribution(folder).data.equals(draft.data)


def test_draft_from_a_specimen(site):
    draft = pz.draft_contribution(pz.specimen("B-001"))
    assert draft.info["note"] == "A clean gap" and draft.info["window_ms"] == [2000.0, 2300.0]


def test_needs_time_and_pupil():
    with pytest.raises(ValueError, match="time_ms"):
        pz.draft_contribution(dict(time_ms=[0, 1]))
