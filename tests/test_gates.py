from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.gates import (
    daily_r_series,
    dedup_by_correlation,
    gate_v1,
    gate_v2,
    gate_v3,
    load_gates,
    neighbors,
)
from qlab.metrics import Stats, Trades
from qlab.space import Config, all_configs


def _stats(
    n: int = 200,
    pf: float = 1.15,
    e: float = 0.08,
    t: float = 2.5,
    years_positive: int = 2,
    max_dd: float = 0.10,
    total_r_without_best_year: float = 5.0,
) -> Stats:
    return Stats(
        n=n,
        pf=pf,
        e=e,
        t=t,
        years_positive=years_positive,
        max_dd=max_dd,
        total_r_without_best_year=total_r_without_best_year,
    )


def test_load_gates_matches_yaml() -> None:
    cfg = load_gates()
    assert cfg["v1"]["n"] == 200
    assert cfg["v1"]["pf"] == 1.15
    assert cfg["v1"]["e"] == 0.08
    assert cfg["v1"]["years_positive"] == 2
    assert cfg["v1"]["t_gt_luck_p95"] is True
    assert cfg["v3"]["pf"] == 1.20
    assert cfg["v3"]["max_dd"] == 0.15


def test_gate_v1_exact_boundaries() -> None:
    luck_p95 = 2.0

    # All exact pass thresholds with t strictly > luck_p95
    ok, reasons = gate_v1(_stats(n=200, pf=1.15, e=0.08, t=2.0001, years_positive=2), luck_p95)
    assert ok is True
    assert reasons == []

    # n = 199 fails
    ok, reasons = gate_v1(_stats(n=199, t=2.5), luck_p95)
    assert ok is False
    assert any("n" in r for r in reasons)

    # pf = 1.1499 fails
    ok, reasons = gate_v1(_stats(pf=1.1499, t=2.5), luck_p95)
    assert ok is False
    assert any("pf" in r for r in reasons)

    # e < 0.08 fails
    ok, reasons = gate_v1(_stats(e=0.0799, t=2.5), luck_p95)
    assert ok is False
    assert any("e" in r for r in reasons)

    # years_positive = 1 fails (v1 requires >= 2 of 3 years)
    ok, reasons = gate_v1(_stats(years_positive=1, t=2.5), luck_p95)
    assert ok is False
    assert any("years_positive" in r for r in reasons)

    # t == luck_p95 STRICTLY fails
    ok, reasons = gate_v1(_stats(t=luck_p95), luck_p95)
    assert ok is False
    assert any("t" in r for r in reasons)


def test_gate_v1_collects_all_failure_reasons() -> None:
    ok, reasons = gate_v1(_stats(n=50, pf=0.9, e=-0.1, t=0.5, years_positive=1), luck_p95=2.0)
    assert ok is False
    assert len(reasons) == 5


def test_gate_v3_exact_boundaries() -> None:
    ok, reasons = gate_v3(_stats(pf=1.20, e=0.08, years_positive=2, max_dd=0.15))
    assert ok is True
    assert reasons == []

    assert gate_v3(_stats(pf=1.1999, e=0.08, years_positive=2, max_dd=0.15))[0] is False
    assert gate_v3(_stats(pf=1.20, e=0.0799, years_positive=2, max_dd=0.15))[0] is False
    assert gate_v3(_stats(pf=1.20, e=0.08, years_positive=1, max_dd=0.15))[0] is False
    assert gate_v3(_stats(pf=1.20, e=0.08, years_positive=2, max_dd=0.1501))[0] is False


def test_neighbors_differ_by_exactly_one_block() -> None:
    space = all_configs()
    target = next(c for c in space if c.id == "donchian|none|none|both|M15|1.5|1.5")
    nbrs = neighbors(target, space)

    assert len(nbrs) > 0
    assert target not in nbrs
    for c in nbrs:
        diffs = sum(
            [
                c.trigger != target.trigger,
                c.trend != target.trend,
                c.vol != target.vol,
                c.session != target.session,
                c.tf != target.tf,
                c.sl != target.sl,
                c.tp != target.tp,
            ]
        )
        assert diffs == 1

    # Excluded configs must not appear as neighbors of nyorb|none|none|newyork|M15|1.5|1.5
    nyorb_cfg = next(c for c in space if c.id == "nyorb|none|none|newyork|M15|1.5|1.5")
    nyorb_nbrs = neighbors(nyorb_cfg, space)
    assert all(not (c.trigger == "nyorb" and c.session in {"london", "both"}) for c in nyorb_nbrs)


def test_corr_group_keeps_higher_t() -> None:
    days = pd.date_range("2022-01-01", periods=30, freq="D", tz="UTC")
    rng = np.random.default_rng(1)
    r_base = rng.normal(0.1, 1.0, size=30)
    # Nearly identical daily R -> correlation > 0.95 (>= 0.7)
    r_dup = r_base * 1.05 + 0.01
    # Uncorrelated series
    r_ind = rng.normal(0.1, 1.0, size=30)

    def _tr(rv: np.ndarray) -> Trades:
        return Trades(time=days, direction=np.ones(len(rv), dtype=np.int8), r=rv)

    c1 = Config("donchian", "none", "none", "both", "M15", 1.5, 1.5)
    c2 = Config("donchian", "ema_h1", "none", "both", "M15", 1.5, 1.5)
    c3 = Config("rsi", "none", "none", "london", "H1", 2.5, 2.5)

    cands = [
        (c1, _stats(t=2.5), _tr(r_base)),
        (c2, _stats(t=3.5), _tr(r_dup)),  # higher t, same group as c1
        (c3, _stats(t=2.8), _tr(r_ind)),
    ]
    kept = dedup_by_correlation(cands, threshold=0.7, keep=20)
    kept_ids = [c.id for c, _, _ in kept]
    assert kept_ids == [c2.id, c3.id]

    # Verify daily_r_series sums same UTC day
    same_day = pd.DatetimeIndex(
        [pd.Timestamp("2022-01-03 09:00", tz="UTC"), pd.Timestamp("2022-01-03 15:00", tz="UTC")]
    )
    dr = daily_r_series(
        Trades(time=same_day, direction=np.ones(2, dtype=np.int8), r=np.array([1.0, -0.4]))
    )
    assert len(dr) == 1
    assert dr.iloc[0] == pytest.approx(0.6)


def test_gate_v2_boundaries() -> None:
    # 7 of 10 positive (0.70) passes
    ok, reasons = gate_v2(_stats(total_r_without_best_year=0.01), [1.0] * 7 + [-1.0] * 3, e_cost_mult=0.01)
    assert ok is True
    assert reasons == []

    # 69 of 100 positive (0.69) fails
    ok, reasons = gate_v2(_stats(total_r_without_best_year=1.0), [1.0] * 69 + [-1.0] * 31, e_cost_mult=0.05)
    assert ok is False
    assert any("neighbor" in r for r in reasons)

    # Empty neighbors list fails
    ok, _ = gate_v2(_stats(total_r_without_best_year=1.0), [], e_cost_mult=0.05)
    assert ok is False

    # e_cost_mult <= 0 fails
    ok, reasons = gate_v2(_stats(total_r_without_best_year=1.0), [1.0] * 10, e_cost_mult=0.0)
    assert ok is False
    assert any("cost" in r for r in reasons)

    # total_r_without_best_year <= 0 fails
    ok, reasons = gate_v2(_stats(total_r_without_best_year=0.0), [1.0] * 10, e_cost_mult=0.05)
    assert ok is False
    assert any("best_year" in r for r in reasons)
