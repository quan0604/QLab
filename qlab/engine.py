from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from qlab.costs import Costs
from qlab.indicators import atr, resample

_EXIT_HOUR_UTC = 20
_EXIT_OFFSET_NS = np.int64(_EXIT_HOUR_UTC * 3600 * 1_000_000_000)
_NS_PER_DAY = np.int64(86_400 * 1_000_000_000)


@dataclass(frozen=True)
class Outcomes:
    bar_time: pd.DatetimeIndex
    entry_time: pd.DatetimeIndex
    r_long: np.ndarray
    r_short: np.ndarray
    exit_long: pd.DatetimeIndex
    exit_short: pd.DatetimeIndex


def _sim_long(
    entry_idx: int,
    scan_end_idx: int,
    cutoff_idx: int,
    last_day_idx: int,
    m1_open: np.ndarray,
    m1_high: np.ndarray,
    m1_low: np.ndarray,
    m1_close: np.ndarray,
    sl_dist: float,
    sp: float,
    slip: float,
    comm_r: float,
    m_tp: float,
) -> tuple[float, int]:
    entry = m1_open[entry_idx] + sp
    sl = entry - sl_dist
    tp = entry + m_tp * sl_dist

    for j in range(entry_idx, scan_end_idx + 1):
        if m1_open[j] <= sl:
            exit_price = m1_open[j]
            raw_r = (exit_price - entry) / sl_dist
            return raw_r - 2.0 * slip - comm_r, j
        hit_sl = m1_low[j] <= sl
        hit_tp = m1_high[j] >= tp
        if hit_sl:
            raw_r = (sl - entry) / sl_dist
            return raw_r - 2.0 * slip - comm_r, j
        if hit_tp:
            raw_r = (tp - entry) / sl_dist
            return raw_r - slip - comm_r, j

    if cutoff_idx >= 0:
        exit_price = m1_open[cutoff_idx]
        exit_idx = cutoff_idx
    else:
        exit_price = m1_close[last_day_idx]
        exit_idx = last_day_idx
    raw_r = (exit_price - entry) / sl_dist
    return raw_r - 2.0 * slip - comm_r, exit_idx


def _sim_short(
    entry_idx: int,
    scan_end_idx: int,
    cutoff_idx: int,
    last_day_idx: int,
    m1_open: np.ndarray,
    m1_high: np.ndarray,
    m1_low: np.ndarray,
    m1_close: np.ndarray,
    sl_dist: float,
    sp: float,
    slip: float,
    comm_r: float,
    m_tp: float,
) -> tuple[float, int]:
    entry = m1_open[entry_idx]
    sl = entry + sl_dist
    tp = entry - m_tp * sl_dist

    for j in range(entry_idx, scan_end_idx + 1):
        if m1_open[j] + sp >= sl:
            exit_price = m1_open[j] + sp
            raw_r = (entry - exit_price) / sl_dist
            return raw_r - 2.0 * slip - comm_r, j
        hit_sl = (m1_high[j] + sp) >= sl
        hit_tp = (m1_low[j] + sp) <= tp
        if hit_sl:
            raw_r = (entry - sl) / sl_dist
            return raw_r - 2.0 * slip - comm_r, j
        if hit_tp:
            raw_r = (entry - tp) / sl_dist
            return raw_r - slip - comm_r, j

    if cutoff_idx >= 0:
        exit_price = m1_open[cutoff_idx] + sp
        exit_idx = cutoff_idx
    else:
        exit_price = m1_close[last_day_idx] + sp
        exit_idx = last_day_idx
    raw_r = (entry - exit_price) / sl_dist
    return raw_r - 2.0 * slip - comm_r, exit_idx


def build_outcomes(
    m1: pd.DataFrame,
    tf: str,
    k_sl: float,
    m_tp: float,
    costs: Costs,
) -> Outcomes:
    bars = resample(m1, tf)
    n_bars = len(bars)

    bar_time = pd.DatetimeIndex(bars["time"])
    entry_time_ns = np.full(n_bars, np.iinfo(np.int64).min, dtype=np.int64)
    r_long = np.full(n_bars, np.nan, dtype=np.float64)
    r_short = np.full(n_bars, np.nan, dtype=np.float64)
    exit_long_ns = np.full(n_bars, np.iinfo(np.int64).min, dtype=np.int64)
    exit_short_ns = np.full(n_bars, np.iinfo(np.int64).min, dtype=np.int64)

    if n_bars == 0 or m1.empty:
        empty_exits = pd.DatetimeIndex(pd.to_datetime(exit_long_ns, utc=True))
        return Outcomes(
            bar_time=bar_time,
            entry_time=empty_exits.copy(),
            r_long=r_long,
            r_short=r_short,
            exit_long=empty_exits,
            exit_short=empty_exits.copy(),
        )

    m1_sorted = m1.loc[:, ["time", "open", "high", "low", "close"]].copy()
    m1_sorted["time"] = pd.to_datetime(m1_sorted["time"], utc=True)
    m1_sorted = m1_sorted.sort_values("time", kind="mergesort").reset_index(drop=True)

    m1_time_idx = pd.DatetimeIndex(m1_sorted["time"])
    m1_ns = m1_time_idx.as_unit("ns").asi8
    m1_day = m1_ns // _NS_PER_DAY
    m1_hour = m1_time_idx.hour.to_numpy(dtype=np.int64)
    m1_open = m1_sorted["open"].to_numpy(dtype=np.float64)
    m1_high = m1_sorted["high"].to_numpy(dtype=np.float64)
    m1_low = m1_sorted["low"].to_numpy(dtype=np.float64)
    m1_close = m1_sorted["close"].to_numpy(dtype=np.float64)

    atr_vals = atr(bars, 14)
    bar_ns = bar_time.as_unit("ns").asi8
    n_m1 = len(m1_ns)

    slip = costs.slip_r * costs.mult
    spreads = np.asarray(costs.spread_by_hour, dtype=np.float64) * costs.mult
    comm_eff = costs.commission_per_oz * costs.mult

    for i in range(n_bars - 1):
        atr_i = atr_vals[i]
        if not np.isfinite(atr_i) or atr_i <= 0.0:
            continue

        next_ns = bar_ns[i + 1]
        next_day = next_ns // _NS_PER_DAY
        entry_idx = int(np.searchsorted(m1_ns, next_ns, side="left"))
        if entry_idx >= n_m1 or m1_day[entry_idx] != next_day:
            continue

        last_day_idx = int(np.searchsorted(m1_day, next_day, side="right")) - 1
        cutoff_ns = next_day * _NS_PER_DAY + _EXIT_OFFSET_NS
        cand_cutoff = int(np.searchsorted(m1_ns, cutoff_ns, side="left"))

        if cand_cutoff <= last_day_idx:
            if entry_idx >= cand_cutoff:
                continue
            cutoff_idx = cand_cutoff
            scan_end_idx = cutoff_idx - 1
        else:
            cutoff_idx = -1
            scan_end_idx = last_day_idx

        sl_dist = k_sl * atr_i
        sp = float(spreads[m1_hour[entry_idx]])
        comm_r = comm_eff / sl_dist

        rl, ex_l = _sim_long(
            entry_idx,
            scan_end_idx,
            cutoff_idx,
            last_day_idx,
            m1_open,
            m1_high,
            m1_low,
            m1_close,
            sl_dist,
            sp,
            slip,
            comm_r,
            m_tp,
        )
        rs, ex_s = _sim_short(
            entry_idx,
            scan_end_idx,
            cutoff_idx,
            last_day_idx,
            m1_open,
            m1_high,
            m1_low,
            m1_close,
            sl_dist,
            sp,
            slip,
            comm_r,
            m_tp,
        )

        entry_time_ns[i] = m1_ns[entry_idx]
        r_long[i] = rl
        exit_long_ns[i] = m1_ns[ex_l]
        r_short[i] = rs
        exit_short_ns[i] = m1_ns[ex_s]

    entry_time = pd.DatetimeIndex(pd.to_datetime(entry_time_ns, utc=True))
    exit_long = pd.DatetimeIndex(pd.to_datetime(exit_long_ns, utc=True))
    exit_short = pd.DatetimeIndex(pd.to_datetime(exit_short_ns, utc=True))

    return Outcomes(
        bar_time=bar_time,
        entry_time=entry_time,
        r_long=r_long,
        r_short=r_short,
        exit_long=exit_long,
        exit_short=exit_short,
    )
