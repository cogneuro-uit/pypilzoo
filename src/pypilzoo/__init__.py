"""Load the specimens and recordings of the Pupil Zoo.

The Pupil Zoo (https://cogneuro-uit.github.io/pupil-zoo/) is a visual field
guide to artifacts in pupillometry data. This package reads its catalog,
downloads and checks its files, and returns them as pandas tables.

>>> import pypilzoo as pz
>>> pz.animals()                           # doctest: +SKIP
>>> pz.specimen("C-002").data                # doctest: +SKIP
"""
__version__ = "0.1.2"

from ._catalog import SITE, catalog, set_site, site_url
from ._contribute import draft_contribution
from ._files import data_dir, set_data_dir
from ._trace import Trace
from ._zoo import (animals, datasets, example, plot, read_zoo_hdf5, recording, recording_file, recordings, specimen,
                   specimens, write_zoo_hdf5)

__all__ = ["SITE", "Trace", "animals", "catalog", "data_dir", "datasets", "draft_contribution", "example",
           "plot", "read_zoo_hdf5", "recording", "recording_file", "recordings", "set_data_dir", "set_site",
           "site_url", "specimen", "specimens", "write_zoo_hdf5"]
