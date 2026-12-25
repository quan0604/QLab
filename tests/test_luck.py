from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qlab.engine import Outcomes
from qlab.luck import LuckResult, luck_threshold, permute_signal
from qlab.metrics import select_trades, summarize
from qlab.sessions import in_session
from qlab.space import Config


def _make_cfg(idx: int) -> Config:
    return Config(
        trigger=f"trig_{idx}",
        trend="none",
        vol="none",
        session="both",
        tf="H1",
        sl=1.5,
        tp=1.5,
    )


def _group_counts(sig: np.ndarray, times: pd.DatetimeIndex) -> dict[tuple[int, int], tuple[int, int]]:
    years = times.year.to_numpy()
    hours = times.hour.to_numpy()
    counts: dict[tuple[int, int], tuple[int, int]] = {}
    for y in np.unique(years):
        for h in np.unique(hours):
            mask = (years == y) & (hours == h)
            counts[(int(y), int(h))] = (
                int(np.sum(sig[mask] == 1)),
                int(np.sum(sig[mask] == -1)),
            )
    return counts


def test_preserves_year_hour_direction_counts() -> None:
    times = pd.date_range("2020-01-01 00:00", periods=400, freq="h", tz="UTC")
    rng = np.random.default_rng(42)
    sig = rng.choice([-1, 0, 0, 0, 1], size=len(times)).astype(np.int8)

    perm = permute_signal(sig, times, np.random.default_rng(7))
    assert perm.dtype == np.int8
    assert len(perm) == len(sig)
    assert _group_counts(perm, times) == _group_counts(sig, times)
    # Must actually shuffle positions with high probability
    assert not np.array_equal(perm, sig)


def test_reproducible_with_same_seed() -> None:
    times = pd.date_range("2020-01-01 00:00", periods=1000, freq="h", tz="UTC")
    rng = np.random.default_rng(1)
    r_long = rng.normal(0.0, 1.0, size=len(times))
    r_short = rng.normal(0.0, 1.0, size=len(times))
    outcomes = Outcomes(
        bar_time=times,
        entry_time=times,
        r_long=r_long,
        r_short=r_short,
        exit_long=times + pd.Timedelta(minutes=30),
        exit_short=times + pd.Timedelta(minutes=30),
    )
    configs = [_make_cfg(i) for i in range(3)]
    out_map = {(c.tf, c.sl, c.tp): outcomes for c in configs}
    sig_map = {
        c.id: rng.choice([-1, 0, 1], size=len(times), p=[0.2, 0.6, 0.2]).astype(np.int8)
        for c in configs
    }

    r1 = luck_threshold(configs, out_map, sig_map, n_perm=10, seed=123)
    r2 = luck_threshold(configs, out_map, sig_map, n_perm=10, seed=123)
    assert isinstance(r1, LuckResult)
    assert r1.p95_max_t == r2.p95_max_t
    assert r1.max_t_per_perm == r2.max_t_per_perm
    assert len(r1.max_t_per_perm) == 10


def test_planted_edge_exceeds_p95() -> None:
    # Build enough H1 bars (~250 days) so with max_per_day=2 we get >= 200 trades easily
    times = pd.date_range("2020-01-02 00:00", periods=6000, freq="h", tz="UTC")
    mask = in_session(times, "both")
    rng = np.random.default_rng(99)

    r_long = rng.choice([-1.0, 1.0], size=len(times)).astype(np.float64)
    r_short = rng.choice([-1.0, 1.0], size=len(times)).astype(np.float64)

    # Plant a strong edge with realistic variance on the exact bars where signal == 1
    sig = np.zeros(len(times), dtype=np.int8)
    session_idx = np.where(mask)[0]
    edge_idx = session_idx[::5]
    sig[edge_idx] = 1
    r_long[edge_idx] = rng.choice([0.6, 1.5], size=len(edge_idx))

    outcomes = Outcomes(
        bar_time=times,
        entry_time=times,
        r_long=r_long,
        r_short=r_short,
        exit_long=times + pd.Timedelta(minutes=30),
        exit_short=times + pd.Timedelta(minutes=30),
    )
    cfg = _make_cfg(0)
    out_map = {(cfg.tf, cfg.sl, cfg.tp): outcomes}
    sig_map = {cfg.id: (sig, mask)}

    actual = summarize(select_trades(sig, outcomes, mask))
    assert actual.n >= 200

    res = luck_threshold([cfg], out_map, sig_map, n_perm=30, seed=0)
    assert actual.t > res.p95_max_t


def test_pure_noise_20_configs_does_not_exceed_p95() -> None:
    times = pd.date_range("2020-01-02 00:00", periods=4000, freq="h", tz="UTC")
    mask = in_session(times, "both")
    rng = np.random.default_rng(7)

    # Symmetric pure noise outcomes (expected R = 0)
    r_long = rng.normal(0.0, 1.0, size=len(times))
    r_short = rng.normal(0.0, 1.0, size=len(times))
    outcomes = Outcomes(
        bar_time=times,
        entry_time=times,
        r_long=r_long,
        r_short=r_short,
        exit_long=times + pd.Timedelta(minutes=30),
        exit_short=times + pd.Timedelta(minutes=30),
    )
    configs = [_make_cfg(i) for i in range(20)]
    out_map = {(c.tf, c.sl, c.tp): outcomes for c in configs}
    sig_map = {
        c.id: (
            rng.choice([-1, 0, 1], size=len(times), p=[0.25, 0.5, 0.25]).astype(np.int8),
            mask,
        )
        for c in configs
    }

    res = luck_threshold(configs, out_map, sig_map, n_perm=20, seed=0)
    for c in configs:
        sig, m = sig_map[c.id]
        st = summarize(select_trades(sig, outcomes, m))
        if st.n >= 200:
            assert st.t <= res.p95_max_t
