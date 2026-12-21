"""Downloads, verified against the catalog's checksums and kept in the data folder."""
import hashlib
import logging
import os
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from . import __version__

log = logging.getLogger(__package__)
_state = {"data_dir": None, "announced": False}


def data_dir():
    """Where downloads are kept: ``pypilzoo`` in the user cache, or as set with :func:`set_data_dir`."""
    if _state["data_dir"] is not None:
        return _state["data_dir"]
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "pypilzoo"


def set_data_dir(path=None):
    """Keep downloads in `path`, e.g. ``"."`` for the current folder; by default the user cache."""
    _state["data_dir"] = None if path is None else Path(path).resolve()


def open_url(url, timeout=30):
    return urlopen(Request(url, headers={"User-Agent": f"pypilzoo/{__version__}"}), timeout=timeout)


def fetch(url, entry, folder):
    """The local copy of a catalog `entry` (with ``file``, ``bytes``, ``sha256``)."""
    path = data_dir() / folder / entry["file"]
    checked = path.with_name(path.name + ".sha256")
    if (path.exists() and path.stat().st_size == entry["bytes"]
            and checked.exists() and checked.read_text() == entry["sha256"]):
        return path
    message = f"Downloading {entry['file']} ({entry['bytes'] / 1e6:.1f} MB) to {path.parent}"
    if _state["announced"]:
        log.info(message)
    else:
        print(f"{message}. Change the folder with pypilzoo.set_data_dir().", file=sys.stderr)
        _state["announced"] = True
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
    checked.write_text(entry["sha256"])
    return path
