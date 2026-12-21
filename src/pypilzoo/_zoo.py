"""Find and load the zoo's artifacts, specimens and recordings."""
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

from ._catalog import catalog, site_url
from ._files import fetch, file_entry, local_copy
from ._time import ms
from ._trace import Trace, _ordered, _samples

_recordings = {}
GZIP = dict(compression="gzip", compression_opts=4)
VALIDITY = "1 = observed and unmasked"
ATTRS = dict(tracker="tracker", sampling_rate="sampling_rate", pupil_measure="measure", description="description")


def animals():
    """The artifacts of the zoo, one row each."""
    rows = [dict(id=key, title=a["title"], subtitle=a["subtitle"], eye=a.get("eye"),
                 specimens=sum(s["signature"] == key for s in catalog()["specimens"]))
            for key, a in catalog()["animals"].items()]
    return pd.DataFrame(rows).set_index("id")


def specimens(animal=None):
    """The specimens of the zoo, or of one artifact (its examples), one row each."""
    rows = [dict(id=s["id"], animal=s["signature"], kind=s["kind"], recording=s["recording"],
                 start=s.get("start"), end=s.get("end"), eyes=s.get("eyes"),
                 tracker=_tracker(s), featured=s.get("featured", False))
            for s in catalog()["specimens"]
            if animal is None or any(a["id"] == animal and a["role"] == "example" for a in s["animals"])]
    if animal is not None and animal not in catalog()["animals"]:
        raise KeyError(f"No artifact {animal!r}. Known: {sorted(catalog()['animals'])}")
    return pd.DataFrame(rows).set_index("id")


def recordings():
    """The recordings, one row each, with the archive they are in: ``url`` (to cite), ``license`` and ``authors``."""
    rows = [{k: r.get(k) for k in ("id", "tracker", "sampling_rate", "measure", "scope", "start", "end",
                                   "description", "url", "license", "authors", "download", "bytes")}
            for r in catalog()["recordings"].values()]
    return pd.DataFrame(rows).set_index("id")


def recording(rid):
    """A whole recording, with the windows of all its specimens.

    The file is downloaded once, checked against the catalog and kept in the
    data folder (see :func:`pypilzoo.set_data_dir`).
    """
    entry = _recording(rid)
    if rid not in _recordings:
        if entry["format"] != "zoo-hdf5":
            raise NotImplementedError(f"pypilzoo cannot read {entry['format']} yet")
        _recordings[rid] = _read_hdf5(recording_file(rid))
    data, attrs, extra = _recordings[rid]
    inside = [s for s in catalog()["specimens"] if s["recording"] == rid]
    return Trace(rid, data.copy(), dict(attrs, **entry, **extra), _windows(inside))


def recording_file(rid, download=True):
    """The local file of a recording, in any format.

    With `download`, the file is downloaded once and checked against the
    catalog, as in :func:`recording`. Without it, the file if it is already
    here and checked, otherwise None.
    """
    return _archive_file(_recording(rid), f"recordings/{rid}", download)


def read_zoo_hdf5(path):
    """A zoo HDF5 file as a :class:`Trace`.

    Its ``info`` holds the events, setup values, column units and labels, the
    file's attributes as they are (``attrs``) and from these ``tracker``,
    ``sampling_rate``, ``measure`` and ``description``.
    """
    data, attrs, extra = _read_hdf5(path)
    return Trace(Path(path).stem, data, dict(attrs, **extra))


def write_zoo_hdf5(path, data, *, units=None, labels=None, events=None, setup=None, tracker=None,
                   sampling_rate=None, measure=None, description=None, **attrs):
    """Write samples as a zoo HDF5 file, to read with :func:`read_zoo_hdf5`.

    Parameters
    ----------
    path : str or Path
        the file to write
    data : mapping or Trace
        samples as columns, as for :func:`pypilzoo.draft_contribution`:
        ``time_ms``, ``pupil_<eye>``, optionally ``valid_<eye>`` and other
        columns. A :class:`Trace` gives the defaults of all other arguments.
    units, labels : dict, optional
        unit and label per column, e.g. ``{"gaze_x_left": "px"}``
    events : optional
        markers with ``time_ms`` and ``label``, e.g. a list of pairs
    setup : dict, optional
        setup values, name -> dict with ``value`` and optionally ``unit`` and
        ``description``, or the value alone
    tracker, measure, description : str, optional
        e.g. ``"Tobii Spectrum"``, ``"Pupil diameter (mm)"``
    sampling_rate : float, optional
        in Hz
    **attrs
        further attributes of the file, e.g. ``time_origin``

    Returns
    -------
    dict
        ``file``, ``bytes`` and ``sha256``, as in the catalog
    """
    if isinstance(data, Trace):
        info = data.info
        units = data.units if units is None else units
        labels = info.get("labels") if labels is None else labels
        events = data.events if events is None else events
        setup = data.setup if setup is None else setup
        given = dict(tracker=tracker, sampling_rate=sampling_rate, measure=measure, description=description)
        tracker, sampling_rate, measure, description = (info.get(k) if v is None else v for k, v in given.items())
        attrs = dict(info.get("attrs") or {}, **attrs)
        data = data.data
    samples = _samples(pd.DataFrame(data).copy())
    named = dict(tracker=tracker, pupil_measure=measure, description=description,
                 sampling_rate=None if sampling_rate is None else float(sampling_rate))
    attrs.update({k: v for k, v in named.items() if v is not None})
    attrs.setdefault("validity", VALIDITY)
    events = pd.DataFrame(events if events is not None else [], columns=["time_ms", "label"])
    with h5py.File(path, "w") as h5:
        h5.attrs.update(attrs)
        group = h5.create_group("samples")
        for column, values in samples.items():
            values = values.to_numpy(np.uint8 if column.startswith("valid_") else None)
            dataset = group.create_dataset(column, data=values, **GZIP)
            for key, meta in (("unit", units), ("label", labels)):
                if (meta or {}).get(column) is not None:
                    dataset.attrs[key] = meta[column]
        if len(events):
            h5.create_dataset("events/time_ms", data=events.time_ms.to_numpy(float))
            h5.create_dataset("events/label", data=events.label.astype(str).tolist(), dtype=h5py.string_dtype())
        for key, item in (setup or {}).items():
            item = item if isinstance(item, dict) else dict(value=item)
            dataset = h5.create_dataset(f"setup/{key}", data=item["value"])
            dataset.attrs.update({k: item[k] for k in ("unit", "description") if item.get(k) is not None})
    return file_entry(path)


def specimen(sid, context=None):
    """The samples of a specimen.

    Parameters
    ----------
    sid : str
        specimen ID (or an alias)
    context : float or str, optional
        time before and after the window, e.g. ``"2 s"`` (numbers in ms).
        By default the specimen's own excerpt with its extra columns. With
        `context`, cut from the whole recording, also from one outside the
        zoo's recordings if it is a zoo HDF5 file with a direct download.
    """
    s = _specimen(sid)
    if s["kind"] != "trace":
        raise ValueError(f"{s['id']} is a figure only. See {site_url('#specimen/' + s['id'])}")
    info = dict(s, sampling_rate=_rate(s), tracker=_tracker(s))
    if context is None:
        data = pd.read_csv(fetch(site_url("data/" + s["file"]), s, "specimens"))
        return Trace(s["id"], data, info, _windows([s]))
    external = (s.get("source") or {}).get("external")
    if s["recording"]:
        whole = recording(s["recording"]).data
    elif external:
        if external["format"] != "zoo-hdf5":
            raise NotImplementedError(f"pypilzoo cannot read {external['format']} yet")
        whole = read_zoo_hdf5(_archive_file(external, f"recordings/{s['id']}")).data
    else:
        raise ValueError(f"{s['id']} has no recording to take context from")
    return Trace(s["id"], _excerpt(whole, s["start"], s["end"], ms(context)), info, _windows([s]))


def example(animal):
    """The recording with the artifact's featured specimen, and the artifact's windows in it."""
    rows = specimens(animal)
    rows = rows[rows.kind == "trace"]
    if rows.empty:
        raise ValueError(f"{animal} has no trace specimens")
    rid = rows.recording[rows.featured].iloc[0] if rows.featured.any() else rows.recording.iloc[0]
    trace = recording(rid)
    trace.windows = trace.windows[trace.windows.animal == animal].reset_index(drop=True)
    return trace


def plot(animal, context=None, ncols=3, panel_size=(4, 2.5)):
    """One panel per specimen of an artifact, the window shaded."""
    import matplotlib.pyplot as plt
    ids = specimens(animal).query("kind == 'trace'").index
    entry = catalog()["animals"][animal]
    eye = entry.get("eye")
    ncols = max(1, min(ncols, len(ids)))
    nrows = int(np.ceil(len(ids) / ncols))
    fig, axs = plt.subplots(nrows, ncols, squeeze=False, layout="constrained",
                            figsize=(panel_size[0] * ncols, panel_size[1] * nrows))
    for ax, sid in zip(axs.flat, ids):
        trace = specimen(sid, context)
        both = eye in (None, "both") or eye not in trace.eyes
        trace.plot(ax=ax, ratio=eye == "ratio", eyes=None if both or eye == "ratio" else [eye])
    for ax in axs.flat[len(ids):]:
        ax.set_visible(False)
    fig.suptitle(entry["title"])
    return fig


def _recording(rid):
    entry = catalog()["recordings"].get(rid)
    if entry is None:
        raise KeyError(f"No recording {rid!r}. Known: {sorted(catalog()['recordings'])}")
    return entry


def _specimen(sid):
    for s in catalog()["specimens"]:
        if sid == s["id"] or sid in s.get("aliases", []):
            return s
    raise KeyError(f"No specimen {sid!r}")


def _read_hdf5(path):
    """Samples, the attributes (raw and named) and the events, setup, units and labels of a zoo HDF5 file."""
    def text(value):
        return value.decode() if isinstance(value, bytes) else str(value)

    def plain(value):
        return value.tolist() if hasattr(value, "tolist") else value

    with h5py.File(path) as h5:
        samples = h5["samples"]
        data = _ordered(pd.DataFrame({k: v[:] for k, v in samples.items()}))
        raw = {k: plain(v) for k, v in h5.attrs.items()}
        attrs = dict({ATTRS[k]: v for k, v in raw.items() if k in ATTRS}, attrs=raw)
        extra = dict(units={k: text(v.attrs["unit"]) for k, v in samples.items() if "unit" in v.attrs})
        labels = {k: text(v.attrs["label"]) for k, v in samples.items() if "label" in v.attrs}
        if labels:
            extra["labels"] = labels
        if "events" in h5:
            extra["events"] = [dict(time_ms=float(t), label=text(label))
                               for t, label in zip(h5["events/time_ms"][:], h5["events/label"][:])]
        if "setup" in h5:
            extra["setup"] = {k: dict(value=plain(v[()]), unit=plain(v.attrs.get("unit")),
                                      **({"description": text(v.attrs["description"])}
                                         if "description" in v.attrs else {}))
                              for k, v in h5["setup"].items()}
    return data, attrs, extra


def _archive_file(entry, folder, download=True):
    """The local copy of a file in a public archive, downloaded from ``download`` and checked."""
    if not download:
        return local_copy(entry, folder)
    if not entry.get("download"):
        raise OSError(f"{entry['file']} cannot be downloaded directly. See {entry['url']}")
    return fetch(entry["download"], entry, folder)


def _excerpt(samples, start, end, pad):
    """The samples in ``[start - pad, end + pad)``, as the zoo cuts specimens from recordings."""
    return samples[samples.time_ms.ge(start - pad) & samples.time_ms.lt(end + pad)].reset_index(drop=True)


def _windows(items):
    rows = [dict(id=s["id"], animal=s["signature"], start=s["start"], end=s["end"])
            for s in items if s.get("start") is not None]
    return pd.DataFrame(rows, columns=["id", "animal", "start", "end"]).sort_values("start", ignore_index=True)


def _tracker(s):
    r = catalog()["recordings"].get(s["recording"] or "")
    return r["tracker"] if r else s.get("tracker")


def _rate(s):
    r = catalog()["recordings"].get(s["recording"] or "")
    return r["sampling_rate"] if r else s.get("sampling_rate")
