from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from qlab.engine import Outcomes
from qlab.metrics import Trades

_REQUIRED_EA_COLS = (
    "entry_time_utc",
    "direction",
    "entry",
    "sl",
    "tp",
    "exit_time_utc",
    "exit",
)
_PRICE_COLS = ("entry", "sl", "tp", "exit")


@dataclass(frozen=True)
class Parity:
    match_rate: float
    max_price_diff: float


def _normalize_direction(val) -> int:
    s = str(val).strip().upper()
    if s in {"1", "+1", "BUY", "LONG"}:
        return 1
    if s in {"-1", "SELL", "SHORT"}:
        return -1
    raise ValueError(f"Unrecognized trade direction: {val!r}")


def compare(
    py: Trades,
    ea_csv: Path,
    py_prices: pd.DataFrame | None = None,
    tol_minutes: int = 1,
) -> Parity:
    ea_path = Path(ea_csv)
    if not ea_path.is_file():
        raise FileNotFoundError(f"EA CSV file not found: {ea_path}")

    ea_df = pd.read_csv(ea_path)
    missing = [col for col in _REQUIRED_EA_COLS if col not in ea_df.columns]
    if missing:
        raise ValueError(f"EA CSV missing required columns: {missing}")

    n_py = len(py.time)
    n_ea = len(ea_df)
    denom = max(n_py, n_ea)
    if denom == 0:
        return Parity(match_rate=1.0, max_price_diff=0.0)

    if py_prices is not None:
        if len(py_prices) != n_py:
            raise ValueError("py_prices length must match py.time length.")
        missing_p = [col for col in _PRICE_COLS if col not in py_prices.columns]
        if missing_p:
            raise ValueError(f"py_prices missing required columns: {missing_p}")

    py_ns = pd.DatetimeIndex(py.time).tz_convert("UTC").as_unit("ns").asi8
    py_dirs = np.asarray(py.direction, dtype=np.int8)

    ea_times = pd.to_datetime(ea_df["entry_time_utc"], utc=True)
    ea_ns = pd.DatetimeIndex(ea_times).as_unit("ns").asi8
    ea_dirs = np.asarray(
        [_normalize_direction(v) for v in ea_df["direction"]], dtype=np.int8
    )

    tol_ns = np.int64(tol_minutes * 60 * 1_000_000_000)
    used_ea = np.zeros(n_ea, dtype=bool)
    matched = 0
    max_price_diff = 0.0

    for i in range(n_py):
        best_j = -1
        best_dt = tol_ns + 1
        for j in range(n_ea):
            if used_ea[j] or ea_dirs[j] != py_dirs[i]:
                continue
            dt = abs(int(py_ns[i]) - int(ea_ns[j]))
            if dt <= tol_ns and dt < best_dt:
                best_dt = dt
                best_j = j

        if best_j >= 0:
            used_ea[best_j] = True
            matched += 1
            if py_prices is not None:
                for col in _PRICE_COLS:
                    diff = abs(float(py_prices.iloc[i][col]) - float(ea_df.iloc[best_j][col]))
                    if diff > max_price_diff:
                        max_price_diff = diff

    return Parity(
        match_rate=float(matched / denom),
        max_price_diff=float(max_price_diff),
    )


def random_entry_check(
    outcomes: Outcomes,
    avg_cost_r: float,
    n_trades: int = 10_000,
    seed: int = 0,
) -> dict[str, float | bool]:
    valid_long = outcomes.r_long[np.isfinite(outcomes.r_long)]
    valid_short = outcomes.r_short[np.isfinite(outcomes.r_short)]
    pool = np.concatenate([valid_long, valid_short])
    if len(pool) == 0:
        raise ValueError("No valid finite outcomes available for random_entry_check.")

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(pool), size=n_trades)
    sample = pool[idx]

    mean_r = float(np.mean(sample))
    se_r = float(np.std(sample, ddof=1) / math.sqrt(n_trades)) if n_trades > 1 else 0.0
    expected_neg_cost = float(-avg_cost_r)
    within_3se = bool(abs(mean_r - expected_neg_cost) <= 3.0 * se_r)

    return {
        "mean_r": mean_r,
        "se_r": se_r,
        "expected_neg_cost": expected_neg_cost,
        "within_3se": within_3se,
    }
