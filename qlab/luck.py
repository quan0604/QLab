from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np
import pandas as pd

from qlab.engine import Outcomes
from qlab.metrics import select_trades, summarize
from qlab.sessions import in_session
from qlab.space import Config

_MIN_TRADES_FOR_MAX_T = 200


@dataclass(frozen=True)
class LuckResult:
    p95_max_t: float
    max_t_per_perm: list[float]


def _year_hour_groups(times: pd.DatetimeIndex) -> list[np.ndarray]:
    if len(times) == 0:
        return []
    valid_pos = np.flatnonzero(times.notna())
    if len(valid_pos) == 0:
        return []
    valid_times = times[valid_pos]
    keys = valid_times.year.to_numpy(dtype=np.int64) * 100 + valid_times.hour.to_numpy(
        dtype=np.int64
    )
    order = np.argsort(keys, kind="mergesort")
    sorted_keys = keys[order]
    sorted_pos = valid_pos[order]
    split_pts = np.flatnonzero(np.diff(sorted_keys)) + 1
    return np.split(sorted_pos, split_pts)


def _permute_with_groups(
    signal: np.ndarray, groups: list[np.ndarray], rng: np.random.Generator
) -> np.ndarray:
    out = np.zeros(len(signal), dtype=np.int8)
    for idxs in groups:
        sig_g = signal[idxs]
        n_long = int(np.sum(sig_g > 0))
        n_short = int(np.sum(sig_g < 0))
        total = n_long + n_short
        if total == 0:
            continue
        chosen = rng.choice(idxs, size=total, replace=False)
        if n_long > 0:
            out[chosen[:n_long]] = 1
        if n_short > 0:
            out[chosen[n_long:]] = -1
    return out


def permute_signal(
    signal: np.ndarray, bar_time: pd.DatetimeIndex, rng: np.random.Generator
) -> np.ndarray:
    sig = np.asarray(signal, dtype=np.int8)
    if len(sig) != len(bar_time):
        raise ValueError("signal and bar_time must have the same length.")
    groups = _year_hour_groups(bar_time)
    return _permute_with_groups(sig, groups, rng)


def _lookup_outcome(cfg: Config, outcomes: Mapping) -> Outcomes:
    if cfg.id in outcomes:
        return outcomes[cfg.id]
    key = (cfg.tf, cfg.sl, cfg.tp)
    if key in outcomes:
        return outcomes[key]
    raise KeyError(f"Outcomes not found for config {cfg.id!r} or key {key!r}.")


def luck_threshold(
    configs: list[Config],
    outcomes: Mapping,
    signals: Mapping,
    n_perm: int = 100,
    seed: int = 0,
) -> LuckResult:
    if n_perm < 1:
        raise ValueError(f"n_perm must be >= 1, got {n_perm}.")

    rng = np.random.default_rng(seed)
    group_cache: dict[int, list[np.ndarray]] = {}
    prepared: list[tuple[Outcomes, np.ndarray, np.ndarray, list[np.ndarray]]] = []

    for cfg in configs:
        out = _lookup_outcome(cfg, outcomes)
        sig_entry = signals[cfg.id]
        if isinstance(sig_entry, tuple):
            sig_arr, sess_mask = sig_entry
            sig = np.asarray(sig_arr, dtype=np.int8)
            mask = np.asarray(sess_mask, dtype=bool)
        else:
            sig = np.asarray(sig_entry, dtype=np.int8)
            valid_et = np.asarray(out.entry_time.notna(), dtype=bool)
            mask = np.zeros(len(out.entry_time), dtype=bool)
            if np.any(valid_et):
                mask[valid_et] = in_session(out.entry_time[valid_et], cfg.session)

        cache_key = id(out.entry_time)
        if cache_key not in group_cache:
            group_cache[cache_key] = _year_hour_groups(out.entry_time)
        prepared.append((out, sig, mask, group_cache[cache_key]))

    max_t_per_perm: list[float] = []
    for _ in range(n_perm):
        best_t = float("-inf")
        found = False
        for out, sig, mask, groups in prepared:
            perm_sig = _permute_with_groups(sig, groups, rng)
            trades = select_trades(perm_sig, out, mask)
            stats = summarize(trades)
            if stats.n >= _MIN_TRADES_FOR_MAX_T:
                found = True
                if stats.t > best_t:
                    best_t = stats.t
        max_t_per_perm.append(float(best_t) if found else 0.0)

    p95 = float(np.percentile(max_t_per_perm, 95))
    return LuckResult(p95_max_t=p95, max_t_per_perm=max_t_per_perm)
