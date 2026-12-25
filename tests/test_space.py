from __future__ import annotations

from qlab.space import Config, all_configs


def test_count() -> None:
    configs = all_configs()
    assert all(isinstance(c, Config) for c in configs)
    ids = [c.id for c in configs]
    assert len(ids) == len(set(ids)) == 1008


def test_exclusions() -> None:
    configs = all_configs()
    for c in configs:
        if c.trigger == "nyorb":
            assert c.session not in {"london", "both"}
            assert c.session == "newyork"
        if c.trigger == "vwap":
            assert c.trend != "vwap"


def test_id_format() -> None:
    c = Config(
        trigger="donchian",
        trend="none",
        vol="none",
        session="both",
        tf="M15",
        sl=1.5,
        tp=1.5,
    )
    assert c.id == "donchian|none|none|both|M15|1.5|1.5"
