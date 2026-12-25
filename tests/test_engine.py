from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from qlab.costs import Costs, load_costs
from qlab.engine import Outcomes, build_outcomes


def _build_scenario(
    entry_open: float = 2000.00,
    entry_high: float = 2000.50,
    entry_low: float = 1999.50,
    entry_close: float = 2000.00,
    extra_bars: list[tuple[str, float, float, float, float]] | None = None,
    day_end_hour: int = 21,
) -> pd.DataFrame:
    """Create 15 H1 warmup bars (constant range=4.0, so ATR14=4.0 on bar index 14)
    followed by test M1 bars starting at 2022-01-04 10:00 UTC.
    """
    rows = []
    # Warmup: 2022-01-03 19:00 .. 2022-01-04 09:59 UTC (15 H1 bars, each bar range = 4.0)
    warmup_start = pd.Timestamp("2022-01-03 19:00", tz="UTC")
    for h in range(15):
        t = warmup_start + pd.Timedelta(hours=h)
        rows.append((t, 2000.0, 2002.0, 1998.0, 2000.0, 100))

    # Entry bar at 2022-01-04 10:00 UTC (first M1 of H1 bar index 15)
    t_entry = pd.Timestamp("2022-01-04 10:00", tz="UTC")
    rows.append((t_entry, entry_open, entry_high, entry_low, entry_close, 100))

    if extra_bars:
        for t_str, o, h, l, c in extra_bars:
            rows.append((pd.Timestamp(t_str, tz="UTC"), o, h, l, c, 100))

    # Optional quiet bar at day_end_hour:00 UTC to test time exits / early close
    if day_end_hour is not None:
        t_end = pd.Timestamp(f"2022-01-04 {day_end_hour:02d}:00", tz="UTC")
        if all(r[0] != t_end for r in rows):
            rows.append((t_end, 2000.0, 2000.5, 1999.5, 2000.0, 100))

    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume"])
    return df.sort_values("time").reset_index(drop=True)


def _costs(spread: float = 0.30, comm: float = 0.0, mult: float = 1.0) -> Costs:
    return Costs(
        spread_by_hour=tuple([spread] * 24),
        commission_per_oz=comm,
        slip_r=0.02,
        mult=mult,
    )


def _signal_bar_idx(outcomes: Outcomes) -> int:
    # Signal bar is 2022-01-04 09:00 UTC (bar index 14); entry is at 10:00 UTC
    target = pd.Timestamp("2022-01-04 09:00", tz="UTC")
    matches = np.where(outcomes.bar_time == target)[0]
    assert len(matches) == 1
    return int(matches[0])


def test_sl_and_tp_same_minute_is_loss() -> None:
    # Long entry 2000.30, SL 1994.30, TP 2009.30; same minute hits both -> SL (-1.04R)
    m1 = _build_scenario(entry_open=2000.00, entry_low=1994.00, entry_high=2010.00)
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert out.r_long[idx] == pytest.approx(-1.04)
    assert out.exit_long[idx] == pd.Timestamp("2022-01-04 10:00", tz="UTC")


def test_tp_only() -> None:
    # Long entry 2000.30, TP 2009.30; hits TP only -> +1.50 - 0.02 = +1.48R
    m1 = _build_scenario(entry_open=2000.00, entry_low=1999.00, entry_high=2010.00)
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert out.r_long[idx] == pytest.approx(1.48)
    assert out.exit_long[idx] == pd.Timestamp("2022-01-04 10:00", tz="UTC")


def test_gap_through_sl_fills_at_open() -> None:
    # Next minute opens at 1991.30 (< SL 1994.30): (1991.30 - 2000.30)/6 - 0.04 = -1.54R
    m1 = _build_scenario(
        entry_open=2000.00,
        entry_low=1999.50,
        entry_high=2000.50,
        extra_bars=[("2022-01-04 10:01", 1991.30, 1992.00, 1991.00, 1991.50)],
    )
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert out.r_long[idx] == pytest.approx(-1.54)
    assert out.exit_long[idx] == pd.Timestamp("2022-01-04 10:01", tz="UTC")


def test_exit_2000_utc() -> None:
    m1 = _build_scenario(
        entry_open=2000.00,
        entry_low=1999.50,
        entry_high=2000.50,
        extra_bars=[("2022-01-04 20:00", 2003.30, 2004.00, 2003.00, 2003.50)],
        day_end_hour=21,
    )
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert out.exit_long[idx] == pd.Timestamp("2022-01-04 20:00", tz="UTC")
    # (2003.30 - 2000.30)/6 - 0.04 = 0.50 - 0.04 = 0.46
    assert out.r_long[idx] == pytest.approx(0.46)


def test_early_close_exits_same_day() -> None:
    last_time = pd.Timestamp("2022-01-04 17:45", tz="UTC")
    m1 = _build_scenario(
        entry_open=2000.00,
        entry_low=1999.50,
        entry_high=2000.50,
        extra_bars=[("2022-01-04 17:45", 2001.00, 2001.50, 2000.50, 2001.20)],
        day_end_hour=None,
    )
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert out.exit_long[idx] == last_time
    # Exits at close of last M1 bar (2001.20): (2001.20 - 2000.30)/6 - 0.04 = 0.11
    assert out.r_long[idx] == pytest.approx(0.11)


def test_gap_while_open_uses_real_price() -> None:
    # Big data gap from 10:00 until 15:00 where bar opens at 1990.00 (beyond SL 1994.30)
    m1 = _build_scenario(
        entry_open=2000.00,
        entry_low=1999.50,
        entry_high=2000.50,
        extra_bars=[("2022-01-04 15:00", 1990.00, 1991.00, 1989.00, 1990.50)],
        day_end_hour=None,
    )
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    sl_dist = 6.0
    entry = 2000.30
    implied_exit_price = (out.r_long[idx] + 0.04) * sl_dist + entry
    real_prices = m1[["open", "close"]].to_numpy().ravel()
    assert any(np.isclose(implied_exit_price, p) for p in real_prices)
    assert out.exit_long[idx] == pd.Timestamp("2022-01-04 15:00", tz="UTC")


def test_short_symmetric_tp_and_sl() -> None:
    # Short entry = 2000.00, sp = 0.30, SL = 2006.00 (check high + 0.30 >= 2006.00),
    # TP = 1991.00 (check low + 0.30 <= 1991.00 -> low <= 1990.70)
    m1_tp = _build_scenario(entry_open=2000.00, entry_low=1990.70, entry_high=2001.00)
    out_tp = build_outcomes(m1_tp, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx_tp = _signal_bar_idx(out_tp)
    assert out_tp.r_short[idx_tp] == pytest.approx(1.48)

    m1_both = _build_scenario(entry_open=2000.00, entry_low=1990.00, entry_high=2005.70)
    out_both = build_outcomes(m1_both, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx_both = _signal_bar_idx(out_both)
    assert out_both.r_short[idx_both] == pytest.approx(-1.04)


def test_commission_and_cost_mult_1_5() -> None:
    # comm = 0.12 $/oz, mult = 1.5 -> comm_eff = 0.18, sl_dist = 6 -> comm_r = 0.03
    # slip_eff = 0.02 * 1.5 = 0.03 (1x on TP limit)
    # TP only: +1.50 - 0.03 - 0.03 = +1.44R
    m1 = _build_scenario(entry_open=2000.00, entry_low=1999.00, entry_high=2010.00)
    costs = _costs(spread=0.30, comm=0.12, mult=1.5)
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=costs)
    idx = _signal_bar_idx(out)
    assert out.r_long[idx] == pytest.approx(1.44)


def test_load_costs_yaml() -> None:
    cfg_path = Path(__file__).resolve().parent.parent / "configs" / "costs.yaml"
    costs = load_costs(cfg_path)
    assert isinstance(costs, Costs)
    assert len(costs.spread_by_hour) == 24
    assert all(v >= 0 for v in costs.spread_by_hour)
    assert costs.commission_per_oz >= 0
    assert costs.slip_r == pytest.approx(0.02)
    assert costs.mult == pytest.approx(1.0)


def test_entry_time_matches_first_m1_of_next_bar() -> None:
    m1 = _build_scenario(entry_open=2000.00, entry_low=1999.00, entry_high=2010.00)
    out = build_outcomes(m1, "H1", k_sl=1.5, m_tp=1.5, costs=_costs())
    idx = _signal_bar_idx(out)
    assert hasattr(out, "entry_time")
    assert out.bar_time[idx] == pd.Timestamp("2022-01-04 09:00", tz="UTC")
    assert out.entry_time[idx] == pd.Timestamp("2022-01-04 10:00", tz="UTC")
    # Warmup bars without valid outcome must have NaT entry_time
    assert pd.isna(out.entry_time[0])


def test_entry_at_or_after_2000_utc_is_skipped() -> None:
    times = pd.date_range("2022-01-03 16:00", "2022-01-03 21:00", freq="1min", tz="UTC")
    n = len(times)
    m1 = pd.DataFrame(
        {
            "time": times,
            "open": [2000.0] * n,
            "high": [2002.0] * n,
            "low": [1998.0] * n,
            "close": [2000.0] * n,
            "tick_volume": [10] * n,
        }
    )
    costs = Costs(spread_by_hour=(0.30,) * 24, commission_per_oz=0.0, slip_r=0.02)
    out = build_outcomes(m1, "M15", k_sl=1.5, m_tp=1.5, costs=costs)
    late_mask = out.bar_time >= pd.Timestamp("2022-01-03 19:45", tz="UTC")
    assert late_mask.any()
    assert pd.isna(out.r_long[late_mask]).all()
    assert pd.isna(out.r_short[late_mask]).all()
    assert out.exit_long[late_mask].isna().all()
    assert out.exit_short[late_mask].isna().all()
