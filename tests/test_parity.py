from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from qlab.engine import Outcomes
from qlab.metrics import Trades
from qlab.run import Parity, compare, random_entry_check


def _make_trades(n: int = 20, direction: int = 1) -> Trades:
    times = pd.date_range("2022-10-03 10:00", periods=n, freq="h", tz="UTC")
    return Trades(
        time=times,
        direction=np.full(n, direction, dtype=np.int8),
        r=np.full(n, 0.5, dtype=np.float64),
    )


def _write_ea_csv(
    path: Path,
    times: pd.DatetimeIndex,
    directions: list[str],
    entries: list[float] | None = None,
    sls: list[float] | None = None,
    tps: list[float] | None = None,
    exits: list[float] | None = None,
) -> Path:
    n = len(times)
    if entries is None:
        entries = [1700.0 + i for i in range(n)]
    if sls is None:
        sls = [e - 5.0 for e in entries]
    if tps is None:
        tps = [e + 7.5 for e in entries]
    if exits is None:
        exits = [e + 7.5 for e in entries]
    exit_times = times + pd.Timedelta(minutes=30)

    df = pd.DataFrame(
        {
            "entry_time_utc": times.strftime("%Y-%m-%d %H:%M:%S"),
            "direction": directions,
            "entry": entries,
            "sl": sls,
            "tp": tps,
            "exit_time_utc": exit_times.strftime("%Y-%m-%d %H:%M:%S"),
            "exit": exits,
        }
    )
    df.to_csv(path, index=False)
    return path


def test_identical_trades_match_rate_1(tmp_path: Path) -> None:
    trades = _make_trades(10, direction=1)
    ea_csv = _write_ea_csv(tmp_path / "ea.csv", trades.time, ["BUY"] * 10)
    res = compare(trades, ea_csv)
    assert isinstance(res, Parity)
    assert res.match_rate == 1.0
    assert res.max_price_diff == 0.0

    # Also verify max_price_diff calculation when py_prices is provided
    py_prices = pd.DataFrame(
        {
            "entry": [1700.0 + i for i in range(10)],
            "sl": [1695.0 + i for i in range(10)],
            "tp": [1707.5 + i for i in range(10)],
            "exit": [1707.5 + i for i in range(10)],
        }
    )
    py_prices.loc[3, "sl"] += 0.25
    res_p = compare(trades, ea_csv, py_prices=py_prices)
    assert res_p.match_rate == 1.0
    assert res_p.max_price_diff == pytest.approx(0.25)


def test_missing_1_of_20(tmp_path: Path) -> None:
    trades = _make_trades(20, direction=1)
    ea_csv = _write_ea_csv(tmp_path / "ea_19.csv", trades.time[:19], ["1"] * 19)
    res = compare(trades, ea_csv)
    assert res.match_rate == pytest.approx(0.95)


def test_wrong_direction_not_matched(tmp_path: Path) -> None:
    trades = _make_trades(5, direction=1)
    ea_csv = _write_ea_csv(tmp_path / "ea_sell.csv", trades.time, ["SELL"] * 5)
    res = compare(trades, ea_csv)
    assert res.match_rate == 0.0


def test_both_empty_returns_1(tmp_path: Path) -> None:
    empty = Trades(
        time=pd.DatetimeIndex([], tz="UTC"),
        direction=np.array([], dtype=np.int8),
        r=np.array([], dtype=np.float64),
    )
    ea_csv = _write_ea_csv(tmp_path / "empty.csv", pd.DatetimeIndex([], tz="UTC"), [])
    res = compare(empty, ea_csv)
    assert res.match_rate == 1.0
    assert res.max_price_diff == 0.0


def test_random_entry_check_sanity() -> None:
    n = 2000
    rng = np.random.default_rng(123)
    avg_cost_r = 0.08
    # Symmetric outcomes centered exactly at -avg_cost_r
    noise = rng.choice([-1.0, 1.0], size=n)
    r_long = noise - avg_cost_r
    r_short = -noise - avg_cost_r
    times = pd.date_range("2020-01-02", periods=n, freq="h", tz="UTC")
    outcomes = Outcomes(
        bar_time=times,
        r_long=r_long,
        r_short=r_short,
        exit_long=times + pd.Timedelta(minutes=30),
        exit_short=times + pd.Timedelta(minutes=30),
    )
    r1 = random_entry_check(outcomes, avg_cost_r=avg_cost_r, n_trades=10_000, seed=0)
    r2 = random_entry_check(outcomes, avg_cost_r=avg_cost_r, n_trades=10_000, seed=0)
    assert r1 == r2
    assert r1["expected_neg_cost"] == pytest.approx(-avg_cost_r)
    assert r1["within_3se"] is True
    assert r1["se_r"] > 0.0
