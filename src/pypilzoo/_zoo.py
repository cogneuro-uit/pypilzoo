"""Find and load the zoo's artifacts, specimens and recordings."""
import h5py
import numpy as np
import pandas as pd

from ._catalog import catalog, site_url
from ._files import fetch, local_copy
from ._time import ms
from ._trace import Trace

_recordings = {}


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
    """The recordings, one row each."""
    rows = [{k: r.get(k) for k in ("id", "dataset", "tracker", "sampling_rate", "measure", "scope", "start", "end",
                                   "description", "bytes")}
            for r in catalog()["recordings"].values()]
    return pd.DataFrame(rows).set_index("id")


def datasets():
    """The datasets the recordings come from, one row each, for their license and citation."""
    rows = [dict(id=key, title=d.get("title", ""), authors=d.get("authors", []), doi=d.get("doi", ""),
                 license=d.get("license", ""), url=d.get("url", ""), description=d.get("description", ""))
            for key, d in catalog()["datasets"].items()]
    columns = ["id", "title", "authors", "doi", "license", "url", "description"]
    return pd.DataFrame(rows, columns=columns).set_index("id")


def recording(rid):
    """A whole recording, with the windows of all its specimens.

    The file is downloaded once, checked against the catalog and kept in the
    data folder (see :func:`pypilzoo.set_data_dir`).
    """
    entry = _recording(rid)
    if rid not in _recordings:
        if entry["format"] != "zoo-hdf5":
            raise NotImplementedError(f"pypilzoo cannot read {entry['format']} yet")
        _recordings[rid] = read_zoo_hdf5(recording_file(rid))
    data, extra = _recordings[rid]
    inside = [s for s in catalog()["specimens"] if s["recording"] == rid]
    return Trace(rid, data.copy(), dict(entry, **extra), _windows(inside))


def recording_file(rid, download=True):
    """The local file of a recording, in any format.

    With `download`, the file is downloaded once and checked against the
    catalog, as in :func:`recording`. Without it, the file if it is already
    here and checked, otherwise None.
    """
    entry = _recording(rid)
    folder = f"recordings/{entry['dataset']}"
    return fetch(entry["url"], entry, folder) if download else local_copy(entry, folder)


def read_zoo_hdf5(path):
    """Samples, and the events, setup and column units of a zoo HDF5 file."""
    def text(value):
        return value.decode() if isinstance(value, bytes) else str(value)

    def plain(value):
        return value.tolist() if hasattr(value, "tolist") else value

    with h5py.File(path) as h5:
        samples = h5["samples"]
        data = pd.DataFrame({k: v[:] for k, v in samples.items()})
        extra = dict(units={k: text(v.attrs["unit"]) for k, v in samples.items() if "unit" in v.attrs})
        if "events" in h5:
            extra["events"] = [dict(time_ms=float(t), label=text(label))
                               for t, label in zip(h5["events/time_ms"][:], h5["events/label"][:])]
        if "setup" in h5:
            extra["setup"] = {k: dict(value=plain(v[()]), unit=plain(v.attrs.get("unit")))
                              for k, v in h5["setup"].items()}
    return data, extra


def specimen(sid, context=None):
    """The samples of a specimen.

    Parameters
    ----------
    sid : str
        specimen ID (or an alias)
    context : float or str, optional
        time before and after the window, e.g. ``"2 s"`` (numbers in ms).
        By default the specimen's own excerpt with its extra columns. With
        `context`, cut from the whole recording.
    """
    s = _specimen(sid)
    if s["kind"] != "trace":
        raise ValueError(f"{s['id']} is a figure only. See {site_url('#specimen/' + s['id'])}")
    info = dict(s, sampling_rate=_rate(s), tracker=_tracker(s))
    if context is None:
        data = pd.read_csv(fetch(site_url("data/" + s["file"]), s, "specimens"))
        return Trace(s["id"], data, info, _windows([s]))
    if not s["recording"]:
        raise ValueError(f"{s['id']} has no recording to take context from")
    whole = recording(s["recording"]).data
    pad = ms(context)
    inside = whole.time_ms.ge(s["start"] - pad) & whole.time_ms.lt(s["end"] + pad)
    return Trace(s["id"], whole[inside].reset_index(drop=True), info, _windows([s]))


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
