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
from ._time import ms
from ._trace import EYES, Trace
from ._zoo import _windows

REPOSITORY = "https://github.com/cogneuro-uit/pupil-zoo"
FIELDS = ("eye", "contributor", "tracker", "measure", "sampling_rate")


def draft_contribution(data=None, *, time_ms=None, left=None, right=None, window=None, animal=None,
                       role=None, note=None, eye=None, tracker=None, measure=None,
                       sampling_rate=None, contributor=None, units=None, events=None, context=None):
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
        for a whole zoo recording: the time kept before and after `window`
        (default 300 ms)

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

    if info.get("recording") and info.get("window_ms"):
        start, end = info["window_ms"]
        pad = info["context_ms"] = ms(context) if context is not None else info.get("context_ms", 300.0)
        samples = samples[samples.time_ms.ge(start - pad) & samples.time_ms.lt(end + pad)].reset_index(drop=True)
        info["events"] = [e for e in info.get("events") or [] if start - pad <= e["time_ms"] < end + pad]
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


def save(trace, zoo, sid):
    """Write the draft as specimen `sid` into ``collection/specimens`` of a zoo checkout.

    Returns the specimen folder.
    """
    if not re.fullmatch(r"[A-Z]+-[0-9]{3,}", sid):
        raise ValueError(f"Use an ID such as 'B-009', not {sid!r}")
    specimens = Path(zoo) / "collection" / "specimens"
    if not specimens.is_dir():
        raise FileNotFoundError(f"{specimens} does not exist. Is {zoo} a pupil-zoo checkout?")
    folder = specimens / sid
    folder.mkdir()
    for name, text in _files(_draft(trace), sid).items():
        (folder / name).write_text(text)
    return folder


def issue_url(trace, attachment):
    """The zoo's "Report a sighting" issue form, filled in from the draft."""
    animals = [a["id"] for a in trace.info["animals"]]
    tracker = ", ".join(filter(None, [trace.info.get("tracker"), f"{trace.info['sampling_rate']:g} Hz"]))
    fields = dict(template="sighting.yml", title=f"Sighting: {', '.join(animals) or 'new specimen'}",
                  ref=", ".join(animals), tracker=tracker, observation=trace.info.get("note", ""),
                  figure=f"Samples: {attachment} (made with pypilzoo {__version__})\n\n")
    return f"{catalog().get('repository', REPOSITORY)}/issues/new?{urlencode(fields)}"


def _draft(trace):
    return trace if trace.info.get("draft") else draft_contribution(trace)


def _samples(samples):
    """Zoo columns: time, pupil and validity per eye, then the rest; sorted by time."""
    eyes = [eye for eye in EYES if f"pupil_{eye}" in samples]
    if "time_ms" not in samples or not eyes:
        raise ValueError("Give time_ms and pupil_left and/or pupil_right")
    for eye in eyes:
        valid = samples[f"pupil_{eye}"].notna()
        if f"valid_{eye}" in samples:
            valid &= samples[f"valid_{eye}"].eq(1)
        samples[f"valid_{eye}"] = valid.astype(int)
    first = ["time_ms"] + [f"{kind}_{eye}" for eye in eyes for kind in ("pupil", "valid")]
    samples = samples[first + [c for c in samples if c not in first]]
    return samples.sort_values("time_ms", ignore_index=True)


def _from_trace(trace):
    """Front matter of a zoo recording or specimen, to draft a new specimen from it."""
    i = trace.info
    if i.get("draft"):
        return {k: v for k, v in i.items() if k != "draft"}
    info = {k: i[k] for k in FIELDS if i.get(k) is not None}
    info["animals"] = list(i.get("animals") or [])
    info["channels"] = i.get("channels") or {c: dict(label=c, unit=u) for c, u in trace.units.items()}
    info["events"] = trace.events.to_dict("records")
    if "dataset" in i and "format" in i:
        info["recording"] = f"{i['dataset']}/{i['id']}"
    else:
        if i.get("description"):
            info["note"] = i["description"]
        if (i.get("source") or {}).get("recording"):
            info.update(recording=i["source"]["recording"], context_ms=i["source"].get("context_ms", 300.0))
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
    if info.get("recording"):
        front["source"] = dict(recording=info["recording"], window_ms=info["window_ms"],
                               context_ms=info["context_ms"])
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
        info.update(recording=source["recording"], window_ms=source.get("window_ms"),
                    context_ms=source.get("context_ms", 300.0))
    if note.strip():
        info["note"] = note.strip()
    if "events.csv" in texts:
        info["events"] = pd.read_csv(io.StringIO(texts["events.csv"])).to_dict("records")
    return pd.read_csv(io.StringIO(texts["samples.csv"]), float_precision="round_trip"), info
