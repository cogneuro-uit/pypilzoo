"""The zoo's catalog: its artifacts, specimens, recordings and datasets."""
import json
import os
from pathlib import Path
from urllib.parse import urljoin
import warnings

from ._files import cache_dir, open_url

SITE = "https://cogneuro-uit.github.io/pupil-zoo/"
SCHEMA_VERSION = 3
_state = {"site": os.environ.get("PYPILZOO_SITE", SITE), "catalog": None}


def set_site(location=SITE):
    """Read the zoo from another copy, e.g. a local build in ``_site/``.

    Parameters
    ----------
    location : str or Path
        URL of the website or path of its folder; by default the public zoo
    """
    location = str(location)
    if "://" not in location:
        location = Path(location).resolve().as_uri()
    _state.update(site=location.rstrip("/") + "/", catalog=None)


def site_url(path=""):
    """The URL of `path` on the zoo website."""
    return urljoin(_state["site"], path)


def catalog():
    """The catalog of the zoo (see the zoo's ``schemas/catalog.md``).

    Read from the website once per session. Offline, the last copy read from
    the public zoo is used. Without one, an OSError is raised.
    """
    if _state["catalog"] is None:
        cached = cache_dir() / "catalog.json"
        try:
            with open_url(site_url("data/catalog.json")) as response:
                data = json.load(response)
            if _state["site"] == SITE:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(json.dumps(data))
        except OSError as error:
            if not cached.exists():
                raise OSError(f"Could not read the zoo catalog at {site_url('data/catalog.json')} ({error}). "
                              "pypilzoo needs to be online once to download it.") from error
            warnings.warn(f"Could not read the zoo website ({error}). Using {cached}.", stacklevel=2)
            data = json.loads(cached.read_text())
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"Catalog version {data.get('schema_version')} is not supported. "
                             "Update pypilzoo.")
        _state["catalog"] = data
    return _state["catalog"]
