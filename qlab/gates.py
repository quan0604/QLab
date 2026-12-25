from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from qlab.metrics import Stats, Trades
from qlab.space import Config

_DEFAULT_GATES_PATH = Path(__file__).resolve().parent.parent / "configs" / "gates.yaml"


def load_gates(path: Path | None = None) -> dict:
    gates_path = _DEFAULT_GATES_PATH if path is None else Path(path)
    if not gates_path.is_file():
        raise FileNotFoundError(f"Gates config not found: {gates_path}")
    data = yaml.safe_load(gates_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("gates.yaml must contain a YAML mapping.")
    return data


def gate_v1(
    stats: Stats,
    luck_p95: float,
    cfg: dict | None = None,
) -> tuple[bool, list[str]]:
    gates = load_gates() if cfg is None else cfg
    v1 = gates["v1"] if "v1" in gates else gates

    reasons: list[str] = []
    if stats.n < v1["n"]:
        reasons.append(f"n={stats.n} < {v1['n']}")
    if stats.pf < v1["pf"]:
        reasons.append(f"pf={stats.pf:.4f} < {v1['pf']}")
    if stats.e < v1["e"]:
        reasons.append(f"e={stats.e:.4f} < {v1['e']}")
    if stats.years_positive < v1["years_positive"]:
        reasons.append(
            f"years_positive={stats.years_positive} < {v1['years_positive']}"
        )
    if v1.get("t_gt_luck_p95", True) and not (stats.t > luck_p95):
        reasons.append(f"t={stats.t:.4f} <= luck_p95={luck_p95:.4f}")

    return len(reasons) == 0, reasons


def neighbors(cfg: Config, space: list[Config]) -> list[Config]:
    """Return configs in `space` differing from `cfg` in exactly 1 of 7 blocks."""
    out: list[Config] = []
    for cand in space:
        diffs = (
            (cand.trigger != cfg.trigger)
            + (cand.trend != cfg.trend)
            + (cand.vol != cfg.vol)
            + (cand.session != cfg.session)
            + (cand.tf != cfg.tf)
            + (cand.sl != cfg.sl)
            + (cand.tp != cfg.tp)
        )
        if diffs == 1:
            out.append(cand)
    return out


def daily_r_series(trades: Trades) -> pd.Series:
    """Aggregate total R per UTC calendar day."""
    if len(trades.time) == 0:
        return pd.Series([], dtype=float)
    days = pd.DatetimeIndex(trades.time).tz_convert("UTC").floor("D")
    return pd.Series(trades.r, index=days, dtype=float).groupby(level=0).sum().sort_index()


def dedup_by_correlation(
    candidates: list[tuple[Config, Stats, Trades]],
    threshold: float = 0.7,
    keep: int = 20,
) -> list[tuple[Config, Stats, Trades]]:
    """Sort by t descending; drop candidates with daily-R corr >= threshold to any kept."""
    ordered = sorted(candidates, key=lambda item: item[1].t, reverse=True)
    kept: list[tuple[Config, Stats, Trades]] = []
    kept_series: list[pd.Series] = []

    for item in ordered:
        if len(kept) >= keep:
            break
        _, _, trades = item
        s = daily_r_series(trades)
        is_dup = False
        for prev_s in kept_series:
            aligned = pd.concat([s, prev_s], axis=1).fillna(0.0)
            if len(aligned) < 2:
                continue
            a = aligned.iloc[:, 0].to_numpy(dtype=float)
            b = aligned.iloc[:, 1].to_numpy(dtype=float)
            if a.std() == 0.0 or b.std() == 0.0:
                continue
            corr = float(pd.Series(a).corr(pd.Series(b)))
            if corr >= threshold:
                is_dup = True
                break
        if not is_dup:
            kept.append(item)
            kept_series.append(s)

    return kept


def gate_v2(
    stats: Stats,
    neighbor_e_values: list[float],
    e_cost_mult: float,
    cfg: dict | None = None,
) -> tuple[bool, list[str]]:
    gates = load_gates() if cfg is None else cfg
    v2 = gates["v2"] if "v2" in gates else gates

    reasons: list[str] = []
    if not neighbor_e_values:
        reasons.append(f"neighbor_share=0.0000 < {v2['neighbor_share']} (no neighbors)")
    else:
        share = sum(1 for v in neighbor_e_values if v > 0.0) / len(neighbor_e_values)
        if share < v2["neighbor_share"]:
            reasons.append(f"neighbor_share={share:.4f} < {v2['neighbor_share']}")

    if not (e_cost_mult > 0.0):
        reasons.append(f"e_cost_mult={e_cost_mult:.4f} <= 0.0")

    if not (stats.total_r_without_best_year > v2["total_without_best_year_gt"]):
        reasons.append(
            f"total_r_without_best_year={stats.total_r_without_best_year:.4f} "
            f"<= {v2['total_without_best_year_gt']}"
        )

    return len(reasons) == 0, reasons


def gate_v3(
    stats: Stats,
    cfg: dict | None = None,
) -> tuple[bool, list[str]]:
    gates = load_gates() if cfg is None else cfg
    v3 = gates["v3"] if "v3" in gates else gates

    reasons: list[str] = []
    if stats.pf < v3["pf"]:
        reasons.append(f"pf={stats.pf:.4f} < {v3['pf']}")
    if stats.e < v3["e"]:
        reasons.append(f"e={stats.e:.4f} < {v3['e']}")
    if stats.years_positive < v3["years_positive"]:
        reasons.append(
            f"years_positive={stats.years_positive} < {v3['years_positive']}"
        )
    if stats.max_dd > v3["max_dd"]:
        reasons.append(f"max_dd={stats.max_dd:.4f} > {v3['max_dd']}")

    return len(reasons) == 0, reasons
