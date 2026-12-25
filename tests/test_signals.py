from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.signals import Context, trigger, trend_ok, vol_ok


def _make_m1_from_bars(
    start_utc: str,
    tf: str,
    ohlcv: list[tuple[float, float, float, float, float]],
) -> pd.DataFrame:
    """Build M1 rows where each bar of `tf` has 1 M1 row at bar start (enough for resample)."""
    step = pd.Timedelta("15min") if tf == "M15" else pd.Timedelta("1h")
    start = pd.Timestamp(start_utc, tz="UTC")
    rows = []
    for i, (o, h, l, c, v) in enumerate(ohlcv):
        rows.append((start + i * step, o, h, l, c, v))
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume"])


def _synthetic_m1(days: int = 30, seed: int = 42) -> pd.DataFrame:
    """Generate continuous synthetic M1 bars (1 bar per 15min for speed in lookahead tests,
    plus dense bars around Asia/NYORB boundaries).
    """
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2022-01-03 00:00", tz="UTC")
    times = pd.date_range(start, periods=days * 96, freq="15min", tz="UTC")
    steps = rng.normal(0.0, 1.0, size=len(times))
    close = 1900.0 + np.cumsum(steps)
    open_ = np.concatenate([[1900.0], close[:-1]])
    spread_hi = rng.uniform(0.5, 2.0, size=len(times))
    spread_lo = rng.uniform(0.5, 2.0, size=len(times))
    high = np.maximum(open_, close) + spread_hi
    low = np.minimum(open_, close) - spread_lo
    vol = rng.integers(50, 500, size=len(times))
    return pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": vol,
        }
    )


ALL_TRIGGERS = [
    "asia",
    "nyorb",
    "sweep",
    "donchian",
    "squeeze",
    "rsi",
    "vwap",
    "pullback",
]


def test_invalid_names_raise() -> None:
    m1 = _synthetic_m1(days=3)
    ctx = Context.build(m1, "H1")
    with pytest.raises(ValueError):
        trigger("unknown", ctx)
    with pytest.raises(ValueError):
        trend_ok("unknown", ctx, 1)
    with pytest.raises(ValueError):
        trend_ok("ema_h1", ctx, 0)
    with pytest.raises(ValueError):
        vol_ok("unknown", ctx)


def test_trigger_donchian() -> None:
    # 20 bars flat [90, 100], bar 20 breaks above 100 (+1), bar 21 stays inside (0), bar 22 breaks below 90 (-1)
    ohlcv = [(95.0, 100.0, 90.0, 95.0, 100.0)] * 20
    ohlcv.append((99.0, 105.0, 98.0, 102.0, 100.0))  # +1
    ohlcv.append((101.0, 102.0, 95.0, 96.0, 100.0))  # 0
    ohlcv.append((95.0, 96.0, 85.0, 88.0, 100.0))    # -1
    ctx = Context.build(_make_m1_from_bars("2022-01-03 00:00", "M15", ohlcv), "M15")
    sig = trigger("donchian", ctx)
    assert sig.dtype == np.int8
    assert sig[20] == 1
    assert sig[21] == 0
    assert sig[22] == -1


def test_trigger_rsi() -> None:
    # Drop steeply so RSI = 0 (< 30), then bounce +16 so RSI crosses >= 30 (+1); mirror for Short (-1)
    closes_long = [100.0 - i * 2.0 for i in range(18)] + [82.0]
    ohlcv_long = [(c, c + 0.5, c - 0.5, c, 100.0) for c in closes_long]
    ctx_l = Context.build(_make_m1_from_bars("2022-01-03 00:00", "H1", ohlcv_long), "H1")
    sig_l = trigger("rsi", ctx_l)
    assert sig_l[-1] == 1
    assert sig_l[-2] == 0

    closes_short = [100.0 + i * 2.0 for i in range(18)] + [118.0]
    ohlcv_short = [(c, c + 0.5, c - 0.5, c, 100.0) for c in closes_short]
    ctx_s = Context.build(_make_m1_from_bars("2022-01-03 00:00", "H1", ohlcv_short), "H1")
    sig_s = trigger("rsi", ctx_s)
    assert sig_s[-1] == -1
    assert sig_s[-2] == 0


def test_trigger_pullback() -> None:
    # Slow steady uptrend so close > EMA200 and EMA50 > EMA200, then one pullback bar touching EMA50
    n = 230
    closes = [1000.0 + i * 1.0 for i in range(n)]
    ohlcv = [(c - 0.2, c + 0.5, c - 0.5, c, 100.0) for c in closes]
    # Last bar: stays above EMA50 on close, but dips low well below EMA50 (~1205)
    c_last = closes[-1]
    ohlcv[-1] = (c_last, c_last + 1.0, c_last - 40.0, c_last, 100.0)
    ctx_l = Context.build(_make_m1_from_bars("2022-01-03 00:00", "M15", ohlcv), "M15")
    sig_l = trigger("pullback", ctx_l)
    assert sig_l[-1] == 1
    assert sig_l[-2] == 0  # previous bar did not touch EMA50

    # Symmetric downtrend
    closes_s = [2000.0 - i * 1.0 for i in range(n)]
    ohlcv_s = [(c + 0.2, c + 0.5, c - 0.5, c, 100.0) for c in closes_s]
    cs_last = closes_s[-1]
    ohlcv_s[-1] = (cs_last, cs_last + 40.0, cs_last - 1.0, cs_last, 100.0)
    ctx_s = Context.build(_make_m1_from_bars("2022-01-03 00:00", "M15", ohlcv_s), "M15")
    sig_s = trigger("pullback", ctx_s)
    assert sig_s[-1] == -1
    assert sig_s[-2] == 0


def test_trigger_squeeze() -> None:
    # 125 flat bars -> prev BB width is 0 (<= p20 of 100 zero widths), then breakout up (+1) or down (-1)
    ohlcv_l = [(100.0, 100.5, 99.5, 100.0, 100.0)] * 125
    ohlcv_l.append((100.0, 110.0, 100.0, 108.0, 100.0))  # +1
    ohlcv_l.append((108.0, 109.0, 107.0, 108.0, 100.0))  # 0 (prev width > 0)
    ctx_l = Context.build(_make_m1_from_bars("2022-01-03 00:00", "M15", ohlcv_l), "M15")
    sig_l = trigger("squeeze", ctx_l)
    assert sig_l[125] == 1
    assert sig_l[126] == 0

    ohlcv_s = [(100.0, 100.5, 99.5, 100.0, 100.0)] * 125
    ohlcv_s.append((100.0, 100.0, 90.0, 92.0, 100.0))  # -1
    ctx_s = Context.build(_make_m1_from_bars("2022-01-03 00:00", "M15", ohlcv_s), "M15")
    assert trigger("squeeze", ctx_s)[125] == -1


def test_trigger_vwap() -> None:
    # 15 H1 bars on 2022-01-04 (range = 2.0 -> ATR14 = 2.0), flat around 100.0 (VWAP = 100.0)
    # Bar 15: close drops to 95.0 (< 100 - 2*2 = 96.0) -> +1; bar 16 stays 95.0 -> 0
    ohlcv = [(100.0, 101.0, 99.0, 100.0, 100.0)] * 15
    ohlcv.append((100.0, 100.5, 94.5, 95.0, 1.0))  # +1 (tiny vol keeps vwap ~100)
    ohlcv.append((95.0, 95.5, 94.5, 95.0, 1.0))    # 0 (already below vwap - 2*atr)
    ctx_l = Context.build(_make_m1_from_bars("2022-01-04 00:00", "H1", ohlcv), "H1")
    sig_l = trigger("vwap", ctx_l)
    assert sig_l[15] == 1
    assert sig_l[16] == 0

    ohlcv_s = [(100.0, 101.0, 99.0, 100.0, 100.0)] * 15
    ohlcv_s.append((100.0, 105.5, 99.5, 105.0, 1.0))  # -1
    ctx_s = Context.build(_make_m1_from_bars("2022-01-04 00:00", "H1", ohlcv_s), "H1")
    assert trigger("vwap", ctx_s)[15] == -1


def test_trigger_asia_once_per_direction_per_day() -> None:
    # 2022-01-10 (winter): Asia [00:00, 08:00) UTC -> range [95, 105]
    # H1 bars 00..07: inside [95, 105]
    ohlcv = [(100.0, 105.0, 95.0, 100.0, 100.0)] * 8
    # 08:00: breaks above 105 -> +1
    ohlcv.append((100.0, 108.0, 100.0, 107.0, 100.0))
    # 09:00: falls back inside -> 0
    ohlcv.append((107.0, 107.0, 100.0, 101.0, 100.0))
    # 10:00: breaks above 105 a second time -> 0 (already used Long today!)
    ohlcv.append((101.0, 108.0, 101.0, 107.0, 100.0))
    # 11:00: breaks below 95 -> -1 (Short still allowed once!)
    ohlcv.append((107.0, 107.0, 92.0, 93.0, 100.0))
    ctx = Context.build(_make_m1_from_bars("2022-01-10 00:00", "H1", ohlcv), "H1")
    sig = trigger("asia", ctx)
    assert sig[7] == 0   # 07:00 bar closes at 08:00, close=100 inside range
    assert sig[8] == 1   # first Long break
    assert sig[9] == 0
    assert sig[10] == 0  # second Long break blocked
    assert sig[11] == -1 # first Short break


def test_asia_summer_no_late_utc_leak() -> None:
    # A.1 regression: 2022-07-05 (BST = UTC+1)
    # Asia window is [00:00 UTC, 08:00 London) = [00:00 UTC, 07:00 UTC)
    # M1 at 23:30 UTC on 2022-07-05 is 00:30 London on 2022-07-06 -> must NOT leak into 2022-07-05 Asia!
    times = pd.date_range("2022-07-05 00:00", "2022-07-05 23:45", freq="15min", tz="UTC")
    high = np.full(len(times), 2000.5)
    low = np.full(len(times), 1999.5)
    close = np.full(len(times), 2000.0)
    open_ = np.full(len(times), 2000.0)
    # Spike at 23:30 UTC
    spike_idx = int(np.where(times == pd.Timestamp("2022-07-05 23:30", tz="UTC"))[0][0])
    high[spike_idx] = 2100.0
    m1 = pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": np.full(len(times), 100.0),
        }
    )
    ctx = Context.build(m1, "M15")
    idx_1000 = int(np.where(ctx.bars["time"] == pd.Timestamp("2022-07-05 10:00", tz="UTC"))[0][0])
    assert ctx.asia_high[idx_1000] == pytest.approx(2000.5)


def test_trigger_nyorb_once_per_direction_per_day() -> None:
    # 2022-01-10 (EST = UTC-5): NY ORB [09:30, 10:00) NY = [14:30, 15:00) UTC
    # M15 bars from 14:00 UTC:
    # 14:00 (inside before ORB), 14:15, 14:30 (ORB [95, 105]), 14:45 (ORB [95, 105]),
    # 15:00 (first bar after 10:00 NY -> breaks up +1),
    # 15:15 (back inside -> 0), 15:30 (breaks up again -> 0),
    # 15:45 (breaks down -> -1)
    ohlcv = [
        (100.0, 101.0, 99.0, 100.0, 100.0),   # 14:00
        (100.0, 101.0, 99.0, 100.0, 100.0),   # 14:15
        (100.0, 105.0, 95.0, 100.0, 100.0),   # 14:30 (ORB)
        (100.0, 104.0, 96.0, 100.0, 100.0),   # 14:45 (ORB)
        (100.0, 108.0, 100.0, 107.0, 100.0),  # 15:00 (+1)
        (107.0, 107.0, 100.0, 100.0, 100.0),  # 15:15 (0)
        (100.0, 109.0, 100.0, 108.0, 100.0),  # 15:30 (0, blocked)
        (108.0, 108.0, 92.0, 93.0, 100.0),    # 15:45 (-1)
    ]
    ctx = Context.build(_make_m1_from_bars("2022-01-10 14:00", "M15", ohlcv), "M15")
    sig = trigger("nyorb", ctx)
    assert sig[3] == 0   # still forming ORB
    assert sig[4] == 1
    assert sig[5] == 0
    assert sig[6] == 0
    assert sig[7] == -1


def test_trigger_sweep() -> None:
    # Day 1 (NY-17:00 cut): 2022-01-10 00:00..16:00 UTC -> 17 H1 bars, [95, 105], range=10 -> ATR14=10
    # Day 2 starts at 2022-01-10 22:00 UTC (17:00 EST)
    ohlcv = [(100.0, 105.0, 95.0, 100.0, 100.0)] * 17
    rows = [
        (pd.Timestamp("2022-01-10 00:00", tz="UTC") + pd.Timedelta(hours=i), *bar)
        for i, bar in enumerate(ohlcv)
    ]
    # Day 2 bars (starting 22:00 UTC = 17:00 NY):
    # 22:00: low = 93.5 (< 95 - 0.1*10 = 94.0), close = 96.0 (> 95) -> +1
    rows.append((pd.Timestamp("2022-01-10 22:00", tz="UTC"), 96.0, 97.0, 93.5, 96.0, 100.0))
    # 23:00: low = 94.5 (NOT < 94.0) -> 0
    rows.append((pd.Timestamp("2022-01-10 23:00", tz="UTC"), 96.0, 97.0, 94.5, 96.0, 100.0))
    # 00:00 next UTC (still Day 2 NY-17:00): high = 107.0 (> 105 + 1.0 = 106.0), close = 104.0 (< 105) -> -1
    rows.append((pd.Timestamp("2022-01-11 00:00", tz="UTC"), 104.0, 107.0, 103.0, 104.0, 100.0))
    m1 = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume"])
    ctx = Context.build(m1, "H1")
    sig = trigger("sweep", ctx)
    assert sig[17] == 1
    assert sig[18] == 0
    assert sig[19] == -1


def test_trend_and_vol_filters() -> None:
    m1 = _synthetic_m1(days=30, seed=7)
    ctx = Context.build(m1, "M15")

    assert np.all(trend_ok("none", ctx, 1))
    assert np.all(trend_ok("none", ctx, -1))
    assert np.all(vol_ok("none", ctx))

    t_ema_l = trend_ok("ema_h1", ctx, 1)
    t_ema_s = trend_ok("ema_h1", ctx, -1)
    assert t_ema_l.dtype == bool
    assert not np.any(t_ema_l & t_ema_s)
    # First 49 H1 bars do not have EMA50 yet -> must be False
    assert not np.any(t_ema_l[:49])

    t_vwap_l = trend_ok("vwap", ctx, 1)
    t_vwap_s = trend_ok("vwap", ctx, -1)
    assert t_vwap_l.dtype == bool
    assert not np.any(t_vwap_l & t_vwap_s)

    v_atr = vol_ok("atr", ctx)
    assert v_atr.dtype == bool
    # First 20 trading days have no 20-day baseline -> must start False
    assert not np.any(v_atr[:20])


def _random_cuts(m1: pd.DataFrame, k: int = 50, seed: int = 1) -> list[pd.Timestamp]:
    rng = np.random.default_rng(seed)
    # Sample cuts inside the second half so warmup is present and part has bars
    valid_times = m1["time"].iloc[len(m1) // 3 : -10].to_numpy()
    chosen = rng.choice(valid_times, size=k, replace=False)
    return [pd.Timestamp(t).tz_convert("UTC") for t in sorted(chosen)]


_SYNTH_FOR_LOOKAHEAD = _synthetic_m1(days=28, seed=11)
_CUTS = _random_cuts(_SYNTH_FOR_LOOKAHEAD, k=50, seed=1)


@pytest.mark.parametrize("tf", ["M15", "H1"])
@pytest.mark.parametrize("cut", _CUTS)
def test_no_lookahead(tf: str, cut: pd.Timestamp) -> None:
    full_ctx = Context.build(_SYNTH_FOR_LOOKAHEAD, tf)
    part_m1 = _SYNTH_FOR_LOOKAHEAD[_SYNTH_FOR_LOOKAHEAD["time"] < cut]
    part_ctx = Context.build(part_m1, tf)
    n = len(part_ctx.bars) - 1
    assert n > 0

    for name in ALL_TRIGGERS:
        full_sig = trigger(name, full_ctx)
        part_sig = trigger(name, part_ctx)
        assert np.array_equal(full_sig[:n], part_sig[:n]), f"lookahead in {name} ({tf}) at {cut}"

    for tname in ("none", "ema_h1", "vwap"):
        for d in (1, -1):
            assert np.array_equal(
                trend_ok(tname, full_ctx, d)[:n],
                trend_ok(tname, part_ctx, d)[:n],
            ), f"lookahead in trend_ok({tname}, {d}, {tf}) at {cut}"

    for vname in ("none", "atr"):
        assert np.array_equal(
            vol_ok(vname, full_ctx)[:n],
            vol_ok(vname, part_ctx)[:n],
        ), f"lookahead in vol_ok({vname}, {tf}) at {cut}"
