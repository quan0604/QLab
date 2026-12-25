from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.engine import Outcomes
from qlab.metrics import Stats, Trades, select_trades, summarize


def _make_trades(r_vals: list[float], years: list[int] | None = None) -> Trades:
    n = len(r_vals)
    if years is None:
        times = pd.date_range("2022-01-03 10:00", periods=n, freq="h", tz="UTC")
    else:
        times = pd.DatetimeIndex(
            [pd.Timestamp(f"{y}-06-01 10:00", tz="UTC") for y in years]
        )
    return Trades(
        time=times,
        direction=np.ones(n, dtype=np.int8),
        r=np.asarray(r_vals, dtype=np.float64),
    )


def _make_outcomes(
    bar_times: list[str],
    r_long: list[float],
    exit_long: list[str],
    r_short: list[float] | None = None,
    exit_short: list[str] | None = None,
) -> Outcomes:
    n = len(bar_times)
    if r_short is None:
        r_short = [np.nan] * n
    if exit_short is None:
        exit_short = ["NaT"] * n
    return Outcomes(
        bar_time=pd.DatetimeIndex([pd.Timestamp(t, tz="UTC") for t in bar_times]),
        r_long=np.asarray(r_long, dtype=np.float64),
        r_short=np.asarray(r_short, dtype=np.float64),
        exit_long=pd.DatetimeIndex(
            [pd.NaT if e == "NaT" else pd.Timestamp(e, tz="UTC") for e in exit_long]
        ),
        exit_short=pd.DatetimeIndex(
            [pd.NaT if e == "NaT" else pd.Timestamp(e, tz="UTC") for e in exit_short]
        ),
    )


def test_no_overlap() -> None:
    outcomes = _make_outcomes(
        bar_times=["2022-01-03 10:00", "2022-01-03 10:15"],
        r_long=[1.5, -1.0],
        exit_long=["2022-01-03 11:00", "2022-01-03 11:30"],
    )
    sig = np.array([1, 1], dtype=np.int8)
    mask = np.array([True, True], dtype=bool)
    trades = select_trades(sig, outcomes, mask)
    assert len(trades.r) == 1
    assert trades.r[0] == pytest.approx(1.5)


def test_daily_limit() -> None:
    outcomes = _make_outcomes(
        bar_times=["2022-01-03 09:00", "2022-01-03 11:00", "2022-01-03 13:00"],
        r_long=[1.0, 1.0, 1.0],
        exit_long=["2022-01-03 09:30", "2022-01-03 11:30", "2022-01-03 13:30"],
    )
    sig = np.array([1, 1, 1], dtype=np.int8)
    mask = np.array([True, True, True], dtype=bool)
    trades = select_trades(sig, outcomes, mask, max_per_day=2)
    assert len(trades.r) == 2


def test_respects_session_mask_and_nan() -> None:
    outcomes = _make_outcomes(
        bar_times=["2022-01-03 09:00", "2022-01-03 10:00", "2022-01-03 11:00"],
        r_long=[np.nan, 1.5, -1.0],
        exit_long=["NaT", "2022-01-03 10:30", "2022-01-03 11:30"],
    )
    sig = np.array([1, 1, 1], dtype=np.int8)
    mask = np.array([True, False, True], dtype=bool)
    trades = select_trades(sig, outcomes, mask)
    assert len(trades.r) == 1
    assert trades.r[0] == pytest.approx(-1.0)


def test_stats() -> None:
    s = summarize(_make_trades([1.5, -1.0, -1.0, 1.5]))
    assert isinstance(s, Stats)
    assert s.n == 4
    assert s.pf == pytest.approx(1.5)
    assert s.e == pytest.approx(0.25)
    expected_t = 0.25 / (np.std([1.5, -1.0, -1.0, 1.5], ddof=1) / np.sqrt(4))
    assert s.t == pytest.approx(expected_t)
    assert s.years_positive == 1
    assert s.total_r_without_best_year == pytest.approx(0.0)


def test_dd() -> None:
    s = summarize(_make_trades([-1.0, -1.0]))
    assert s.max_dd == pytest.approx(0.004994, abs=1e-6)


def test_multi_year_stats() -> None:
    trades = _make_trades([2.0, -1.0, 3.0, -0.5], years=[2019, 2020, 2021, 2021])
    s = summarize(trades)
    assert s.years_positive == 2  # 2019 (+2.0), 2021 (+2.5); 2020 (-1.0)
    # Total R = 3.5, best year = 2021 (+2.5) -> without best = 1.0
    assert s.total_r_without_best_year == pytest.approx(1.0)


def test_empty_trades() -> None:
    s = summarize(_make_trades([]))
    assert s.n == 0
    assert s.pf == 0.0
    assert s.e == 0.0
    assert s.t == 0.0
    assert s.years_positive == 0
    assert s.max_dd == 0.0
    assert s.total_r_without_best_year == 0.0
