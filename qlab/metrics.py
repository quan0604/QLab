from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from qlab.engine import Outcomes

_NS_PER_DAY = np.int64(86_400 * 1_000_000_000)
_NAT_NS = np.iinfo(np.int64).min


@dataclass(frozen=True)
class Trades:
    time: pd.DatetimeIndex
    direction: np.ndarray
    r: np.ndarray


@dataclass(frozen=True)
class Stats:
    n: int
    pf: float
    e: float
    t: float
    years_positive: int
    max_dd: float
    total_r_without_best_year: float


def select_trades(
    signal: np.ndarray,
    outcomes: Outcomes,
    session_mask: np.ndarray,
    max_per_day: int = 2,
) -> Trades:
    n = len(outcomes.bar_time)
    if len(signal) != n or len(session_mask) != n:
        raise ValueError(
            "signal, outcomes.bar_time, and session_mask must have the same length."
        )

    entry_ns = outcomes.entry_time.as_unit("ns").asi8
    exit_long_ns = outcomes.exit_long.as_unit("ns").asi8
    exit_short_ns = outcomes.exit_short.as_unit("ns").asi8
    r_long = outcomes.r_long
    r_short = outcomes.r_short

    times_out: list[int] = []
    dirs_out: list[int] = []
    r_out: list[float] = []

    busy_until_ns = _NAT_NS
    current_day = -1
    day_count = 0

    for i in range(n):
        sig = int(signal[i])
        if sig == 0 or not session_mask[i]:
            continue

        if sig > 0:
            r_val = float(r_long[i])
            exit_ns = int(exit_long_ns[i])
            direction = 1
        else:
            r_val = float(r_short[i])
            exit_ns = int(exit_short_ns[i])
            direction = -1

        if not np.isfinite(r_val) or exit_ns == _NAT_NS:
            continue

        t_ns = int(entry_ns[i])
        if t_ns == _NAT_NS or t_ns < busy_until_ns:
            continue

        day = t_ns // int(_NS_PER_DAY)
        if day != current_day:
            current_day = day
            day_count = 0
        if day_count >= max_per_day:
            continue

        times_out.append(t_ns)
        dirs_out.append(direction)
        r_out.append(r_val)
        busy_until_ns = exit_ns
        day_count += 1

    if not times_out:
        return Trades(
            time=pd.DatetimeIndex([], tz="UTC"),
            direction=np.array([], dtype=np.int8),
            r=np.array([], dtype=np.float64),
        )

    return Trades(
        time=pd.DatetimeIndex(pd.to_datetime(np.asarray(times_out, dtype=np.int64), utc=True)),
        direction=np.asarray(dirs_out, dtype=np.int8),
        r=np.asarray(r_out, dtype=np.float64),
    )


def summarize(trades: Trades, risk_per_trade: float = 0.0025) -> Stats:
    r = np.asarray(trades.r, dtype=np.float64)
    n = len(r)
    if n == 0:
        return Stats(
            n=0,
            pf=0.0,
            e=0.0,
            t=0.0,
            years_positive=0,
            max_dd=0.0,
            total_r_without_best_year=0.0,
        )

    pos = float(r[r > 0.0].sum())
    neg = float(np.abs(r[r < 0.0].sum()))
    if neg > 0.0:
        pf = pos / neg
    else:
        pf = float("inf") if pos > 0.0 else 0.0

    e = float(np.mean(r))
    if n >= 2:
        std = float(np.std(r, ddof=1))
        t_stat = (e / (std / math.sqrt(n))) if std > 0.0 else 0.0
    else:
        t_stat = 0.0

    eq = 1.0
    peak = 1.0
    max_dd = 0.0
    for ri in r:
        eq *= 1.0 + risk_per_trade * float(ri)
        if eq > peak:
            peak = eq
        dd = (peak - eq) / peak
        if dd > max_dd:
            max_dd = dd

    years = trades.time.year.to_numpy()
    year_totals: dict[int, float] = {}
    for y, ri in zip(years, r):
        yi = int(y)
        year_totals[yi] = year_totals.get(yi, 0.0) + float(ri)

    years_positive = sum(1 for v in year_totals.values() if v > 0.0)
    best_year_r = max(year_totals.values())
    total_r_without_best_year = float(r.sum() - best_year_r)

    return Stats(
        n=n,
        pf=pf,
        e=e,
        t=t_stat,
        years_positive=years_positive,
        max_dd=max_dd,
        total_r_without_best_year=total_r_without_best_year,
    )
