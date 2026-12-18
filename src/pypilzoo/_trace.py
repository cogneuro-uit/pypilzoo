"""Samples of a recording or specimen, with the windows the zoo shows."""
from dataclasses import dataclass, field
import re

import numpy as np
import pandas as pd

EYES = ("left", "right")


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
        the catalog entry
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

    def to_pypillometry(self, name=None, **kwargs):
        """The trace as a :class:`pypillometry.EyeData` object.

        Invalid samples are masked. Gaze columns ``gaze_x_<eye>`` and
        ``gaze_y_<eye>``, when both are there, become the eye's x and y. Further keyword arguments,
        e.g. ``experimental_setup``, are passed to ``EyeData``.
        """
        try:
            import pypillometry as pp
        except ImportError as error:
            raise ImportError("Install pypillometry: pip install 'pypilzoo[pypillometry]'") from error
        signals = {}
        for eye in self.eyes:
            signals[f"{eye}_pupil"] = self.pupil(eye).to_numpy(float)
            if {f"gaze_x_{eye}", f"gaze_y_{eye}"} <= set(self.data):
                for axis in "xy":
                    signals[f"{eye}_{axis}"] = self.data[f"gaze_{axis}_{eye}"].to_numpy(float)
        events = self.info.get("events") or []
        if events:
            signals.update(event_onsets=np.array([e["time_ms"] for e in events], float),
                           event_labels=np.array([e["label"] for e in events]))
        return pp.EyeData(time=self.data.time_ms.to_numpy(float), sampling_rate=self.sampling_rate,
                          name=name or self.id, **signals, **kwargs)

    def intervals(self, label=None):
        """The windows as :class:`pypillometry.Intervals` (ms), e.g. for ``pp.view(d, marks=...)``."""
        import pypillometry as pp
        animals = self.windows.animal.dropna().unique()
        return pp.Intervals(list(zip(self.windows.start, self.windows.end)), units="ms",
                            label=label or (animals[0] if len(animals) == 1 else self.id))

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
