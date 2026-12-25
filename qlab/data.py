from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("time", "open", "high", "low", "close", "tick_volume")
MAX_VALIDATION_IDS = 20
M1_RELATIVE_PATH = Path("data") / "m1.parquet"

_DISCOVERY_START = pd.Timestamp("2018-01-01", tz="UTC")
_DISCOVERY_END = pd.Timestamp("2023-01-01", tz="UTC")
_VALIDATION_START = pd.Timestamp("2023-01-01", tz="UTC")
_VALIDATION_END = pd.Timestamp("2026-01-01", tz="UTC")


class Split(Enum):
    DISCOVERY = "discovery"
    VALIDATION = "validation"
    HOLDOUT = "holdout"


class LockedSplit(Exception):
    """Raised when attempting to load a locked data split or invalid unlock."""


@dataclass(frozen=True)
class Bars:
    m1: pd.DataFrame
    trade_start: pd.Timestamp
    trade_end: pd.Timestamp


def _validate_unlock(unlock: Path | None) -> list[str]:
    if unlock is None:
        raise LockedSplit("Validation split requires an unlock JSON file.")

    unlock_path = Path(unlock)
    if not unlock_path.is_file():
        raise LockedSplit(f"Unlock file not found: {unlock_path}")

    try:
        payload = json.loads(unlock_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LockedSplit(f"Invalid unlock JSON: {exc}") from exc

    if not isinstance(payload, dict) or "ids" not in payload:
        raise LockedSplit("Unlock JSON must be an object containing key 'ids'.")

    ids = payload["ids"]
    if not isinstance(ids, list) or len(ids) == 0:
        raise LockedSplit("Unlock 'ids' must be a non-empty list.")

    if len(ids) > MAX_VALIDATION_IDS:
        raise LockedSplit(
            f"Unlock 'ids' has {len(ids)} entries; maximum allowed is {MAX_VALIDATION_IDS}."
        )

    if not all(isinstance(item, str) and bool(item.strip()) for item in ids):
        raise LockedSplit("Every unlock ID must be a non-empty string.")

    return ids


def _read_m1(root: Path) -> pd.DataFrame:
    m1_path = Path(root) / M1_RELATIVE_PATH
    if not m1_path.is_file():
        raise FileNotFoundError(f"M1 data file not found: {m1_path}")

    df = pd.read_parquet(m1_path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"M1 data missing required columns: {missing}")

    df = df.loc[:, list(REQUIRED_COLUMNS)].copy()
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("time", kind="mergesort").reset_index(drop=True)
    return df


def load(split: Split, root: Path, unlock: Path | None = None) -> Bars:
    if split is Split.HOLDOUT:
        raise LockedSplit("Holdout 2026 split is permanently locked in this plan.")

    if split is Split.DISCOVERY:
        trade_start, trade_end = _DISCOVERY_START, _DISCOVERY_END
    elif split is Split.VALIDATION:
        _validate_unlock(unlock)
        trade_start, trade_end = _VALIDATION_START, _VALIDATION_END
    else:
        raise ValueError(f"Unknown split: {split!r}")

    m1 = _read_m1(root)
    m1 = m1.loc[m1["time"] < trade_end].reset_index(drop=True)
    return Bars(m1=m1, trade_start=trade_start, trade_end=trade_end)
