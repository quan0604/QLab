from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.sessions import in_session


def ts(value: str) -> pd.Timestamp:
    return pd.Timestamp(value, tz="UTC")


def test_us_dst_before_uk_dst() -> None:
    # 2026-03-10: US is in EDT (UTC-4), UK is still in GMT (UTC+0)
    # London session: [08:00 UTC, 13:30 UTC)
    # NY session:     [13:30 UTC, 17:00 UTC)
    assert in_session(ts("2026-03-10 08:00"), "london")
    assert in_session(ts("2026-03-10 13:30"), "newyork")
    assert not in_session(ts("2026-03-10 13:30"), "london")
    assert not in_session(ts("2026-03-10 17:00"), "newyork")


def test_winter_session_january() -> None:
    # 2025-01-15: UK is GMT (UTC+0), US is EST (UTC-5)
    # London: [08:00 UTC, 14:30 UTC), NY: [14:30 UTC, 18:00 UTC)
    times = pd.to_datetime(
        [
            "2025-01-15 07:59",
            "2025-01-15 08:00",
            "2025-01-15 14:29",
            "2025-01-15 14:30",
            "2025-01-15 17:59",
            "2025-01-15 18:00",
        ],
        utc=True,
    )
    assert np.array_equal(
        in_session(times, "london"),
        np.array([False, True, True, False, False, False]),
    )
    assert np.array_equal(
        in_session(times, "newyork"),
        np.array([False, False, False, True, True, False]),
    )
    assert np.array_equal(
        in_session(times, "both"),
        np.array([False, True, True, True, True, False]),
    )


def test_summer_session_july() -> None:
    # 2025-07-15: UK is BST (UTC+1), US is EDT (UTC-4)
    # London: [07:00 UTC, 13:30 UTC), NY: [13:30 UTC, 17:00 UTC)
    times = pd.to_datetime(
        [
            "2025-07-15 06:59",
            "2025-07-15 07:00",
            "2025-07-15 13:29",
            "2025-07-15 13:30",
            "2025-07-15 16:59",
            "2025-07-15 17:00",
        ],
        utc=True,
    )
    assert np.array_equal(
        in_session(times, "london"),
        np.array([False, True, True, False, False, False]),
    )
    assert np.array_equal(
        in_session(times, "newyork"),
        np.array([False, False, False, True, True, False]),
    )
    assert np.array_equal(
        in_session(times, "both"),
        np.array([False, True, True, True, True, False]),
    )


def test_invalid_session_name() -> None:
    with pytest.raises(ValueError):
        in_session(ts("2025-07-15 10:00"), "tokyo")
