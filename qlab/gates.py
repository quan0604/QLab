from __future__ import annotations

from pathlib import Path

import yaml

from qlab.metrics import Stats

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
