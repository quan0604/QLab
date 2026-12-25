from __future__ import annotations

import argparse
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from qlab.costs import Costs, load_costs
from qlab.data import Split, load
from qlab.engine import Outcomes, build_outcomes
from qlab.gates import (
    dedup_by_correlation,
    gate_v1,
    gate_v2,
    gate_v3,
    load_gates,
    neighbors,
)
from qlab.luck import LuckResult, luck_threshold
from qlab.metrics import Stats, Trades, select_trades, summarize
from qlab.sessions import in_session
from qlab.signals import Context, trend_ok, trigger, vol_ok
from qlab.space import Config, all_configs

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


def _build_config_signal(
    cfg: Config,
    ctx: Context,
    trig_cache: dict[tuple[str, str], np.ndarray],
    trend_cache: dict[tuple[str, str, int], np.ndarray],
    vol_cache: dict[tuple[str, str], np.ndarray],
) -> np.ndarray:
    t_key = (cfg.tf, cfg.trigger)
    if t_key not in trig_cache:
        trig_cache[t_key] = trigger(cfg.trigger, ctx)
    raw = trig_cache[t_key]

    v_key = (cfg.tf, cfg.vol)
    if v_key not in vol_cache:
        vol_cache[v_key] = vol_ok(cfg.vol, ctx)
    v_mask = vol_cache[v_key]

    for d in (1, -1):
        tr_key = (cfg.tf, cfg.trend, d)
        if tr_key not in trend_cache:
            trend_cache[tr_key] = trend_ok(cfg.trend, ctx, d)

    long_ok = (raw == 1) & trend_cache[(cfg.tf, cfg.trend, 1)] & v_mask
    short_ok = (raw == -1) & trend_cache[(cfg.tf, cfg.trend, -1)] & v_mask
    return np.where(long_ok, 1, np.where(short_ok, -1, 0)).astype(np.int8)


def run_v1(
    root: Path,
    n_perm: int = 100,
    seed: int = 0,
) -> tuple[list[tuple[Config, Stats, bool, list[str]]], LuckResult]:
    """Run V1 scan across all 1,008 configs strictly on Split.DISCOVERY."""
    root_path = Path(root)
    bars = load(Split.DISCOVERY, root_path)
    costs = load_costs(root_path / "configs" / "costs.yaml")
    gates_cfg = load_gates(root_path / "configs" / "gates.yaml")
    configs = all_configs(root_path / "configs" / "space.yaml")

    # Precompute 8 outcome tables (2 tf x 2 sl x 2 tp)
    outcomes_map: dict[tuple[str, float, float], Outcomes] = {}
    contexts: dict[str, Context] = {}
    session_masks: dict[tuple[str, str], np.ndarray] = {}
    trade_window_masks: dict[str, np.ndarray] = {}

    unique_combos = sorted({(c.tf, c.sl, c.tp) for c in configs})
    for tf in sorted({c.tf for c in configs}):
        contexts[tf] = Context.build(bars.m1, tf)

    for tf, sl, tp in unique_combos:
        outcomes_map[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, costs)
        if tf not in trade_window_masks:
            bt = outcomes_map[(tf, sl, tp)].bar_time
            trade_window_masks[tf] = np.asarray(
                (bt >= bars.trade_start) & (bt < bars.trade_end), dtype=bool
            )

    trig_cache: dict[tuple[str, str], np.ndarray] = {}
    trend_cache: dict[tuple[str, str, int], np.ndarray] = {}
    vol_cache: dict[tuple[str, str], np.ndarray] = {}
    signals_map: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    stats_map: dict[str, Stats] = {}

    for cfg in configs:
        ctx = contexts[cfg.tf]
        out = outcomes_map[(cfg.tf, cfg.sl, cfg.tp)]
        sig = _build_config_signal(cfg, ctx, trig_cache, trend_cache, vol_cache)
        s_key = (cfg.tf, cfg.session)
        if s_key not in session_masks:
            # Restrict strictly to [trade_start, trade_end) (warmup is indicator-only)
            session_masks[s_key] = (
                in_session(out.bar_time, cfg.session) & trade_window_masks[cfg.tf]
            )
        mask = session_masks[s_key]
        signals_map[cfg.id] = (sig, mask)
        stats_map[cfg.id] = summarize(select_trades(sig, out, mask))

    luck = luck_threshold(configs, outcomes_map, signals_map, n_perm=n_perm, seed=seed)

    results: list[tuple[Config, Stats, bool, list[str]]] = []
    for cfg in configs:
        st = stats_map[cfg.id]
        passed, reasons = gate_v1(st, luck.p95_max_t, cfg=gates_cfg)
        results.append((cfg, st, passed, reasons))
    return results, luck


def _current_head_sha(root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def run_v2(
    root: Path,
    n_perm: int = 100,
    seed: int = 0,
    unlock_out: Path | None = None,
) -> list[tuple[Config, Stats, Trades]]:
    """Run V2 robustness/dedup on Discovery after V1; optionally write unlock JSON."""
    root_path = Path(root)
    bars = load(Split.DISCOVERY, root_path)
    base_costs = load_costs(root_path / "configs" / "costs.yaml")
    gates_cfg = load_gates(root_path / "configs" / "gates.yaml")
    configs = all_configs(root_path / "configs" / "space.yaml")

    v2_cfg = gates_cfg["v2"]
    cost_mult = float(v2_cfg["cost_mult"])
    mult_costs = Costs(
        spread_by_hour=base_costs.spread_by_hour,
        commission_per_oz=base_costs.commission_per_oz,
        slip_r=base_costs.slip_r,
        mult=base_costs.mult * cost_mult,
    )

    contexts = {tf: Context.build(bars.m1, tf) for tf in sorted({c.tf for c in configs})}
    unique_combos = sorted({(c.tf, c.sl, c.tp) for c in configs})
    base_outcomes: dict[tuple[str, float, float], Outcomes] = {}
    mult_outcomes: dict[tuple[str, float, float], Outcomes] = {}
    trade_window_masks: dict[str, np.ndarray] = {}

    for tf, sl, tp in unique_combos:
        base_outcomes[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, base_costs)
        mult_outcomes[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, mult_costs)
        if tf not in trade_window_masks:
            bt = base_outcomes[(tf, sl, tp)].bar_time
            trade_window_masks[tf] = np.asarray(
                (bt >= bars.trade_start) & (bt < bars.trade_end), dtype=bool
            )

    trig_cache: dict[tuple[str, str], np.ndarray] = {}
    trend_cache: dict[tuple[str, str, int], np.ndarray] = {}
    vol_cache: dict[tuple[str, str], np.ndarray] = {}
    session_masks: dict[tuple[str, str], np.ndarray] = {}
    signals_map: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    trades_map: dict[str, Trades] = {}
    stats_map: dict[str, Stats] = {}

    for cfg in configs:
        out = base_outcomes[(cfg.tf, cfg.sl, cfg.tp)]
        sig = _build_config_signal(cfg, contexts[cfg.tf], trig_cache, trend_cache, vol_cache)
        s_key = (cfg.tf, cfg.session)
        if s_key not in session_masks:
            session_masks[s_key] = (
                in_session(out.bar_time, cfg.session) & trade_window_masks[cfg.tf]
            )
        mask = session_masks[s_key]
        tr = select_trades(sig, out, mask)
        signals_map[cfg.id] = (sig, mask)
        trades_map[cfg.id] = tr
        stats_map[cfg.id] = summarize(tr)

    luck = luck_threshold(configs, base_outcomes, signals_map, n_perm=n_perm, seed=seed)

    v1_pass: list[Config] = []
    for cfg in configs:
        ok, _ = gate_v1(stats_map[cfg.id], luck.p95_max_t, cfg=gates_cfg)
        if ok:
            v1_pass.append(cfg)

    v2_pass: list[tuple[Config, Stats, Trades]] = []
    for cfg in v1_pass:
        nbrs = neighbors(cfg, configs)
        nbr_e = [stats_map[nc.id].e for nc in nbrs]
        sig, mask = signals_map[cfg.id]
        st_mult = summarize(select_trades(sig, mult_outcomes[(cfg.tf, cfg.sl, cfg.tp)], mask))
        ok, _ = gate_v2(stats_map[cfg.id], nbr_e, st_mult.e, cfg=gates_cfg)
        if ok:
            v2_pass.append((cfg, stats_map[cfg.id], trades_map[cfg.id]))

    kept = dedup_by_correlation(
        v2_pass,
        threshold=float(v2_cfg["corr_group"]),
        keep=int(v2_cfg["keep"]),
    )

    if unlock_out is not None:
        payload = {"ids": [c.id for c, _, _ in kept], "commit": _current_head_sha(root_path)}
        Path(unlock_out).parent.mkdir(parents=True, exist_ok=True)
        Path(unlock_out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return kept


def run_v3(
    root: Path,
    unlock: Path,
) -> list[tuple[Config, Stats, bool, list[str]]]:
    """Run V3 once on Split.VALIDATION using a committed unlock JSON file."""
    root_path = Path(root)
    unlock_path = Path(unlock)
    bars = load(Split.VALIDATION, root_path, unlock=unlock_path)
    unlock_ids = set(json.loads(unlock_path.read_text(encoding="utf-8"))["ids"])
    costs = load_costs(root_path / "configs" / "costs.yaml")
    gates_cfg = load_gates(root_path / "configs" / "gates.yaml")
    selected = [c for c in all_configs(root_path / "configs" / "space.yaml") if c.id in unlock_ids]

    contexts = {tf: Context.build(bars.m1, tf) for tf in sorted({c.tf for c in selected})}
    outcomes_map: dict[tuple[str, float, float], Outcomes] = {}
    trade_window_masks: dict[str, np.ndarray] = {}
    for tf, sl, tp in sorted({(c.tf, c.sl, c.tp) for c in selected}):
        outcomes_map[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, costs)
        if tf not in trade_window_masks:
            bt = outcomes_map[(tf, sl, tp)].bar_time
            trade_window_masks[tf] = np.asarray(
                (bt >= bars.trade_start) & (bt < bars.trade_end), dtype=bool
            )

    trig_cache: dict[tuple[str, str], np.ndarray] = {}
    trend_cache: dict[tuple[str, str, int], np.ndarray] = {}
    vol_cache: dict[tuple[str, str], np.ndarray] = {}
    results: list[tuple[Config, Stats, bool, list[str]]] = []

    for cfg in selected:
        out = outcomes_map[(cfg.tf, cfg.sl, cfg.tp)]
        sig = _build_config_signal(cfg, contexts[cfg.tf], trig_cache, trend_cache, vol_cache)
        mask = in_session(out.bar_time, cfg.session) & trade_window_masks[cfg.tf]
        st = summarize(select_trades(sig, out, mask))
        ok, reasons = gate_v3(st, cfg=gates_cfg)
        results.append((cfg, st, ok, reasons))

    results.sort(key=lambda item: (item[2], item[1].t), reverse=True)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qlab.run")
    sub = parser.add_subparsers(dest="command", required=True)

    p_v1 = sub.add_parser("v1", help="Run V1 scan on Discovery split.")
    p_v1.add_argument("--root", type=Path, default=Path("."))
    p_v1.add_argument("--n-perm", type=int, default=100)
    p_v1.add_argument("--seed", type=int, default=0)

    p_v2 = sub.add_parser("v2", help="Run V2 robustness/dedup on Discovery split.")
    p_v2.add_argument("--root", type=Path, default=Path("."))
    p_v2.add_argument("--n-perm", type=int, default=100)
    p_v2.add_argument("--seed", type=int, default=0)
    p_v2.add_argument("--unlock-out", type=Path, default=None)

    p_v3 = sub.add_parser("v3", help="Run V3 once on Validation split via unlock JSON.")
    p_v3.add_argument("--root", type=Path, default=Path("."))
    p_v3.add_argument("--unlock", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "v1":
        results, luck = run_v1(args.root, n_perm=args.n_perm, seed=args.seed)
        passed_count = sum(1 for _, _, ok, _ in results if ok)
        print(
            f"V1 complete: {len(results)} configs scanned, "
            f"{passed_count} passed, luck p95_max_t={luck.p95_max_t:.4f}"
        )
        return 0
    if args.command == "v2":
        kept = run_v2(args.root, n_perm=args.n_perm, seed=args.seed, unlock_out=args.unlock_out)
        print(f"V2 complete: {len(kept)} candidate(s) kept (max 20).")
        if args.unlock_out is not None:
            print(f"Unlock JSON written to {args.unlock_out} — COMMIT it before running V3.")
        return 0
    if args.command == "v3":
        results = run_v3(args.root, unlock=args.unlock)
        keep = int(load_gates(Path(args.root) / "configs" / "gates.yaml")["v3"]["keep"])
        passed = [item for item in results if item[2]][:keep]
        print(f"V3 complete: {len(results)} evaluated, {len(passed)} kept (max {keep}).")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
