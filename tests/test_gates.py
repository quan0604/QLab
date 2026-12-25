from __future__ import annotations

import pytest

from qlab.gates import gate_v1, gate_v3, load_gates
from qlab.metrics import Stats


def _stats(
    n: int = 200,
    pf: float = 1.15,
    e: float = 0.08,
    t: float = 2.5,
    years_positive: int = 3,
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
    assert cfg["v1"]["years_positive"] == 3
    assert cfg["v1"]["t_gt_luck_p95"] is True
    assert cfg["v3"]["pf"] == 1.20
    assert cfg["v3"]["max_dd"] == 0.15


def test_gate_v1_exact_boundaries() -> None:
    luck_p95 = 2.0

    # All exact pass thresholds with t strictly > luck_p95
    ok, reasons = gate_v1(_stats(n=200, pf=1.15, e=0.08, t=2.0001, years_positive=3), luck_p95)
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

    # years_positive = 2 fails
    ok, reasons = gate_v1(_stats(years_positive=2, t=2.5), luck_p95)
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
