from __future__ import annotations

import argparse
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from qlab.costs import Costs, load_costs, require_nonzero_costs
from qlab.data import LockedSplit, Split, load
from qlab.engine import Outcomes, build_outcomes
from qlab.gates import (
    dedup_by_correlation,
    gate_v1,
    gate_v2,
    gate_v3,
    load_gates,
    neighbors,
)
from qlab.indicators import atr, resample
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


def _entry_session_mask(
    out: Outcomes,
    session: str,
    trade_start: pd.Timestamp,
    trade_end: pd.Timestamp,
) -> np.ndarray:
    et = out.entry_time
    valid_et = np.asarray(et.notna(), dtype=bool)
    mask = np.zeros(len(et), dtype=bool)
    if np.any(valid_et):
        valid_times = et[valid_et]
        in_win = (valid_times >= trade_start) & (valid_times < trade_end)
        mask[valid_et] = in_session(valid_times, session) & np.asarray(in_win, dtype=bool)
    return mask


def _write_v1_report(
    path: Path,
    results: list[tuple[Config, Stats, bool, list[str]]],
    luck: LuckResult,
    gates_cfg: dict,
) -> None:
    v1 = gates_cfg["v1"]
    total = len(results)
    n_pass = sum(1 for _, st, _, _ in results if st.n >= v1["n"])
    pf_pass = sum(1 for _, st, _, _ in results if st.pf >= v1["pf"])
    e_pass = sum(1 for _, st, _, _ in results if st.e >= v1["e"])
    yp_pass = sum(1 for _, st, _, _ in results if st.years_positive >= v1["years_positive"])
    t_pass = sum(1 for _, st, _, _ in results if st.t > luck.p95_max_t)
    all_pass = sum(1 for _, _, ok, _ in results if ok)

    lines = [
        "# Báo cáo V1 — Quét 1.008 tổ hợp trên Discovery (2021–2023)",
        "",
        "**Trạng thái:** Đã chạy.",
        "",
        "## Tóm tắt kết quả",
        "",
        "| Chỉ tiêu | Giá trị |",
        "|---|---|",
        f"| Tổng số tổ hợp quét | {total} |",
        f"| Ngưỡng may rủi (`p95_max_t`, {len(luck.max_t_per_perm)} lượt) | {luck.p95_max_t:.4f} |",
        f"| Qua `n >= {v1['n']}` | {n_pass} |",
        f"| Qua `pf >= {v1['pf']}` | {pf_pass} |",
        f"| Qua `e >= {v1['e']}` | {e_pass} |",
        f"| Qua `years_positive >= {v1['years_positive']}` | {yp_pass} |",
        f"| Qua `t > luck_p95` | {t_pass} |",
        f"| **Tổng tổ hợp qua V1** | **{all_pass}** |",
        "",
        "## Bảng đầy đủ tổ hợp (kể cả trượt)",
        "",
        "| Mã tổ hợp | `n` | `pf` | `e` | `t` | `years_positive` | `max_dd` | `total_r_without_best_year` | Đạt V1 | Lý do trượt |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for cfg, st, ok, reasons in results:
        reason_str = "; ".join(reasons) if reasons else "—"
        lines.append(
            f"| `{cfg.id}` | {st.n} | {st.pf:.4f} | {st.e:.4f} | {st.t:.4f} | "
            f"{st.years_positive} | {st.max_dd:.4f} | {st.total_r_without_best_year:.4f} | "
            f"{'PASS' if ok else 'FAIL'} | {reason_str} |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_v2_report(
    path: Path,
    rows: list[tuple[Config, float, float, float, bool, bool, list[str]]],
) -> None:
    lines = [
        "# Báo cáo V2 — Kiểm bền vững và gom nhóm tương quan trên Discovery (2021–2023)",
        "",
        "**Trạng thái:** Đã chạy.",
        "",
        "## Bảng kết quả ứng viên V2",
        "",
        "| Mã tổ hợp | Tỷ lệ hàng xóm `E > 0` | `E` tại chi phí ×1.5 | `total_r_without_best_year` | Đạt V2 | Giữ vào Validation | Lý do trượt |",
        "|---|---|---|---|---|---|---|",
    ]
    if not rows:
        lines.append("| *(không có tổ hợp nào qua V1)* | — | — | — | — | — | — |")
    else:
        for cfg, share, e_mult, tot_wo_best, ok, kept, reasons in rows:
            reason_str = "; ".join(reasons) if reasons else "—"
            lines.append(
                f"| `{cfg.id}` | {share:.4f} | {e_mult:.4f} | {tot_wo_best:.4f} | "
                f"{'PASS' if ok else 'FAIL'} | {'YES' if kept else 'NO'} | {reason_str} |"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_v3_report(
    path: Path,
    results: list[tuple[Config, Stats, bool, list[str]]],
    keep: int,
) -> None:
    passed = [item for item in results if item[2]][:keep]
    verdict = "ĐI" if passed else "DỪNG"
    lines = [
        "# Báo cáo V3 — Kiểm Validation (2024–2025, chạy một lần)",
        "",
        "**Trạng thái:** Đã chạy.",
        "",
        f"## Bảng kết quả ({len(results)} ứng viên)",
        "",
        "| Mã tổ hợp | `n` | `pf` | `e` | `t` | `years_positive` | `max_dd` | Đạt V3 | Lý do trượt |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    if not results:
        lines.append("| *(không có ứng viên)* | — | — | — | — | — | — | — | — |")
    else:
        for cfg, st, ok, reasons in results:
            reason_str = "; ".join(reasons) if reasons else "—"
            lines.append(
                f"| `{cfg.id}` | {st.n} | {st.pf:.4f} | {st.e:.4f} | {st.t:.4f} | "
                f"{st.years_positive} | {st.max_dd:.4f} | {'PASS' if ok else 'FAIL'} | {reason_str} |"
            )
    lines.extend(
        [
            "",
            "## Kết luận",
            "",
            f"- **Đề xuất:** **{verdict}** ({len(passed)}/{keep} ứng viên qua V3).",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _verify_unlock_committed(root: Path, unlock_path: Path) -> None:
    if not unlock_path.is_file():
        raise LockedSplit(f"Unlock file not found: {unlock_path}")
    try:
        payload = json.loads(unlock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LockedSplit(f"Invalid unlock JSON: {exc}") from exc

    commit = payload.get("commit") if isinstance(payload, dict) else None
    if not isinstance(commit, str) or not commit.strip():
        raise LockedSplit("Unlock JSON must contain a non-empty string key 'commit'.")

    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--error-unmatch", str(unlock_path)],
        capture_output=True,
        text=True,
    )
    if tracked.returncode != 0:
        raise LockedSplit(f"Unlock file is not committed in git: {unlock_path}")

    dirty = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--", str(unlock_path)],
        capture_output=True,
        text=True,
    )
    if dirty.returncode != 0 or dirty.stdout.strip():
        raise LockedSplit(f"Unlock file has uncommitted changes: {unlock_path}")

    exists = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"{commit.strip()}^{{commit}}"],
        capture_output=True,
        text=True,
    )
    if exists.returncode != 0:
        raise LockedSplit(f"Unlock commit not found in git history: {commit!r}")


def _write_v0_report(
    path: Path,
    parity: Parity,
    max_allowed_diff: float,
    rand_check: dict[str, float | bool] | None,
    passed: bool,
) -> None:
    match_ok = parity.match_rate >= 0.95
    price_ok = parity.max_price_diff <= max_allowed_diff
    rand_status = "N/A"
    rand_detail = "—"
    if rand_check is not None:
        rand_status = "PASS" if rand_check["within_3se"] else "FAIL"
        rand_detail = (
            f"mean_r={rand_check['mean_r']:.4f}, se_r={rand_check['se_r']:.4f}, "
            f"expected_neg_cost={rand_check['expected_neg_cost']:.4f}"
        )

    lines = [
        "# Báo cáo V0 — Đối chiếu EA mẫu và Python Engine",
        "",
        f"**Trạng thái:** **{'PASS' if passed else 'FAIL'}**",
        "",
        "## Tổ hợp kiểm cố định",
        "",
        "`donchian|none|none|both|M15|1.5|1.5`",
        "",
        "## Kết quả",
        "",
        "| Chỉ tiêu | Ngưỡng | Kết quả | Trạng thái |",
        "|---|---|---|---|",
        f"| `match_rate` | `>= 0.95` | `{parity.match_rate:.4f}` | {'PASS' if match_ok else 'FAIL'} |",
        f"| `max_price_diff` | `<= {max_allowed_diff:.5f}` (1 spread) | `{parity.max_price_diff:.5f}` | {'PASS' if price_ok else 'FAIL'} |",
        f"| `random_entry_check` | `within_3se == True` | `{rand_detail}` | {rand_status} |",
        "",
        "## Kết luận",
        "",
        f"- **V0:** **{'PASS' if passed else 'FAIL'}** (yêu cầu đồng thời `match_rate >= 0.95`, `max_price_diff <= 1 spread`, và `random_entry_check` trong `3 SE`).",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def simulate_trades_with_prices(
    m1: pd.DataFrame,
    tf: str,
    k_sl: float,
    m_tp: float,
    costs: Costs,
    session: str = "both",
    trigger_name: str = "donchian",
    max_per_day: int = 2,
) -> tuple[Trades, pd.DataFrame]:
    """Simulate a single config reusing select_trades() and return (Trades, py_prices)."""
    ctx = Context.build(m1, tf)
    raw = trigger(trigger_name, ctx)
    out = build_outcomes(m1, tf, k_sl, m_tp, costs)

    valid_et = np.asarray(out.entry_time.notna(), dtype=bool)
    mask = np.zeros(len(out.entry_time), dtype=bool)
    if np.any(valid_et):
        mask[valid_et] = in_session(out.entry_time[valid_et], session)

    trades = select_trades(raw, out, mask, max_per_day=max_per_day)
    if len(trades.time) == 0:
        return trades, pd.DataFrame(columns=list(_PRICE_COLS))

    m1_sorted = m1.loc[:, ["time", "open", "high", "low", "close"]].copy()
    m1_sorted["time"] = pd.to_datetime(m1_sorted["time"], utc=True)
    m1_sorted = m1_sorted.sort_values("time", kind="mergesort").reset_index(drop=True)
    m1_time_idx = pd.DatetimeIndex(m1_sorted["time"])
    m1_ns = m1_time_idx.as_unit("ns").asi8
    m1_hour = m1_time_idx.hour.to_numpy(dtype=np.int64)
    m1_open = m1_sorted["open"].to_numpy(dtype=np.float64)

    bars = resample(m1_sorted.assign(tick_volume=1.0), tf)
    atr_vals = atr(bars, 14)
    spreads = np.asarray(costs.spread_by_hour, dtype=np.float64) * costs.mult
    slip = costs.slip_r * costs.mult
    comm_eff = costs.commission_per_oz * costs.mult

    entry_ns = out.entry_time.as_unit("ns").asi8
    nat_ns = np.iinfo(np.int64).min
    entry_to_bar: dict[int, int] = {}
    for i in range(len(out.bar_time)):
        t_ns = int(entry_ns[i])
        if t_ns != nat_ns and raw[i] != 0 and mask[i]:
            entry_to_bar[t_ns] = i

    price_rows: list[tuple[float, float, float, float]] = []
    trade_ns = trades.time.as_unit("ns").asi8
    for idx in range(len(trade_ns)):
        t_ns = int(trade_ns[idx])
        sig = int(trades.direction[idx])
        r_val = float(trades.r[idx])
        bar_i = entry_to_bar[t_ns]
        e_idx = int(np.searchsorted(m1_ns, t_ns, side="left"))
        sp = float(spreads[m1_hour[e_idx]])
        sl_dist = float(k_sl * atr_vals[bar_i])
        comm_r = comm_eff / sl_dist
        if sig > 0:
            entry = float(m1_open[e_idx] + sp)
            sl = entry - sl_dist
            tp = entry + m_tp * sl_dist
            is_tp = np.isclose(r_val, m_tp - slip - comm_r, atol=1e-9)
            exit_p = tp if is_tp else (r_val + 2.0 * slip + comm_r) * sl_dist + entry
        else:
            entry = float(m1_open[e_idx])
            sl = entry + sl_dist
            tp = entry - m_tp * sl_dist
            is_tp = np.isclose(r_val, m_tp - slip - comm_r, atol=1e-9)
            exit_p = tp if is_tp else entry - (r_val + 2.0 * slip + comm_r) * sl_dist
        price_rows.append((entry, sl, tp, float(exit_p)))

    prices = pd.DataFrame(price_rows, columns=list(_PRICE_COLS))
    return trades, prices


def run_v0(
    root: Path,
    m1_csv: Path,
    ea_csv: Path,
    source_tz: str = "UTC",
    spread_file: Path | None = None,
    tol_minutes: int = 1,
    report_out: Path | None = None,
    random_n_trades: int = 10_000,
    seed: int = 0,
    trade_start: str | None = None,
    trade_end: str | None = None,
) -> tuple[Parity, bool, dict[str, float | bool] | None]:
    """Run V0 parity comparison + random_entry_check and write V0 report."""
    root_path = Path(root)
    costs = load_costs(root_path / "configs" / "costs.yaml")
    if spread_file is not None:
        spread_data = json.loads(Path(spread_file).read_text(encoding="utf-8"))
        costs = Costs(
            spread_by_hour=tuple(float(v) for v in spread_data),
            commission_per_oz=costs.commission_per_oz,
            slip_r=costs.slip_r,
            mult=costs.mult,
            account_type=costs.account_type,
        )
    require_nonzero_costs(costs)

    df = pd.read_csv(Path(m1_csv))
    parsed = pd.to_datetime(df["time"])
    if parsed.dt.tz is None:
        parsed = parsed.dt.tz_localize(source_tz)
    df["time"] = parsed.dt.tz_convert("UTC")

    py_trades, py_prices = simulate_trades_with_prices(
        df, tf="M15", k_sl=1.5, m_tp=1.5, costs=costs, session="both", trigger_name="donchian"
    )
    if trade_start is not None or trade_end is not None:
        keep_mask = np.ones(len(py_trades.time), dtype=bool)
        if trade_start is not None:
            ts_start = pd.Timestamp(trade_start)
            ts_start = ts_start.tz_localize("UTC") if ts_start.tzinfo is None else ts_start.tz_convert("UTC")
            keep_mask &= np.asarray(py_trades.time >= ts_start, dtype=bool)
        if trade_end is not None:
            ts_end = pd.Timestamp(trade_end)
            ts_end = ts_end.tz_localize("UTC") if ts_end.tzinfo is None else ts_end.tz_convert("UTC")
            keep_mask &= np.asarray(py_trades.time < ts_end, dtype=bool)
        py_trades = Trades(
            time=py_trades.time[keep_mask],
            direction=py_trades.direction[keep_mask],
            r=py_trades.r[keep_mask],
        )
        py_prices = py_prices.loc[keep_mask].reset_index(drop=True)
    parity = compare(py_trades, Path(ea_csv), py_prices=py_prices, tol_minutes=tol_minutes)
    max_allowed_diff = float(max(costs.spread_by_hour) * costs.mult)

    out = build_outcomes(df, "M15", 1.5, 1.5, costs)
    has_finite = bool(
        np.any(np.isfinite(out.r_long)) or np.any(np.isfinite(out.r_short))
    )
    rand_check: dict[str, float | bool] | None = None
    if has_finite:
        bars = resample(df, "M15")
        atr_vals = atr(bars, 14)
        valid_atr = atr_vals[np.isfinite(atr_vals) & (atr_vals > 0.0)]
        avg_sl_dist = float(np.mean(1.5 * valid_atr)) if len(valid_atr) else 1.0
        avg_spread = float(np.mean(costs.spread_by_hour) * costs.mult)
        avg_comm = float(costs.commission_per_oz * costs.mult)
        avg_cost_r = (avg_spread + avg_comm) / avg_sl_dist + 2.0 * costs.slip_r * costs.mult
        rand_check = random_entry_check(
            out, avg_cost_r=avg_cost_r, n_trades=random_n_trades, seed=seed
        )

    passed = (
        parity.match_rate >= 0.95
        and parity.max_price_diff <= max_allowed_diff
        and (rand_check is None or bool(rand_check["within_3se"]))
    )
    target_report = (
        root_path / "docs" / "reports" / "V0.md" if report_out is None else Path(report_out)
    )
    _write_v0_report(target_report, parity, max_allowed_diff, rand_check, passed)
    return parity, passed, rand_check


def run_v1(
    root: Path,
    n_perm: int = 100,
    seed: int = 0,
    report_out: Path | None = None,
) -> tuple[list[tuple[Config, Stats, bool, list[str]]], LuckResult]:
    """Run V1 scan across all 1,008 configs strictly on Split.DISCOVERY."""
    root_path = Path(root)
    bars = load(Split.DISCOVERY, root_path)
    costs = load_costs(root_path / "configs" / "costs.yaml")
    require_nonzero_costs(costs)
    gates_cfg = load_gates(root_path / "configs" / "gates.yaml")
    configs = all_configs(root_path / "configs" / "space.yaml")

    outcomes_map: dict[tuple[str, float, float], Outcomes] = {}
    contexts: dict[str, Context] = {}
    session_masks: dict[tuple[str, str], np.ndarray] = {}

    unique_combos = sorted({(c.tf, c.sl, c.tp) for c in configs})
    for tf in sorted({c.tf for c in configs}):
        contexts[tf] = Context.build(bars.m1, tf)

    for tf, sl, tp in unique_combos:
        outcomes_map[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, costs)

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
            session_masks[s_key] = _entry_session_mask(
                out, cfg.session, bars.trade_start, bars.trade_end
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

    target_report = (
        root_path / "docs" / "reports" / "V1.md" if report_out is None else Path(report_out)
    )
    _write_v1_report(target_report, results, luck, gates_cfg)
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
    report_out: Path | None = None,
) -> list[tuple[Config, Stats, Trades]]:
    """Run V2 robustness/dedup on Discovery after V1; optionally write unlock JSON."""
    root_path = Path(root)
    bars = load(Split.DISCOVERY, root_path)
    base_costs = load_costs(root_path / "configs" / "costs.yaml")
    require_nonzero_costs(base_costs)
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

    for tf, sl, tp in unique_combos:
        base_outcomes[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, base_costs)
        mult_outcomes[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, mult_costs)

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
            session_masks[s_key] = _entry_session_mask(
                out, cfg.session, bars.trade_start, bars.trade_end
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
    v2_eval_rows: list[tuple[Config, float, float, float, bool, list[str]]] = []
    for cfg in v1_pass:
        nbrs = neighbors(cfg, configs)
        nbr_e = [stats_map[nc.id].e for nc in nbrs]
        share = (sum(1 for v in nbr_e if v > 0.0) / len(nbr_e)) if nbr_e else 0.0
        sig, mask = signals_map[cfg.id]
        st_mult = summarize(select_trades(sig, mult_outcomes[(cfg.tf, cfg.sl, cfg.tp)], mask))
        ok, reasons = gate_v2(stats_map[cfg.id], nbr_e, st_mult.e, cfg=gates_cfg)
        v2_eval_rows.append(
            (cfg, share, st_mult.e, stats_map[cfg.id].total_r_without_best_year, ok, reasons)
        )
        if ok:
            v2_pass.append((cfg, stats_map[cfg.id], trades_map[cfg.id]))

    kept = dedup_by_correlation(
        v2_pass,
        threshold=float(v2_cfg["corr_group"]),
        keep=int(v2_cfg["keep"]),
    )
    kept_ids = {c.id for c, _, _ in kept}
    report_rows = [
        (cfg, share, e_mult, tot_wo, ok, cfg.id in kept_ids, reasons)
        for cfg, share, e_mult, tot_wo, ok, reasons in v2_eval_rows
    ]
    target_report = (
        root_path / "docs" / "reports" / "V2.md" if report_out is None else Path(report_out)
    )
    _write_v2_report(target_report, report_rows)

    if unlock_out is not None:
        payload = {"ids": [c.id for c, _, _ in kept], "commit": _current_head_sha(root_path)}
        Path(unlock_out).parent.mkdir(parents=True, exist_ok=True)
        Path(unlock_out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return kept


def run_v3(
    root: Path,
    unlock: Path,
    report_out: Path | None = None,
    verify_git: bool = True,
) -> list[tuple[Config, Stats, bool, list[str]]]:
    """Run V3 once on Split.VALIDATION using a committed unlock JSON file."""
    root_path = Path(root)
    unlock_path = Path(unlock)
    canonical_report = root_path / "docs" / "reports" / "V3.md"
    target_report = canonical_report if report_out is None else Path(report_out)

    # One-shot lock is ALWAYS checked on canonical docs/reports/V3.md regardless of --report-out
    for check_path in (canonical_report, target_report):
        if check_path.is_file():
            existing = check_path.read_text(encoding="utf-8")
            if "Chờ chạy thật" not in existing:
                raise LockedSplit("V3 has already been executed; refusing to re-run.")

    if verify_git:
        _verify_unlock_committed(root_path, unlock_path)

    bars = load(Split.VALIDATION, root_path, unlock=unlock_path)
    unlock_ids = set(json.loads(unlock_path.read_text(encoding="utf-8"))["ids"])
    costs = load_costs(root_path / "configs" / "costs.yaml")
    require_nonzero_costs(costs)
    gates_cfg = load_gates(root_path / "configs" / "gates.yaml")
    keep = int(gates_cfg["v3"]["keep"])
    selected = [c for c in all_configs(root_path / "configs" / "space.yaml") if c.id in unlock_ids]

    contexts = {tf: Context.build(bars.m1, tf) for tf in sorted({c.tf for c in selected})}
    outcomes_map: dict[tuple[str, float, float], Outcomes] = {}
    for tf, sl, tp in sorted({(c.tf, c.sl, c.tp) for c in selected}):
        outcomes_map[(tf, sl, tp)] = build_outcomes(bars.m1, tf, sl, tp, costs)

    trig_cache: dict[tuple[str, str], np.ndarray] = {}
    trend_cache: dict[tuple[str, str, int], np.ndarray] = {}
    vol_cache: dict[tuple[str, str], np.ndarray] = {}
    results: list[tuple[Config, Stats, bool, list[str]]] = []

    for cfg in selected:
        out = outcomes_map[(cfg.tf, cfg.sl, cfg.tp)]
        sig = _build_config_signal(cfg, contexts[cfg.tf], trig_cache, trend_cache, vol_cache)
        mask = _entry_session_mask(out, cfg.session, bars.trade_start, bars.trade_end)
        st = summarize(select_trades(sig, out, mask))
        ok, reasons = gate_v3(st, cfg=gates_cfg)
        results.append((cfg, st, ok, reasons))

    results.sort(key=lambda item: (item[2], item[1].t), reverse=True)
    _write_v3_report(target_report, results, keep=keep)
    if target_report.resolve() != canonical_report.resolve():
        _write_v3_report(canonical_report, results, keep=keep)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qlab.run")
    sub = parser.add_subparsers(dest="command", required=True)

    p_v0 = sub.add_parser("v0", help="Run V0 parity check against RefEA CSV.")
    p_v0.add_argument("--root", type=Path, default=Path("."))
    p_v0.add_argument("--m1-csv", type=Path, required=True)
    p_v0.add_argument("--ea-csv", type=Path, required=True)
    p_v0.add_argument("--source-tz", type=str, default="UTC")
    p_v0.add_argument("--spread-file", type=Path, default=None)
    p_v0.add_argument("--tol-minutes", type=int, default=1)
    p_v0.add_argument("--report-out", type=Path, default=None)
    p_v0.add_argument("--n-trades", type=int, default=10_000)
    p_v0.add_argument("--seed", type=int, default=0)
    p_v0.add_argument("--trade-start", type=str, default=None)
    p_v0.add_argument("--trade-end", type=str, default=None)

    p_v1 = sub.add_parser("v1", help="Run V1 scan on Discovery split.")
    p_v1.add_argument("--root", type=Path, default=Path("."))
    p_v1.add_argument("--n-perm", type=int, default=100)
    p_v1.add_argument("--seed", type=int, default=0)
    p_v1.add_argument("--report-out", type=Path, default=None)

    p_v2 = sub.add_parser("v2", help="Run V2 robustness/dedup on Discovery split.")
    p_v2.add_argument("--root", type=Path, default=Path("."))
    p_v2.add_argument("--n-perm", type=int, default=100)
    p_v2.add_argument("--seed", type=int, default=0)
    p_v2.add_argument("--unlock-out", type=Path, default=None)
    p_v2.add_argument("--report-out", type=Path, default=None)

    p_v3 = sub.add_parser("v3", help="Run V3 once on Validation split via unlock JSON.")
    p_v3.add_argument("--root", type=Path, default=Path("."))
    p_v3.add_argument("--unlock", type=Path, required=True)
    p_v3.add_argument("--report-out", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.command == "v0":
        res, passed, _ = run_v0(
            args.root,
            m1_csv=args.m1_csv,
            ea_csv=args.ea_csv,
            source_tz=args.source_tz,
            spread_file=args.spread_file,
            tol_minutes=args.tol_minutes,
            report_out=args.report_out,
            random_n_trades=args.n_trades,
            seed=args.seed,
            trade_start=args.trade_start,
            trade_end=args.trade_end,
        )
        status = "PASS" if passed else "FAIL"
        print(
            f"V0 {status}: match_rate={res.match_rate:.4f}, "
            f"max_price_diff={res.max_price_diff:.5f}"
        )
        return 0 if passed else 1
    if args.command == "v1":
        results, luck = run_v1(
            args.root, n_perm=args.n_perm, seed=args.seed, report_out=args.report_out
        )
        passed_count = sum(1 for _, _, ok, _ in results if ok)
        print(
            f"V1 complete: {len(results)} configs scanned, "
            f"{passed_count} passed, luck p95_max_t={luck.p95_max_t:.4f}"
        )
        return 0
    if args.command == "v2":
        kept = run_v2(
            args.root,
            n_perm=args.n_perm,
            seed=args.seed,
            unlock_out=args.unlock_out,
            report_out=args.report_out,
        )
        print(f"V2 complete: {len(kept)} candidate(s) kept (max 20).")
        if args.unlock_out is not None:
            print(f"Unlock JSON written to {args.unlock_out} — COMMIT it before running V3.")
        return 0
    if args.command == "v3":
        results = run_v3(args.root, unlock=args.unlock, report_out=args.report_out)
        keep = int(load_gates(Path(args.root) / "configs" / "gates.yaml")["v3"]["keep"])
        passed = [item for item in results if item[2]][:keep]
        print(f"V3 complete: {len(results)} evaluated, {len(passed)} kept (max {keep}).")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
