"""Samples of a recording or specimen, with the windows the zoo shows."""
from dataclasses import dataclass, field
import re

import numpy as np
import pandas as pd

EYES = ("left", "right")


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
    return _ordered(samples).sort_values("time_ms", ignore_index=True)


def _ordered(samples):
    """The columns in zoo order: time, pupil and validity per eye, then the rest."""
    first = ["time_ms"] + [f"{kind}_{eye}" for eye in EYES for kind in ("pupil", "valid")]
    first = [c for c in first if c in samples]
    return samples[first + [c for c in samples if c not in first]]


@dataclass
class Trace:
    """Samples of a zoo recording or specimen.

    Attributes
    ----------
    id : str
        the recording or specimen ID
    data : pandas.DataFrame
        ``time_ms``, ``pupil_<eye>`` and ``valid_<eye>`` per eye, and extra
        columns such as ``gaze_x_right``; only samples with ``valid_<eye> == 1``
        are observed and unmasked
    info : dict
        the catalog entry; the zoo's raw data, which changes with its catalog
        format. The properties below are the stable interface.
    windows : pandas.DataFrame
        the specimen windows in this trace: ``id``, ``animal``, ``start`` and
        ``end`` in ms
    """
    id: str
    data: pd.DataFrame
    info: dict
    windows: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["id", "animal", "start", "end"]))

    def __repr__(self):
        span = (self.data.time_ms.iloc[-1] - self.data.time_ms.iloc[0]) / 1000
        return (f"Trace({self.id!r}, eyes={self.eyes}, {len(self.data)} samples, {span:.1f} s, "
                f"{len(self.windows)} windows)")

    @property
    def eyes(self):
        return [eye for eye in EYES if f"pupil_{eye}" in self.data]

    @property
    def channels(self):
        """Columns besides time, pupil and validity, e.g. gaze."""
        return [c for c in self.data if not re.fullmatch(r"time_ms|(pupil|valid)_(left|right)", c)]

    @property
    def sampling_rate(self):
        rate = self.info.get("sampling_rate")
        return float(rate) if rate else float(1000 / np.median(np.diff(self.data.time_ms)))

    def pupil(self, eye):
        """Pupil size of `eye`, NaN where the sample is not valid."""
        return self.data[f"pupil_{eye}"].where(self.data[f"valid_{eye}"] == 1)

    @property
    def events(self):
        """Markers such as stimulus onsets: ``time_ms`` and ``label``."""
        return pd.DataFrame(self.info.get("events") or [], columns=["time_ms", "label"])

    @property
    def setup(self):
        """Values describing the recording setup, e.g. the screen size: name -> value and unit."""
        return self.info.get("setup") or {}

    @property
    def units(self):
        """Units of the extra columns, e.g. ``{"gaze_x_right": "px"}``."""
        return self.info.get("units") or {c: ch["unit"] for c, ch in (self.info.get("channels") or {}).items()}

    def plot(self, eyes=None, ratio=False, ax=None):
        """Pupil size over time in seconds, with the windows shaded."""
        import matplotlib.pyplot as plt
        ax = ax or plt.subplots(figsize=(10, 3), layout="constrained")[1]
        t = self.data.time_ms / 1000
        if ratio:
            ax.plot(t, self.pupil("left") / self.pupil("right"), color="#105545", lw=.8, label="left / right")
            ax.axhline(1, color="0.5", ls=":", lw=.8)
        for eye in ([] if ratio else eyes or self.eyes):
            ax.plot(t, self.pupil(eye), lw=.8, label=eye,
                    color={"left": "#105545", "right": "#a14727"}[eye])
        for start, end in zip(self.windows.start, self.windows.end):
            ax.axvspan(start / 1000, end / 1000, color="#f5a623", alpha=.18, lw=0)
        ax.set_xlabel("time (s)")
        ax.set_ylabel("ratio" if ratio else self.info.get("measure", "pupil"))
        ax.set_title(self.id, loc="left", fontsize="medium")
        return ax

    def report(self, folder=".", browser=True):
        """Send this trace in as a specimen: write a zip and open a prefilled issue on the zoo.

        Drag the zip into the issue form. See :func:`pypilzoo.draft_contribution`.

        Parameters
        ----------
        folder : str or Path
            where to write the zip
        browser : bool
            open the issue form in the web browser; the URL is printed as well

        Returns
        -------
        Path
            the zip
        """
        from ._contribute import report
        return report(self, folder, browser)

    def save(self, zoo, id, recording=None):
        """Write this trace as specimen `id` into a local checkout of the zoo.

        Parameters
        ----------
        zoo : str or Path
            the pupil-zoo repository
        id : str
            the new specimen's ID, e.g. ``"B-009"``
        recording : str, optional
            for a draft with an external recording: the ID of the zoo
            recording it has been registered as (e.g. ``"eyelink_02"``), to
            refer to that instead

        Returns
        -------
        Path
            the specimen folder, ``collection/specimens/<id>``
        """
        from ._contribute import save
        return save(self, zoo, id, recording)
