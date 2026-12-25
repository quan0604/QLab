from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from qlab.data import Bars, LockedSplit, Split, load

EXPECTED_COLS = ["time", "open", "high", "low", "close", "tick_volume"]


def ts(value: str) -> pd.Timestamp:
    return pd.Timestamp(value, tz="UTC")


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    # Daily bars covering 2017-10-01 .. 2026-03-01 UTC (warmup, discovery, validation, holdout)
    times = pd.date_range("2017-10-01", "2026-03-01", freq="D", tz="UTC")
    n = len(times)
    df = pd.DataFrame(
        {
            "time": times,
            "open": [2000.0 + i * 0.1 for i in range(n)],
            "high": [2001.0 + i * 0.1 for i in range(n)],
            "low": [1999.0 + i * 0.1 for i in range(n)],
            "close": [2000.5 + i * 0.1 for i in range(n)],
            "tick_volume": [100] * n,
        }
    )
    df.to_parquet(data_dir / "m1.parquet", index=False)
    return tmp_path


def _write_unlock(path: Path, ids: list[str], commit: str = "abc123") -> Path:
    path.write_text(json.dumps({"ids": ids, "commit": commit}), encoding="utf-8")
    return path


def test_discovery_has_no_future(data_root: Path) -> None:
    bars = load(Split.DISCOVERY, data_root)
    assert isinstance(bars, Bars)
    assert list(bars.m1.columns) == EXPECTED_COLS
    assert bars.trade_start == ts("2018-01-01")
    assert bars.trade_end == ts("2023-01-01")
    assert bars.m1["time"].dt.tz is not None
    assert str(bars.m1["time"].dt.tz) == "UTC"
    assert bars.m1["time"].is_monotonic_increasing
    assert bars.m1["time"].min() < ts("2018-01-01")
    assert bars.m1["time"].max() < ts("2023-01-01")


def test_holdout_always_locked(data_root: Path, tmp_path: Path) -> None:
    valid_unlock = _write_unlock(tmp_path / "unlock_1.json", ["combo_1"])
    for unlock in (None, valid_unlock, tmp_path / "nonexistent.json"):
        with pytest.raises(LockedSplit):
            load(Split.HOLDOUT, data_root, unlock=unlock)


def test_validation_needs_unlock(data_root: Path) -> None:
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=None)


def test_validation_unlock_max_20(data_root: Path, tmp_path: Path) -> None:
    ids_21 = [f"combo_{i}" for i in range(21)]
    unlock_21 = _write_unlock(tmp_path / "unlock_21.json", ids_21)
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=unlock_21)


@pytest.mark.parametrize("count", [1, 20])
def test_validation_valid_unlock_has_no_2026(
    data_root: Path, tmp_path: Path, count: int
) -> None:
    ids = [f"combo_{i}" for i in range(count)]
    unlock = _write_unlock(tmp_path / f"unlock_{count}.json", ids)
    bars = load(Split.VALIDATION, data_root, unlock=unlock)
    assert isinstance(bars, Bars)
    assert list(bars.m1.columns) == EXPECTED_COLS
    assert bars.trade_start == ts("2023-01-01")
    assert bars.trade_end == ts("2026-01-01")
    assert bars.m1["time"].dt.tz is not None
    assert str(bars.m1["time"].dt.tz) == "UTC"
    assert bars.m1["time"].is_monotonic_increasing
    assert bars.m1["time"].min() < ts("2023-01-01")
    assert bars.m1["time"].max() < ts("2026-01-01")


def test_validation_rejects_empty_or_invalid_unlock(
    data_root: Path, tmp_path: Path
) -> None:
    # Missing file
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=tmp_path / "missing.json")

    # Empty list
    empty_unlock = _write_unlock(tmp_path / "empty.json", [])
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=empty_unlock)

    # Corrupted JSON
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=bad_json)

    # Wrong schema (missing "ids")
    wrong_schema = tmp_path / "wrong.json"
    wrong_schema.write_text(json.dumps({"commit": "abc123"}), encoding="utf-8")
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=wrong_schema)

    # Blank ID entry
    blank_id = _write_unlock(tmp_path / "blank.json", ["   "])
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=blank_id)


def test_validation_requires_commit_in_unlock(data_root: Path, tmp_path: Path) -> None:
    # Missing "commit" key
    no_commit = tmp_path / "no_commit.json"
    no_commit.write_text(json.dumps({"ids": ["combo_1"]}), encoding="utf-8")
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=no_commit)

    # Empty or whitespace-only "commit"
    empty_commit = _write_unlock(tmp_path / "empty_commit.json", ["combo_1"], commit="   ")
    with pytest.raises(LockedSplit):
        load(Split.VALIDATION, data_root, unlock=empty_commit)


def test_gates_yaml_matches_plan() -> None:
    gates_path = Path(__file__).resolve().parent.parent / "configs" / "gates.yaml"
    assert gates_path.is_file()
    data = yaml.safe_load(gates_path.read_text(encoding="utf-8"))
    assert data == {
        "v1": {
            "n": 200,
            "pf": 1.15,
            "e": 0.08,
            "years_positive": 3,
            "t_gt_luck_p95": True,
        },
        "v2": {
            "neighbor_share": 0.70,
            "cost_mult": 1.5,
            "total_without_best_year_gt": 0.0,
            "corr_group": 0.7,
            "keep": 20,
        },
        "v3": {
            "pf": 1.20,
            "e": 0.08,
            "years_positive": 2,
            "max_dd": 0.15,
            "keep": 3,
        },
    }
