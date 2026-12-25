from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.indicators import atr, bollinger, day_vwap, donchian, ema, resample, rsi


def bars_with_range(rng: float, n: int = 50) -> pd.DataFrame:
    times = pd.date_range("2022-01-03 00:00", periods=n, freq="h", tz="UTC")
    base = np.full(n, 2000.0)
    return pd.DataFrame(
        {
            "time": times,
            "open": base,
            "high": base + rng / 2.0,
            "low": base - rng / 2.0,
            "close": base,
            "tick_volume": np.full(n, 100),
        }
    )


def test_atr_constant_range() -> None:
    out = atr(bars_with_range(2.0, n=50), n=14)
    assert isinstance(out, np.ndarray)
    assert out.dtype == np.float64
    assert np.all(np.isnan(out[:13]))
    assert out[13] == pytest.approx(2.0)
    assert out[-1] == pytest.approx(2.0)


def test_ema_seed_is_sma() -> None:
    out = ema(np.arange(1.0, 11.0), 5)
    assert isinstance(out, np.ndarray)
    assert out.dtype == np.float64
    assert np.all(np.isnan(out[:4]))
    assert out[4] == 3.0
    # Next step: k = 2 / (5 + 1) = 1/3 -> 6 * (1/3) + 3 * (2/3) = 4.0
    assert out[5] == pytest.approx(4.0)


def test_rsi_pure_up_and_down() -> None:
    up = np.arange(1.0, 31.0)
    down = np.arange(30.0, 0.0, -1.0)
    r_up = rsi(up, n=14)
    r_down = rsi(down, n=14)

    assert np.all(np.isnan(r_up[:14]))
    assert r_up[14] == pytest.approx(100.0)
    assert r_up[-1] == pytest.approx(100.0)

    assert np.all(np.isnan(r_down[:14]))
    assert r_down[14] == pytest.approx(0.0)
    assert r_down[-1] == pytest.approx(0.0)


def test_bollinger_constant_series() -> None:
    x = np.full(30, 1950.0)
    mid, upper, lower = bollinger(x, n=20, k=2.0)
    assert np.all(np.isnan(mid[:19]))
    assert np.allclose(mid[19:], 1950.0)
    assert np.allclose(upper[19:], 1950.0)
    assert np.allclose(lower[19:], 1950.0)


def test_donchian_excludes_current_bar() -> None:
    n = 25
    times = pd.date_range("2022-01-03 00:00", periods=n, freq="15min", tz="UTC")
    highs = np.full(n, 100.0)
    lows = np.full(n, 90.0)
    # Spike on bar index 20: must NOT appear in donchian at index 20, MUST appear at index 21
    highs[20] = 500.0
    lows[20] = 10.0
    bars = pd.DataFrame(
        {
            "time": times,
            "open": np.full(n, 95.0),
            "high": highs,
            "low": lows,
            "close": np.full(n, 95.0),
            "tick_volume": np.full(n, 10),
        }
    )
    upper, lower = donchian(bars, n=20)
    assert np.all(np.isnan(upper[:20]))
    assert np.all(np.isnan(lower[:20]))
    assert upper[20] == pytest.approx(100.0)
    assert lower[20] == pytest.approx(90.0)
    assert upper[21] == pytest.approx(500.0)
    assert lower[21] == pytest.approx(10.0)


def test_day_vwap_resets_at_0000_utc() -> None:
    times = pd.to_datetime(
        [
            "2022-01-03 23:58:00",
            "2022-01-03 23:59:00",
            "2022-01-04 00:00:00",
            "2022-01-04 00:01:00",
        ],
        utc=True,
    )
    m1 = pd.DataFrame(
        {
            "time": times,
            "open": [10.0, 20.0, 100.0, 200.0],
            "high": [10.0, 20.0, 100.0, 200.0],
            "low": [10.0, 20.0, 100.0, 200.0],
            "close": [10.0, 20.0, 100.0, 200.0],
            "tick_volume": [1.0, 3.0, 2.0, 2.0],
        }
    )
    vwap = day_vwap(m1)
    assert vwap[0] == pytest.approx(10.0)
    assert vwap[1] == pytest.approx((10.0 * 1.0 + 20.0 * 3.0) / 4.0)
    # Resets completely at 2022-01-04 00:00 UTC
    assert vwap[2] == pytest.approx(100.0)
    assert vwap[3] == pytest.approx(150.0)


def test_resample_drops_empty_bars_and_aligns_left() -> None:
    # M1 bars in [00:00, 00:02) and [01:00, 01:02) -> gap at 00:15, 00:30, 00:45 must be dropped
    times = pd.to_datetime(
        [
            "2022-01-03 00:00:00",
            "2022-01-03 00:01:00",
            "2022-01-03 01:00:00",
            "2022-01-03 01:01:00",
        ],
        utc=True,
    )
    m1 = pd.DataFrame(
        {
            "time": times,
            "open": [100.0, 102.0, 200.0, 205.0],
            "high": [105.0, 103.0, 210.0, 206.0],
            "low": [99.0, 101.0, 198.0, 202.0],
            "close": [102.0, 101.5, 205.0, 204.0],
            "tick_volume": [10, 20, 30, 40],
        }
    )
    m15 = resample(m1, "M15")
    assert len(m15) == 2
    assert list(m15["time"]) == [
        pd.Timestamp("2022-01-03 00:00", tz="UTC"),
        pd.Timestamp("2022-01-03 01:00", tz="UTC"),
    ]
    assert m15.iloc[0]["open"] == 100.0
    assert m15.iloc[0]["high"] == 105.0
    assert m15.iloc[0]["low"] == 99.0
    assert m15.iloc[0]["close"] == 101.5
    assert m15.iloc[0]["tick_volume"] == 30

    h1 = resample(m1, "H1")
    assert len(h1) == 2
    assert h1.iloc[1]["tick_volume"] == 70

    with pytest.raises(ValueError):
        resample(m1, "M5")
