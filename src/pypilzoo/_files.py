"""Downloads, verified against the catalog's checksums and kept in the data folder."""
import hashlib
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from . import __version__

_state = {"data_dir": None}


def data_dir():
    """Where downloads are kept: ``~/.local/share/pypilzoo``, or as set with :func:`set_data_dir`."""
    if _state["data_dir"] is not None:
        return _state["data_dir"]
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "pypilzoo"


def set_data_dir(path=None):
    """Keep downloads in `path`, e.g. ``"."`` for the current folder; by default :func:`data_dir`."""
    _state["data_dir"] = None if path is None else Path(path).resolve()


def open_url(url, timeout=30):
    return urlopen(Request(url, headers={"User-Agent": f"pypilzoo/{__version__}"}), timeout=timeout)


def file_entry(path):
    """``file``, ``bytes`` and ``sha256`` of `path`, as in the catalog and the dataset manifests."""
    path = Path(path)
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while chunk := source.read(1 << 20):
            digest.update(chunk)
    return dict(file=path.name, bytes=path.stat().st_size, sha256=digest.hexdigest())


def local_path(entry, folder):
    """Where the local copy of a catalog `entry` is kept, whether it exists or not."""
    return data_dir() / folder / entry["file"]


def _marker(path):
    """The file that records the checksum `path` was checked against."""
    return path.with_name(path.name + ".sha256")


def local_copy(entry, folder):
    """The checked local copy of a catalog `entry`, or None if there is none."""
    path = local_path(entry, folder)
    checked = _marker(path)
    if (path.exists() and path.stat().st_size == entry["bytes"]
            and checked.exists() and checked.read_text() == entry["sha256"]):
        return path
    return None


def fetch(url, entry, folder):
    """The local copy of a catalog `entry` (with ``file``, ``bytes``, ``sha256``)."""
    if (path := local_copy(entry, folder)) is not None:
        return path
    path = local_path(entry, folder)
    print(f"Downloading {entry['file']} ({entry['bytes'] / 1e6:.1f} MB) to {path.parent}", file=sys.stderr)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    digest = hashlib.sha256()
    with open_url(url, timeout=120) as response, open(partial, "wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if partial.stat().st_size != entry["bytes"] or digest.hexdigest() != entry["sha256"]:
        partial.unlink()
        raise OSError(f"{url} does not match the catalog's size and checksum")
    partial.replace(path)
    _marker(path).write_text(entry["sha256"])
    return path
