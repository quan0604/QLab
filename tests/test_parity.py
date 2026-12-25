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
        entry_time=times,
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


def test_run_v1_v2_v3_reject_zero_costs(tmp_path: Path) -> None:
    import json

    from qlab.run import run_v1, run_v2, run_v3

    (tmp_path / "data").mkdir()
    (tmp_path / "configs").mkdir()
    times = pd.date_range("2022-01-03 00:00", periods=40, freq="h", tz="UTC")
    df = pd.DataFrame(
        {
            "time": times,
            "open": 2000.0,
            "high": 2001.0,
            "low": 1999.0,
            "close": 2000.5,
            "tick_volume": 100,
        }
    )
    df.to_parquet(tmp_path / "data" / "m1.parquet", index=False)
    (tmp_path / "configs" / "costs.yaml").write_text(
        "spread_by_hour:\n"
        + "".join("  - 0.0\n" for _ in range(24))
        + "commission_per_oz: 0.0\nslip_r: 0.02\nmult: 1.0\n",
        encoding="utf-8",
    )
    repo_root = Path(__file__).resolve().parent.parent
    for name in ("gates.yaml", "space.yaml"):
        (tmp_path / "configs" / name).write_text(
            (repo_root / "configs" / name).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    unlock = tmp_path / "unlock.json"
    unlock.write_text(
        json.dumps({"ids": ["donchian|none|none|both|M15|1.5|1.5"], "commit": "abc123"}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="(?i)zero|placeholder"):
        run_v1(tmp_path, n_perm=1)
    with pytest.raises(ValueError, match="(?i)zero|placeholder"):
        run_v2(tmp_path, n_perm=1)
    with pytest.raises(ValueError, match="(?i)zero|placeholder"):
        run_v3(tmp_path, unlock=unlock, verify_git=False)


def test_session_filter_uses_entry_time_summer() -> None:
    from qlab.sessions import in_session

    # 2022-07-05 (BST = UTC+1, EDT = UTC-4):
    # London = [07:00, 13:30) UTC; NY = [13:30, 17:00) UTC
    # M15 bar 06:45 enters at 07:00 -> IN london & both
    # M15 bar 13:15 enters at 13:30 -> OUT of london, IN newyork & both
    # M15 bar 16:45 enters at 17:00 -> OUT of newyork & both
    entry_times = pd.DatetimeIndex(
        [
            pd.Timestamp("2022-07-05 07:00", tz="UTC"),
            pd.Timestamp("2022-07-05 13:30", tz="UTC"),
            pd.Timestamp("2022-07-05 17:00", tz="UTC"),
        ]
    )
    assert np.array_equal(in_session(entry_times, "london"), np.array([True, False, False]))
    assert np.array_equal(in_session(entry_times, "newyork"), np.array([False, True, False]))
    assert np.array_equal(in_session(entry_times, "both"), np.array([True, True, False]))


def _setup_minimal_project(root: Path, start: str = "2022-01-03 00:00", periods: int = 80) -> None:
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "configs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "reports").mkdir(parents=True, exist_ok=True)
    times = pd.date_range(start, periods=periods, freq="15min", tz="UTC")
    close = np.linspace(2000.0, 2020.0, periods)
    df = pd.DataFrame(
        {
            "time": times,
            "open": close - 0.1,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "tick_volume": np.full(periods, 100.0),
        }
    )
    df.to_parquet(root / "data" / "m1.parquet", index=False)
    (root / "configs" / "costs.yaml").write_text(
        "spread_by_hour:\n"
        + "".join("  - 0.25\n" for _ in range(24))
        + "commission_per_oz: 0.05\nslip_r: 0.02\nmult: 1.0\n",
        encoding="utf-8",
    )
    repo_root = Path(__file__).resolve().parent.parent
    for name in ("gates.yaml", "space.yaml"):
        (root / "configs" / name).write_text(
            (repo_root / "configs" / name).read_text(encoding="utf-8"),
            encoding="utf-8",
        )


def test_v1_v2_v3_write_reports(tmp_path: Path) -> None:
    import json

    from qlab.run import run_v1, run_v2, run_v3

    _setup_minimal_project(tmp_path, start="2023-01-03 00:00", periods=100)
    # Also add a Discovery bar block so run_v1/v2 have data
    disc_times = pd.date_range("2022-01-03 00:00", periods=100, freq="15min", tz="UTC")
    disc_df = pd.DataFrame(
        {
            "time": disc_times,
            "open": 1900.0,
            "high": 1901.0,
            "low": 1899.0,
            "close": 1900.5,
            "tick_volume": 100.0,
        }
    )
    val_df = pd.read_parquet(tmp_path / "data" / "m1.parquet")
    pd.concat([disc_df, val_df], ignore_index=True).to_parquet(
        tmp_path / "data" / "m1.parquet", index=False
    )

    v1_out = tmp_path / "docs" / "reports" / "V1.md"
    run_v1(tmp_path, n_perm=1, seed=0, report_out=v1_out)
    v1_text = v1_out.read_text(encoding="utf-8")
    assert "donchian|none|none|both|M15|1.5|1.5" in v1_text
    assert "p95_max_t" in v1_text

    v2_out = tmp_path / "docs" / "reports" / "V2.md"
    run_v2(tmp_path, n_perm=1, seed=0, report_out=v2_out)
    v2_text = v2_out.read_text(encoding="utf-8")
    assert "Tỷ lệ hàng xóm" in v2_text

    unlock = tmp_path / "unlock.json"
    unlock.write_text(
        json.dumps({"ids": ["donchian|none|none|both|M15|1.5|1.5"], "commit": "abc123"}),
        encoding="utf-8",
    )
    v3_out = tmp_path / "docs" / "reports" / "V3.md"
    run_v3(tmp_path, unlock=unlock, report_out=v3_out, verify_git=False)
    v3_text = v3_out.read_text(encoding="utf-8")
    assert "donchian|none|none|both|M15|1.5|1.5" in v3_text
    assert ("ĐI" in v3_text) or ("DỪNG" in v3_text)
    assert "Chờ chạy thật" not in v3_text


def test_v3_blocks_rerun_and_uncommitted_unlock(tmp_path: Path) -> None:
    import json

    from qlab.data import LockedSplit
    from qlab.run import run_v3

    _setup_minimal_project(tmp_path, start="2023-01-03 00:00", periods=40)
    unlock = tmp_path / "unlock.json"
    unlock.write_text(
        json.dumps({"ids": ["donchian|none|none|both|M15|1.5|1.5"], "commit": "deadbeef"}),
        encoding="utf-8",
    )
    v3_out = tmp_path / "docs" / "reports" / "V3.md"

    # Uncommitted unlock must raise LockedSplit when verify_git=True
    with pytest.raises(LockedSplit):
        run_v3(tmp_path, unlock=unlock, report_out=v3_out, verify_git=True)

    # First run with verify_git=False succeeds and writes V3.md
    run_v3(tmp_path, unlock=unlock, report_out=v3_out, verify_git=False)
    assert v3_out.is_file()

    # Second run must raise LockedSplit (already executed)
    with pytest.raises(LockedSplit, match="(?i)already"):
        run_v3(tmp_path, unlock=unlock, report_out=v3_out, verify_git=False)


def test_v0_simulate_trades_with_prices_and_diff(tmp_path: Path) -> None:
    from qlab.costs import Costs
    from qlab.run import simulate_trades_with_prices

    # Build enough M15 bars in London/NY session with a clean Donchian breakout
    times = pd.date_range("2022-10-03 04:00", periods=40, freq="15min", tz="UTC")
    highs = np.full(40, 1701.0)
    lows = np.full(40, 1699.0)
    opens = np.full(40, 1700.0)
    closes = np.full(40, 1700.0)
    # Bar 22 (09:30 UTC, inside London session) breaks above 1701.0
    closes[22] = 1705.0
    highs[22] = 1706.0
    opens[23] = 1705.0
    highs[23] = 1706.0
    lows[23] = 1704.0
    closes[23] = 1705.0

    m1 = pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "tick_volume": np.full(40, 100.0),
        }
    )
    costs = Costs(spread_by_hour=tuple([0.30] * 24), commission_per_oz=0.05, slip_r=0.02, mult=1.0)
    py_trades, py_prices = simulate_trades_with_prices(
        m1, tf="M15", k_sl=1.5, m_tp=1.5, costs=costs, session="both"
    )
    assert len(py_trades.time) >= 1
    assert list(py_prices.columns) == ["entry", "sl", "tp", "exit"]
    assert len(py_prices) == len(py_trades.time)

    # Write EA CSV intentionally offset by +0.40 on SL -> max_price_diff >= 0.40
    ea_csv = _write_ea_csv(
        tmp_path / "ea_v0.csv",
        py_trades.time,
        ["BUY" if d > 0 else "SELL" for d in py_trades.direction],
        entries=list(py_prices["entry"]),
        sls=[float(v) + 0.40 for v in py_prices["sl"]],
        tps=list(py_prices["tp"]),
        exits=list(py_prices["exit"]),
    )
    res = compare(py_trades, ea_csv, py_prices=py_prices)
    assert res.match_rate == 1.0
    assert res.max_price_diff == pytest.approx(0.40)


def test_v3_one_shot_lock_ignores_report_out(tmp_path: Path) -> None:
    import json

    from qlab.data import LockedSplit
    from qlab.run import run_v3

    _setup_minimal_project(tmp_path, start="2023-01-03 00:00", periods=40)
    unlock = tmp_path / "unlock.json"
    unlock.write_text(
        json.dumps({"ids": ["donchian|none|none|both|M15|1.5|1.5"], "commit": "abc123"}),
        encoding="utf-8",
    )
    first_report = tmp_path / "alt_v3_first.md"
    second_report = tmp_path / "alt_v3_second.md"

    run_v3(tmp_path, unlock=unlock, report_out=first_report, verify_git=False)
    assert first_report.is_file()

    # Passing a different --report-out must NOT bypass the one-shot V3 lock
    with pytest.raises(LockedSplit, match="(?i)already"):
        run_v3(tmp_path, unlock=unlock, report_out=second_report, verify_git=False)


def test_v0_pass_requires_price_diff_and_writes_report_with_random_check(tmp_path: Path) -> None:
    from qlab.costs import Costs
    from qlab.run import main as run_main, simulate_trades_with_prices

    _setup_minimal_project(tmp_path, start="2022-10-03 04:00", periods=40)
    m1_csv = tmp_path / "broker_m1.csv"
    times = pd.date_range("2022-10-03 04:00", periods=40, freq="15min", tz="UTC")
    opens = np.full(40, 1700.0)
    highs = np.full(40, 1701.0)
    lows = np.full(40, 1699.0)
    closes = np.full(40, 1700.0)
    closes[22] = 1705.0
    highs[22] = 1706.0
    opens[23] = 1705.0
    highs[23] = 1706.0
    lows[23] = 1704.0
    closes[23] = 1705.0
    m1_df = pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "tick_volume": np.full(40, 100.0),
        }
    )
    m1_df.to_csv(m1_csv, index=False)

    costs = Costs(spread_by_hour=tuple([0.25] * 24), commission_per_oz=0.05, slip_r=0.02, mult=1.0)
    py_trades, py_prices = simulate_trades_with_prices(
        m1_df, tf="M15", k_sl=1.5, m_tp=1.5, costs=costs, session="both"
    )
    assert len(py_trades.time) >= 1

    # EA SL offset by +0.50 > 1 spread (0.25) -> match_rate == 1.0 but V0 MUST FAIL
    ea_csv = _write_ea_csv(
        tmp_path / "ea_bad_price.csv",
        py_trades.time,
        ["BUY" if d > 0 else "SELL" for d in py_trades.direction],
        entries=list(py_prices["entry"]),
        sls=[float(v) + 0.50 for v in py_prices["sl"]],
        tps=list(py_prices["tp"]),
        exits=list(py_prices["exit"]),
    )
    v0_report = tmp_path / "docs" / "reports" / "V0.md"
    rc = run_main(
        [
            "v0",
            "--root",
            str(tmp_path),
            "--m1-csv",
            str(m1_csv),
            "--ea-csv",
            str(ea_csv),
            "--report-out",
            str(v0_report),
        ]
    )
    assert rc == 1
    assert v0_report.is_file()
    txt = v0_report.read_text(encoding="utf-8")
    assert "FAIL" in txt
    assert "random_entry_check" in txt
    assert "match_rate" in txt
    assert "max_price_diff" in txt


def test_require_nonzero_costs_rejects_zero_spread_and_raw_zero_commission() -> None:
    from qlab.costs import Costs, require_nonzero_costs

    zero_spread = Costs(
        spread_by_hour=(0.0,) * 24,
        commission_per_oz=0.07,
        account_type="raw_spread",
    )
    with pytest.raises(ValueError, match="(?i)spread"):
        require_nonzero_costs(zero_spread)

    zero_raw_comm = Costs(
        spread_by_hour=(0.25,) * 24,
        commission_per_oz=0.0,
        account_type="raw_spread",
    )
    with pytest.raises(ValueError, match="(?i)commission"):
        require_nonzero_costs(zero_raw_comm)

    valid_raw = Costs(
        spread_by_hour=(0.25,) * 24,
        commission_per_oz=0.07,
        account_type="raw_spread",
    )
    require_nonzero_costs(valid_raw)


def test_v0_uses_select_trades_exact_match() -> None:
    from qlab.costs import Costs
    from qlab.engine import build_outcomes
    from qlab.metrics import select_trades
    from qlab.run import simulate_trades_with_prices
    from qlab.sessions import in_session
    from qlab.signals import Context, trigger

    times = pd.date_range("2022-10-03 04:00", periods=60, freq="15min", tz="UTC")
    rng = np.random.default_rng(7)
    close = 1700.0 + np.cumsum(rng.normal(0.0, 2.0, size=60))
    m1 = pd.DataFrame(
        {
            "time": times,
            "open": close - 0.2,
            "high": close + 1.5,
            "low": close - 1.5,
            "close": close,
            "tick_volume": np.full(60, 100.0),
        }
    )
    costs = Costs(spread_by_hour=tuple([0.30] * 24), commission_per_oz=0.07, slip_r=0.02, mult=1.0)
    ctx = Context.build(m1, "M15")
    raw = trigger("donchian", ctx)
    out = build_outcomes(m1, "M15", 1.5, 1.5, costs)
    valid_et = np.asarray(out.entry_time.notna(), dtype=bool)
    mask = np.zeros(len(out.entry_time), dtype=bool)
    if np.any(valid_et):
        mask[valid_et] = in_session(out.entry_time[valid_et], "both")

    expected = select_trades(raw, out, mask, max_per_day=2)
    actual, prices = simulate_trades_with_prices(
        m1, tf="M15", k_sl=1.5, m_tp=1.5, costs=costs, session="both"
    )
    assert list(actual.time) == list(expected.time)
    assert np.array_equal(actual.direction, expected.direction)
    assert np.allclose(actual.r, expected.r, equal_nan=True)
    assert len(prices) == len(expected.time)


def test_tick_inventory_imports_cleanly() -> None:
    import importlib
    import sys

    tools_dir = str(Path(__file__).resolve().parent.parent / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    mod = importlib.import_module("tick_inventory")
    assert hasattr(mod, "InvalidData")
    assert hasattr(mod, "parse_time_ms")
