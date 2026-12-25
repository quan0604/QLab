from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Costs:
    spread_by_hour: tuple[float, ...]
    commission_per_oz: float
    slip_r: float = 0.02
    mult: float = 1.0
    account_type: str = "raw_spread"

    def __post_init__(self) -> None:
        if len(self.spread_by_hour) != 24:
            raise ValueError(
                f"spread_by_hour must have exactly 24 entries, got {len(self.spread_by_hour)}."
            )
        if any(v < 0.0 for v in self.spread_by_hour):
            raise ValueError("spread_by_hour entries must be non-negative.")
        if self.commission_per_oz < 0.0:
            raise ValueError("commission_per_oz must be non-negative.")
        if self.slip_r < 0.0:
            raise ValueError("slip_r must be non-negative.")
        if self.mult < 0.0:
            raise ValueError("mult must be non-negative.")


def load_costs(path: Path) -> Costs:
    cfg_path = Path(path)
    if not cfg_path.is_file():
        raise FileNotFoundError(f"Costs config not found: {cfg_path}")

    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("costs.yaml must contain a YAML mapping.")

    spread_raw = data.get("spread_by_hour")
    if not isinstance(spread_raw, (list, tuple)) or len(spread_raw) != 24:
        raise ValueError("costs.yaml 'spread_by_hour' must be a list of 24 numbers.")

    if "commission_per_oz" not in data:
        raise ValueError("costs.yaml missing required key 'commission_per_oz'.")

    return Costs(
        spread_by_hour=tuple(float(v) for v in spread_raw),
        commission_per_oz=float(data["commission_per_oz"]),
        slip_r=float(data.get("slip_r", 0.02)),
        mult=float(data.get("mult", 1.0)),
        account_type=str(data.get("account_type", "raw_spread")),
    )


def require_nonzero_costs(costs: Costs) -> None:
    if any(v <= 0.0 for v in costs.spread_by_hour):
        raise ValueError(
            "Refusing to run with placeholder zero spread "
            "(spread_by_hour contains 0.0)."
        )
    if costs.account_type.strip().lower() in {"raw_spread", "raw"} and costs.commission_per_oz <= 0.0:
        raise ValueError(
            "Refusing to run with zero commission_per_oz on raw_spread account."
        )
