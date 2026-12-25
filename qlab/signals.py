from __future__ import annotations

from dataclasses import dataclass
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from qlab.indicators import atr, bollinger, day_vwap, donchian, ema, resample, rsi

_LONDON = ZoneInfo("Europe/London")
_NEW_YORK = ZoneInfo("America/New_York")

_TF_DURATION = {
    "M15": pd.Timedelta("15min"),
    "H1": pd.Timedelta("1h"),
}

_VALID_TRIGGERS = frozenset(
    {"asia", "nyorb", "sweep", "donchian", "squeeze", "rsi", "vwap", "pullback"}
)
_VALID_TRENDS = frozenset({"none", "ema_h1", "vwap"})
_VALID_VOLS = frozenset({"none", "atr"})


def _ny_17_trading_days(idx_utc: pd.DatetimeIndex) -> np.ndarray:
    """Assign each UTC timestamp to a trading day ordinal with 17:00 America/New_York cutoff."""
    if len(idx_utc) == 0:
        return np.array([], dtype=np.int64)
    ny_dt = idx_utc.tz_convert(_NEW_YORK)
    base_ord = ny_dt.year * 10000 + ny_dt.month * 100 + ny_dt.day
    after_cut = ny_dt.hour >= 17
    if np.any(after_cut):
        shifted = (ny_dt + pd.Timedelta(hours=7))
        return np.asarray(
            shifted.year * 10000 + shifted.month * 100 + shifted.day, dtype=np.int64
        )
    return np.asarray(base_ord, dtype=np.int64)


def _date_ord(idx: pd.DatetimeIndex) -> np.ndarray:
    return np.asarray(idx.year * 10000 + idx.month * 100 + idx.day, dtype=np.int64)


def _compute_asia_ranges(
    m1_time: pd.DatetimeIndex,
    m1_high: np.ndarray,
    m1_low: np.ndarray,
    bar_time: pd.DatetimeIndex,
    bar_close: pd.DatetimeIndex,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute Asia range [00:00 UTC, 08:00 Europe/London) aligned to bars with zero lookahead."""
    n_bars = len(bar_time)
    asia_high = np.full(n_bars, np.nan, dtype=np.float64)
    asia_low = np.full(n_bars, np.nan, dtype=np.float64)
    asia_open_flag = np.zeros(n_bars, dtype=bool)
    bar_utc_day = _date_ord(bar_time)

    if n_bars == 0 or len(m1_time) == 0:
        return asia_high, asia_low, asia_open_flag, bar_utc_day

    m1_utc_day = _date_ord(m1_time)
    m1_lon = m1_time.tz_convert(_LONDON)
    in_asia = (m1_lon.hour < 8) & (_date_ord(m1_lon) == m1_utc_day)
    # In summer (BST = UTC+1), 23:00-23:59 UTC is 00:00-00:59 London next day;
    # requiring _date_ord(m1_lon) == m1_utc_day prevents leaking it into Asia range.
    m1_asia_df = pd.DataFrame(
        {
            "day": m1_utc_day[in_asia],
            "high": m1_high[in_asia],
            "low": m1_low[in_asia],
        }
    )
    if m1_asia_df.empty:
        return asia_high, asia_low, asia_open_flag, bar_utc_day

    grouped = m1_asia_df.groupby("day", sort=True).agg(
        high=("high", "max"), low=("low", "min")
    )
    day_hi_map = grouped["high"].to_dict()
    day_lo_map = grouped["low"].to_dict()

    bar_close_lon = bar_close.tz_convert(_LONDON)
    bar_lon_min = bar_close_lon.hour * 60 + bar_close_lon.minute
    # Range is closed once bar_close >= 08:00 Europe/London on that UTC day
    # (or if bar_close has already rolled past midnight to the next London day).
    bar_close_utc_day = _date_ord(bar_close)
    is_closed = np.asarray(
        (bar_close_lon.hour >= 8) | (bar_close_utc_day > bar_utc_day),
        dtype=bool,
    )
    _ = bar_lon_min  # kept clear for readability

    for i in range(n_bars):
        if not is_closed[i]:
            continue
        d = int(bar_utc_day[i])
        if d in day_hi_map:
            asia_high[i] = day_hi_map[d]
            asia_low[i] = day_lo_map[d]
            asia_open_flag[i] = True

    return asia_high, asia_low, asia_open_flag, bar_utc_day


def _compute_nyorb_ranges(
    m1_time: pd.DatetimeIndex,
    m1_high: np.ndarray,
    m1_low: np.ndarray,
    bar_time: pd.DatetimeIndex,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute NY ORB [09:30, 10:00) America/New_York aligned to bars starting >= 10:00 NY."""
    n_bars = len(bar_time)
    orb_high = np.full(n_bars, np.nan, dtype=np.float64)
    orb_low = np.full(n_bars, np.nan, dtype=np.float64)
    after_orb = np.zeros(n_bars, dtype=bool)

    bar_ny = bar_time.tz_convert(_NEW_YORK)
    bar_ny_day = _date_ord(bar_ny)
    bar_ny_min = bar_ny.hour * 60 + bar_ny.minute

    if n_bars == 0 or len(m1_time) == 0:
        return orb_high, orb_low, after_orb, bar_ny_day

    m1_ny = m1_time.tz_convert(_NEW_YORK)
    m1_ny_day = _date_ord(m1_ny)
    m1_ny_min = m1_ny.hour * 60 + m1_ny.minute
    in_orb = (m1_ny_min >= 9 * 60 + 30) & (m1_ny_min < 10 * 60)

    orb_df = pd.DataFrame(
        {
            "day": m1_ny_day[in_orb],
            "high": m1_high[in_orb],
            "low": m1_low[in_orb],
        }
    )
    if orb_df.empty:
        return orb_high, orb_low, after_orb, bar_ny_day

    grouped = orb_df.groupby("day", sort=True).agg(
        high=("high", "max"), low=("low", "min")
    )
    hi_map = grouped["high"].to_dict()
    lo_map = grouped["low"].to_dict()

    for i in range(n_bars):
        if bar_ny_min[i] < 10 * 60:
            continue
        d = int(bar_ny_day[i])
        if d in hi_map:
            orb_high[i] = hi_map[d]
            orb_low[i] = lo_map[d]
            after_orb[i] = True

    return orb_high, orb_low, after_orb, bar_ny_day


def _compute_prev_day_hl(
    m1_time: pd.DatetimeIndex,
    m1_high: np.ndarray,
    m1_low: np.ndarray,
    bar_time: pd.DatetimeIndex,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute previous trading day's High/Low (17:00 America/New_York cutoff)."""
    n_bars = len(bar_time)
    prev_high = np.full(n_bars, np.nan, dtype=np.float64)
    prev_low = np.full(n_bars, np.nan, dtype=np.float64)
    if n_bars == 0 or len(m1_time) == 0:
        return prev_high, prev_low

    m1_days = _ny_17_trading_days(m1_time)
    df = pd.DataFrame({"day": m1_days, "high": m1_high, "low": m1_low})
    daily = df.groupby("day", sort=True).agg(high=("high", "max"), low=("low", "min"))
    day_keys = daily.index.to_numpy(dtype=np.int64)
    day_hi = daily["high"].to_numpy(dtype=np.float64)
    day_lo = daily["low"].to_numpy(dtype=np.float64)

    bar_days = _ny_17_trading_days(bar_time)
    pos = np.searchsorted(day_keys, bar_days, side="left") - 1
    valid = pos >= 0
    prev_high[valid] = day_hi[pos[valid]]
    prev_low[valid] = day_lo[pos[valid]]
    return prev_high, prev_low


def _compute_h1_vol_ok(h1_time: pd.DatetimeIndex, h1_atr: np.ndarray) -> np.ndarray:
    """For each H1 bar, True iff its ATR14 > median of daily ATR14 across 20 prior trading days."""
    n = len(h1_time)
    out = np.zeros(n, dtype=bool)
    if n == 0:
        return out

    h1_days = _ny_17_trading_days(h1_time)
    df = pd.DataFrame({"day": h1_days, "atr": h1_atr})
    valid_df = df.dropna(subset=["atr"])
    if valid_df.empty:
        return out

    daily_med = valid_df.groupby("day", sort=True)["atr"].median()
    # Strictly prior 20 trading days (shift 1 excludes the current day)
    prior_20_med = daily_med.shift(1).rolling(window=20, min_periods=20).median()
    day_keys = prior_20_med.index.to_numpy(dtype=np.int64)
    day_thresh = prior_20_med.to_numpy(dtype=np.float64)

    pos = np.searchsorted(day_keys, h1_days, side="left")
    in_range = (pos < len(day_keys)) & (day_keys[np.minimum(pos, len(day_keys) - 1)] == h1_days)
    thresh = np.full(n, np.nan, dtype=np.float64)
    thresh[in_range] = day_thresh[pos[in_range]]
    out = np.isfinite(h1_atr) & np.isfinite(thresh) & (h1_atr > thresh)
    return np.asarray(out, dtype=bool)


@dataclass
class Context:
    tf: str
    bars: pd.DataFrame
    h1: pd.DataFrame
    atr: np.ndarray
    rsi: np.ndarray
    ema50: np.ndarray
    ema200: np.ndarray
    bb_mid: np.ndarray
    bb_upper: np.ndarray
    bb_lower: np.ndarray
    donchian_upper: np.ndarray
    donchian_lower: np.ndarray
    vwap: np.ndarray
    asia_high: np.ndarray
    asia_low: np.ndarray
    asia_ready: np.ndarray
    bar_utc_day: np.ndarray
    nyorb_high: np.ndarray
    nyorb_low: np.ndarray
    nyorb_ready: np.ndarray
    bar_ny_day: np.ndarray
    prev_day_high: np.ndarray
    prev_day_low: np.ndarray
    h1_close_aligned: np.ndarray
    h1_ema50_aligned: np.ndarray
    h1_vol_ok_aligned: np.ndarray

    @classmethod
    def build(cls, m1: pd.DataFrame, tf: str) -> Context:
        if tf not in _TF_DURATION:
            raise ValueError(
                f"Unsupported timeframe {tf!r}; expected one of {sorted(_TF_DURATION)}."
            )

        m1_clean = m1.loc[:, ["time", "open", "high", "low", "close", "tick_volume"]].copy()
        m1_clean["time"] = pd.to_datetime(m1_clean["time"], utc=True)
        m1_clean = m1_clean.sort_values("time", kind="mergesort").reset_index(drop=True)

        bars = resample(m1_clean, tf)
        h1 = resample(m1_clean, "H1")

        bar_time = pd.DatetimeIndex(bars["time"])
        bar_close = bar_time + _TF_DURATION[tf]
        close = bars["close"].to_numpy(dtype=np.float64)

        atr_vals = atr(bars, 14)
        rsi_vals = rsi(close, 14)
        ema50_vals = ema(close, 50)
        ema200_vals = ema(close, 200)
        bb_mid, bb_upper, bb_lower = bollinger(close, 20, 2.0)
        don_hi, don_lo = donchian(bars, 20)

        m1_time = pd.DatetimeIndex(m1_clean["time"])
        m1_high = m1_clean["high"].to_numpy(dtype=np.float64)
        m1_low = m1_clean["low"].to_numpy(dtype=np.float64)

        n_bars = len(bars)
        vwap_aligned = np.full(n_bars, np.nan, dtype=np.float64)
        if n_bars > 0 and len(m1_clean) > 0:
            vwap_m1 = day_vwap(m1_clean)
            m1_ns = m1_time.as_unit("ns").asi8
            bar_start_ns = bar_time.as_unit("ns").asi8
            bar_close_ns = bar_close.as_unit("ns").asi8
            last_idx = np.searchsorted(m1_ns, bar_close_ns, side="left") - 1
            valid = (last_idx >= 0) & (m1_ns[np.maximum(last_idx, 0)] >= bar_start_ns)
            vwap_aligned[valid] = vwap_m1[last_idx[valid]]

        asia_hi, asia_lo, asia_ready, bar_utc_day = _compute_asia_ranges(
            m1_time, m1_high, m1_low, bar_time, bar_close
        )
        orb_hi, orb_lo, orb_ready, bar_ny_day = _compute_nyorb_ranges(
            m1_time, m1_high, m1_low, bar_time
        )
        prev_hi, prev_lo = _compute_prev_day_hl(m1_time, m1_high, m1_low, bar_time)

        # Align latest completely closed H1 bar (h1_close <= bar_close)
        h1_close_aligned = np.full(n_bars, np.nan, dtype=np.float64)
        h1_ema50_aligned = np.full(n_bars, np.nan, dtype=np.float64)
        h1_vol_ok_aligned = np.zeros(n_bars, dtype=bool)
        if n_bars > 0 and len(h1) > 0:
            h1_time = pd.DatetimeIndex(h1["time"])
            h1_close_vals = h1["close"].to_numpy(dtype=np.float64)
            h1_ema50 = ema(h1_close_vals, 50)
            h1_atr = atr(h1, 14)
            h1_vol_ok = _compute_h1_vol_ok(h1_time, h1_atr)

            h1_close_ns = (h1_time + _TF_DURATION["H1"]).as_unit("ns").asi8
            bar_close_ns = bar_close.as_unit("ns").asi8
            h_idx = np.searchsorted(h1_close_ns, bar_close_ns, side="right") - 1
            valid_h = h_idx >= 0
            h1_close_aligned[valid_h] = h1_close_vals[h_idx[valid_h]]
            h1_ema50_aligned[valid_h] = h1_ema50[h_idx[valid_h]]
            h1_vol_ok_aligned[valid_h] = h1_vol_ok[h_idx[valid_h]]

        return cls(
            tf=tf,
            bars=bars,
            h1=h1,
            atr=atr_vals,
            rsi=rsi_vals,
            ema50=ema50_vals,
            ema200=ema200_vals,
            bb_mid=bb_mid,
            bb_upper=bb_upper,
            bb_lower=bb_lower,
            donchian_upper=don_hi,
            donchian_lower=don_lo,
            vwap=vwap_aligned,
            asia_high=asia_hi,
            asia_low=asia_lo,
            asia_ready=asia_ready,
            bar_utc_day=bar_utc_day,
            nyorb_high=orb_hi,
            nyorb_low=orb_lo,
            nyorb_ready=orb_ready,
            bar_ny_day=bar_ny_day,
            prev_day_high=prev_hi,
            prev_day_low=prev_lo,
            h1_close_aligned=h1_close_aligned,
            h1_ema50_aligned=h1_ema50_aligned,
            h1_vol_ok_aligned=h1_vol_ok_aligned,
        )


def _once_per_day_breakout(
    close: np.ndarray,
    range_hi: np.ndarray,
    range_lo: np.ndarray,
    ready: np.ndarray,
    days: np.ndarray,
    require_cross: bool,
) -> np.ndarray:
    n = len(close)
    out = np.zeros(n, dtype=np.int8)
    used_long_day = -1
    used_short_day = -1

    for i in range(n):
        if not ready[i]:
            continue
        hi = range_hi[i]
        lo = range_lo[i]
        if not (np.isfinite(hi) and np.isfinite(lo)):
            continue
        d = int(days[i])
        c = close[i]
        if d != used_long_day and c > hi:
            if not require_cross or (i > 0 and close[i - 1] <= hi):
                out[i] = 1
                used_long_day = d
                continue
        if d != used_short_day and c < lo:
            if not require_cross or (i > 0 and close[i - 1] >= lo):
                out[i] = -1
                used_short_day = d
    return out


def trigger(name: str, ctx: Context) -> np.ndarray:
    if name not in _VALID_TRIGGERS:
        raise ValueError(
            f"Unknown trigger {name!r}; expected one of {sorted(_VALID_TRIGGERS)}."
        )

    n = len(ctx.bars)
    out = np.zeros(n, dtype=np.int8)
    if n == 0:
        return out

    close = ctx.bars["close"].to_numpy(dtype=np.float64)
    high = ctx.bars["high"].to_numpy(dtype=np.float64)
    low = ctx.bars["low"].to_numpy(dtype=np.float64)

    if name == "asia":
        return _once_per_day_breakout(
            close, ctx.asia_high, ctx.asia_low, ctx.asia_ready, ctx.bar_utc_day, require_cross=True
        )

    if name == "nyorb":
        return _once_per_day_breakout(
            close, ctx.nyorb_high, ctx.nyorb_low, ctx.nyorb_ready, ctx.bar_ny_day, require_cross=False
        )

    if name == "sweep":
        long_cond = (
            np.isfinite(ctx.prev_day_low)
            & np.isfinite(ctx.atr)
            & (low < ctx.prev_day_low - 0.1 * ctx.atr)
            & (close > ctx.prev_day_low)
        )
        short_cond = (
            np.isfinite(ctx.prev_day_high)
            & np.isfinite(ctx.atr)
            & (high > ctx.prev_day_high + 0.1 * ctx.atr)
            & (close < ctx.prev_day_high)
        )
        out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
        return out.astype(np.int8)

    if name == "donchian":
        long_cond = np.isfinite(ctx.donchian_upper) & (close > ctx.donchian_upper)
        short_cond = np.isfinite(ctx.donchian_lower) & (close < ctx.donchian_lower)
        out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
        return out.astype(np.int8)

    if name == "squeeze":
        width = pd.Series(ctx.bb_upper - ctx.bb_lower)
        prev_width = width.shift(1).to_numpy(dtype=np.float64)
        p20 = width.shift(1).rolling(window=100, min_periods=100).quantile(0.20).to_numpy(
            dtype=np.float64
        )
        squeezed = np.isfinite(prev_width) & np.isfinite(p20) & (prev_width <= p20)
        long_cond = squeezed & np.isfinite(ctx.bb_upper) & (close > ctx.bb_upper)
        short_cond = squeezed & np.isfinite(ctx.bb_lower) & (close < ctx.bb_lower)
        out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
        return out.astype(np.int8)

    if name == "rsi":
        r = ctx.rsi
        r_prev = np.concatenate([[np.nan], r[:-1]])
        long_cond = np.isfinite(r_prev) & np.isfinite(r) & (r_prev < 30.0) & (r >= 30.0)
        short_cond = np.isfinite(r_prev) & np.isfinite(r) & (r_prev > 70.0) & (r <= 70.0)
        out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
        return out.astype(np.int8)

    if name == "vwap":
        valid = np.isfinite(ctx.vwap) & np.isfinite(ctx.atr)
        raw_long = valid & (close < ctx.vwap - 2.0 * ctx.atr)
        raw_short = valid & (close > ctx.vwap + 2.0 * ctx.atr)
        prev_valid = np.concatenate([[False], valid[:-1]])
        prev_long = np.concatenate([[False], raw_long[:-1]])
        prev_short = np.concatenate([[False], raw_short[:-1]])
        long_cond = raw_long & prev_valid & ~prev_long
        short_cond = raw_short & prev_valid & ~prev_short
        out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
        return out.astype(np.int8)

    # name == "pullback"
    valid = np.isfinite(ctx.ema50) & np.isfinite(ctx.ema200)
    long_cond = (
        valid
        & (close > ctx.ema200)
        & (ctx.ema50 > ctx.ema200)
        & (low <= ctx.ema50)
        & (close > ctx.ema50)
    )
    short_cond = (
        valid
        & (close < ctx.ema200)
        & (ctx.ema50 < ctx.ema200)
        & (high >= ctx.ema50)
        & (close < ctx.ema50)
    )
    out = np.where(long_cond & ~short_cond, 1, np.where(short_cond & ~long_cond, -1, 0))
    return out.astype(np.int8)


def trend_ok(name: str, ctx: Context, direction: int) -> np.ndarray:
    if name not in _VALID_TRENDS:
        raise ValueError(
            f"Unknown trend filter {name!r}; expected one of {sorted(_VALID_TRENDS)}."
        )
    if direction not in (1, -1):
        raise ValueError(f"direction must be +1 or -1, got {direction!r}.")

    n = len(ctx.bars)
    if name == "none":
        return np.ones(n, dtype=bool)

    if name == "ema_h1":
        valid = np.isfinite(ctx.h1_close_aligned) & np.isfinite(ctx.h1_ema50_aligned)
        if direction == 1:
            return np.asarray(valid & (ctx.h1_close_aligned > ctx.h1_ema50_aligned), dtype=bool)
        return np.asarray(valid & (ctx.h1_close_aligned < ctx.h1_ema50_aligned), dtype=bool)

    # name == "vwap"
    close = ctx.bars["close"].to_numpy(dtype=np.float64)
    valid = np.isfinite(ctx.vwap)
    if direction == 1:
        return np.asarray(valid & (close > ctx.vwap), dtype=bool)
    return np.asarray(valid & (close < ctx.vwap), dtype=bool)


def vol_ok(name: str, ctx: Context) -> np.ndarray:
    if name not in _VALID_VOLS:
        raise ValueError(
            f"Unknown vol filter {name!r}; expected one of {sorted(_VALID_VOLS)}."
        )
    if name == "none":
        return np.ones(len(ctx.bars), dtype=bool)
    return ctx.h1_vol_ok_aligned.copy()
