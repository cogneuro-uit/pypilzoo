"""Draft a specimen for the zoo, send it in as an issue or save it into a zoo checkout.

A draft is a :class:`Trace` whose ``info`` holds the specimen's front matter.
Its files follow the zoo's specimen folders: ``index.md`` (front matter and
note), ``samples.csv`` and, with markers, ``events.csv``.
"""
from datetime import datetime
import io
from pathlib import Path
import re
from urllib.parse import urlencode
import webbrowser
import zipfile

import numpy as np
import pandas as pd
import yaml

from . import __version__
from ._catalog import catalog
from ._files import file_entry
from ._time import ms
from ._trace import Trace, _samples
from ._zoo import _excerpt, _windows, read_zoo_hdf5

REPOSITORY = "https://github.com/cogneuro-uit/pupil-zoo"
FIELDS = ("eye", "contributor", "tracker", "measure", "sampling_rate")
SOURCES = ("recording", "external")  # a zoo recording (its ID) or one in another archive
EXTERNAL = ("url", "download", "file", "bytes", "sha256", "format", "license", "authors", "description")


def draft_contribution(data=None, *, time_ms=None, left=None, right=None, window=None, animal=None,
                       role=None, note=None, eye=None, tracker=None, measure=None,
                       sampling_rate=None, contributor=None, units=None, events=None, context=None,
                       recording=None):
    """A draft specimen for the zoo, to check with ``plot()`` and send in with ``report()``.

    Parameters
    ----------
    data : mapping, Trace or path, optional
        samples as columns, e.g. a dict of arrays or a DataFrame, with
        ``time_ms`` and ``pupil_left`` and/or ``pupil_right``; ``valid_<eye>``
        (1 = observed and unmasked) is optional, and other columns such as gaze
        are kept. A :class:`Trace` from the zoo, or a zip from ``report()`` or a
        specimen folder to read back. All samples given are kept.
    time_ms, left, right : array-like, optional
        the time in ms and the left and right pupil, instead of `data`
    window : tuple, optional
        start and end of the artifact, in ms or as strings such as ``"12.3 s"``
    animal : str, optional
        the artifact it shows, e.g. ``"blink"``; leave it out if unsure
    role : str, optional
        ``"example"`` (default with `animal`), ``"comparison"`` or
        ``"uncertain"``; without `animal`, the new role of the first label
    note : str, optional
        what you see, in your own words
    eye : str, optional
        the eye with the artifact: ``"left"``, ``"right"`` or ``"both"``
    tracker, measure, contributor : str, optional
        e.g. ``"Tobii Spectrum"``, ``"Pupil diameter (mm)"``, your name
    sampling_rate : float, optional
        in Hz; by default estimated from the times
    units : dict, optional
        units of the extra columns, e.g. ``{"gaze_x_right": "px"}``
    events : optional
        markers with ``time_ms`` and ``label``, e.g. a list of pairs
    context : float or str, optional
        for a whole zoo recording or with `recording`: the time kept before and
        after `window` (default 300 ms)
    recording : dict, optional
        the whole recording in an archive such as Figshare or Zenodo, on whose
        clock `data` and `window` are: ``url`` (its citable page), ``license``
        and ``file``, ``bytes`` and ``sha256``, or ``path`` to the local file
        to take these from and to check the samples against. Optionally
        ``download`` (direct URL of the file), ``format`` (default
        ``"zoo-hdf5"``, see :func:`pypilzoo.write_zoo_hdf5`), ``authors``
        and ``description``. Needs `measure`.

    Returns
    -------
    Trace
        the draft, with the window shaded in ``plot()``
    """
    if isinstance(data, Trace):
        samples, info = data.data.copy(), _from_trace(data)
    elif isinstance(data, (str, Path)):
        samples, info = _read(Path(data))
    else:
        samples, info = pd.DataFrame(dict(data or {})), {}
    for column, values in (("time_ms", time_ms), ("pupil_left", left), ("pupil_right", right)):
        if values is not None:
            samples[column] = np.asarray(values, float)
    samples = _samples(samples)

    if animal is not None:
        info["animals"] = [dict(id=animal, role=role or "example")] if animal else []
    info.setdefault("animals", [])
    if role is not None and animal is None and info["animals"]:
        info["animals"] = [dict(info["animals"][0], role=role)] + info["animals"][1:]
    given = dict(eye=eye, tracker=tracker, measure=measure, contributor=contributor, note=note,
                 sampling_rate=None if sampling_rate is None else float(sampling_rate))
    info.update({k: v for k, v in given.items() if v is not None})
    info.setdefault("sampling_rate", round(float(1000 / np.median(np.diff(samples.time_ms))), 3))
    if units:
        info["channels"] = dict(info.get("channels") or {}, **{c: dict(label=c, unit=u) for c, u in units.items()})
    if events is not None:
        info["events"] = pd.DataFrame(events, columns=["time_ms", "label"]).to_dict("records")
    if window is not None:
        info["window_ms"] = [ms(window[0]), ms(window[1])]
    path = None
    if recording is not None:
        info.pop("recording", None)
        info["external"], path = _external(recording)
    if info.get("external") and not info.get("measure"):
        raise ValueError("Give the measure of the pupil, e.g. measure='Pupil diameter (mm)'")

    if any(info.get(k) for k in SOURCES) and info.get("window_ms"):
        start, end = info["window_ms"]
        pad = info["context_ms"] = ms(context) if context is not None else info.get("context_ms", 300.0)
        samples = _excerpt(samples, start, end, pad)
        info["events"] = [e for e in info.get("events") or [] if start - pad <= e["time_ms"] < end + pad]
        if path is not None and info["external"]["format"] == "zoo-hdf5":
            _check_excerpt(samples, path, start, end, pad)
    elif info.get("external"):
        raise ValueError("Give the window of the artifact on the recording's clock")
    else:
        info.pop("recording", None)
        info.pop("context_ms", None)

    info["draft"] = True
    signature = info["animals"][0]["id"] if info["animals"] else None
    window = info.get("window_ms")
    windows = _windows([dict(id="draft", signature=signature, start=window[0], end=window[1])] if window else [])
    return Trace("draft", samples, info, windows)


def report(trace, folder=".", browser=True):
    """Write the draft as a zip and open a prefilled issue on the zoo to drop it into.

    Returns the path of the zip.
    """
    trace = _draft(trace)
    path = Path(folder) / f"contribution-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in _files(trace).items():
            archive.writestr(name, text)
    url = issue_url(trace, path.name)
    print(f"Wrote {path}. Drag it into the issue form at\n{url}")
    if browser:
        webbrowser.open(url)
    return path


def save(trace, zoo, sid, recording=None):
    """Write the draft as specimen `sid` into ``collection/specimens`` of a zoo checkout.

    With `recording` (an ID such as ``"eyelink_02"``), a draft's external
    recording is referred to as that zoo recording instead, which must be in
    the checkout with the same file. Returns the specimen folder.
    """
    if not re.fullmatch(r"[A-Z]+-[0-9]{3,}", sid):
        raise ValueError(f"Use an ID such as 'B-009', not {sid!r}")
    trace = _draft(trace)
    specimens = Path(zoo) / "collection" / "specimens"
    if not specimens.is_dir():
        raise FileNotFoundError(f"{specimens} does not exist. Is {zoo} a pupil-zoo checkout?")
    if recording is not None:
        trace = _registered(trace, Path(zoo) / "collection" / "recordings", recording)
    folder = specimens / sid
    folder.mkdir()
    for name, text in _files(trace, sid).items():
        (folder / name).write_text(text)
    return folder


def issue_url(trace, attachment):
    """The zoo's "Report a sighting" issue form, filled in from the draft."""
    animals = [a["id"] for a in trace.info["animals"]]
    tracker = ", ".join(filter(None, [trace.info.get("tracker"), f"{trace.info['sampling_rate']:g} Hz"]))
    figure = f"Samples: {attachment} (made with pypilzoo {__version__})\n"
    if external := trace.info.get("external"):
        figure += (f"Recording: {external['url']} ({external['file']}, {external['bytes'] / 1e6:.1f} MB, "
                   f"license {external['license']})\n")
    fields = dict(template="sighting.yml", title=f"Sighting: {', '.join(animals) or 'new specimen'}",
                  ref=", ".join(animals), tracker=tracker, observation=trace.info.get("note", ""),
                  figure=figure + "\n")
    return f"{catalog().get('repository', REPOSITORY)}/issues/new?{urlencode(fields)}"


def _external(recording):
    """The reference to a recording in another archive, and its local path if given."""
    given = dict(recording)
    path = given.pop("path", None)
    if unknown := sorted(set(given) - set(EXTERNAL)):
        raise ValueError(f"Unknown keys of the recording: {unknown}. Known: path, {', '.join(EXTERNAL)}")
    external = dict(format="zoo-hdf5")
    if path is not None:
        local = file_entry(path)
        if any(k in given and given[k] != local[k] for k in ("bytes", "sha256")):
            raise ValueError(f"{path} does not match the bytes and sha256 given")
        external.update(local)
    external.update(given)
    if missing := [k for k in ("url", "license", "file", "bytes", "sha256") if k not in external]:
        raise ValueError(f"Give the recording's {', '.join(missing)}, or its path")
    if not all(external[k].startswith("https://") for k in ("url", "download") if k in external):
        raise ValueError("The recording's url and download must start with https://")
    return {k: external[k] for k in EXTERNAL if k in external}, path


def _registered(trace, recordings, rid):
    """The draft referring to zoo recording `rid` instead of its external recording, which must be that file."""
    external = trace.info.get("external")
    if not external:
        raise ValueError("Only a draft with an external recording can be filed under a zoo recording")
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", rid):
        raise ValueError(f"Use a recording ID such as 'eyelink_02', not {rid!r}")
    path = recordings / f"{rid}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist. Register the recording first.")
    if (yaml.safe_load(path.read_text()) or {}).get("sha256") != external["sha256"]:
        raise ValueError(f"{rid} is not the draft's recording {external['file']}: their sha256 differ")
    info = {k: v for k, v in trace.info.items() if k != "external"}
    return Trace(trace.id, trace.data, dict(info, recording=rid), trace.windows)


def _check_excerpt(samples, path, start, end, pad):
    """Fail unless `samples` are the samples of the zoo HDF5 file `path` in the window."""
    whole = _excerpt(read_zoo_hdf5(path).data, start, end, pad)
    shared = [c for c in samples if c in whole]
    if len(whole) != len(samples) or not all(
            np.array_equal(whole[c].to_numpy(float), samples[c].to_numpy(float), equal_nan=True) for c in shared):
        raise ValueError(f"The samples are not those of {path} in [{start - pad}, {end + pad}) ms")


def _draft(trace):
    return trace if trace.info.get("draft") else draft_contribution(trace)


def _from_trace(trace):
    """Front matter of a zoo recording or specimen, to draft a new specimen from it."""
    i = trace.info
    if i.get("draft"):
        return {k: v for k, v in i.items() if k != "draft"}
    info = {k: i[k] for k in FIELDS if i.get(k) is not None}
    info["animals"] = list(i.get("animals") or [])
    info["channels"] = i.get("channels") or {c: dict(label=c, unit=u) for c, u in trace.units.items()}
    info["events"] = trace.events.to_dict("records")
    if "format" in i:  # a zoo recording
        info["recording"] = i["id"]
    else:
        if i.get("description"):
            info["note"] = i["description"]
        source = i.get("source") or {}
        if any(source.get(k) for k in SOURCES):
            info.update({k: source[k] for k in SOURCES if source.get(k)}, context_ms=source.get("context_ms", 300.0))
    if len(trace.windows) == 1:
        info["window_ms"] = [float(trace.windows.start[0]), float(trace.windows.end[0])]
    return info


def _files(trace, sid=None):
    """The specimen's files, name -> text."""
    info = trace.info
    front = dict(id=sid) if sid else {}
    front["animals"] = info["animals"]
    own = ("eye", "contributor") if info.get("recording") else FIELDS  # the recording has the rest
    front.update({k: info[k] for k in own if info.get(k) is not None})
    if source := {k: info[k] for k in SOURCES if info.get(k)}:
        front["source"] = dict(source, window_ms=info["window_ms"], context_ms=info["context_ms"])
    elif info.get("window_ms"):
        front["window_ms"] = info["window_ms"]
    channels = {c: ch for c, ch in (info.get("channels") or {}).items() if c in trace.data}
    if channels:
        front["channels"] = channels
    note = f"\n{info['note']}\n" if info.get("note") else ""
    files = {"index.md": f"---\n{yaml.safe_dump(front, sort_keys=False, allow_unicode=True)}---\n{note}",
             "samples.csv": trace.data.to_csv(index=False, lineterminator="\n")}
    if info.get("events"):
        files["events.csv"] = trace.events.to_csv(index=False, lineterminator="\n")
    return files


def _read(path):
    """Samples and front matter of a zip from ``report()`` or a specimen folder."""
    if path.is_dir():
        texts = {p.name: p.read_text() for p in path.iterdir() if p.is_file()}
    else:
        with zipfile.ZipFile(path) as archive:
            texts = {Path(n).name: archive.read(n).decode() for n in archive.namelist() if not n.endswith("/")}
    _, front, note = texts["index.md"].split("---\n", 2)
    front = yaml.safe_load(front) or {}
    info = {k: front[k] for k in ("animals", "channels", "window_ms") + FIELDS if k in front}
    if "source" in front:
        source = front["source"]
        info.update({k: source[k] for k in SOURCES if k in source}, window_ms=source.get("window_ms"),
                    context_ms=source.get("context_ms", 300.0))
    if note.strip():
        info["note"] = note.strip()
    if "events.csv" in texts:
        info["events"] = pd.read_csv(io.StringIO(texts["events.csv"])).to_dict("records")
    return pd.read_csv(io.StringIO(texts["samples.csv"]), float_precision="round_trip"), info
