from __future__ import annotations

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

_LONDON = ZoneInfo("Europe/London")
_NEW_YORK = ZoneInfo("America/New_York")
_VALID_SESSIONS = frozenset({"london", "newyork", "both"})

_LONDON_OPEN_MIN = 8 * 60
_NY_OPEN_MIN = 9 * 60 + 30
_NY_CLOSE_MIN = 13 * 60


def _to_utc_index(times_utc) -> pd.DatetimeIndex:
    if isinstance(times_utc, pd.Timestamp):
        if times_utc.tzinfo is None:
            ts = times_utc.tz_localize("UTC")
        else:
            ts = times_utc.tz_convert("UTC")
        return pd.DatetimeIndex([ts])

    idx = pd.DatetimeIndex(pd.to_datetime(times_utc, utc=True))
    return idx


def in_session(times_utc, name: str) -> np.ndarray:
    if name not in _VALID_SESSIONS:
        raise ValueError(
            f"Unknown session {name!r}; expected one of {sorted(_VALID_SESSIONS)}."
        )

    idx = _to_utc_index(times_utc)
    if len(idx) == 0:
        return np.array([], dtype=bool)

    lon_dt = idx.tz_convert(_LONDON)
    ny_dt = idx.tz_convert(_NEW_YORK)

    lon_min = lon_dt.hour * 60 + lon_dt.minute + lon_dt.second / 60.0
    ny_min = ny_dt.hour * 60 + ny_dt.minute + ny_dt.second / 60.0

    london = np.asarray((lon_min >= _LONDON_OPEN_MIN) & (ny_min < _NY_OPEN_MIN), dtype=bool)
    newyork = np.asarray((ny_min >= _NY_OPEN_MIN) & (ny_min < _NY_CLOSE_MIN), dtype=bool)

    if name == "london":
        return london
    if name == "newyork":
        return newyork
    return london | newyork
