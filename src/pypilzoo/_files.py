"""Downloads, verified against the catalog's checksums and kept in a cache."""
import hashlib
import os
from pathlib import Path
from urllib.request import Request, urlopen

from . import __version__


def cache_dir():
    """Where downloads are kept: ``$PYPILZOO_CACHE``, or ``pypilzoo`` in the user cache."""
    if os.environ.get("PYPILZOO_CACHE"):
        return Path(os.environ["PYPILZOO_CACHE"])
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "pypilzoo"


def open_url(url, timeout=30):
    return urlopen(Request(url, headers={"User-Agent": f"pypilzoo/{__version__}"}), timeout=timeout)


def fetch(url, entry, folder):
    """The local copy of a catalog `entry` (with ``file``, ``bytes``, ``sha256``)."""
    path = cache_dir() / folder / entry["file"]
    checked = path.with_name(path.name + ".sha256")
    if (path.exists() and path.stat().st_size == entry["bytes"]
            and checked.exists() and checked.read_text() == entry["sha256"]):
        return path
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
