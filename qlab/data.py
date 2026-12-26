from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

REQUIRED_COLUMNS = ("time", "open", "high", "low", "close", "tick_volume")
MAX_VALIDATION_IDS = 20
M1_RELATIVE_PATH = Path("data") / "m1.parquet"
VALID_DAILY_BREAK_HOURS_UTC = frozenset({21, 22})
_DAILY_BREAK_MIN_MINUTES = 45
_DAILY_BREAK_MAX_MINUTES = 75
_GAP_ALERT_MINUTES = 5
_WEEKEND_MIN_MINUTES = 24 * 60

_DISCOVERY_START = pd.Timestamp("2021-01-01", tz="UTC")
_DISCOVERY_END = pd.Timestamp("2024-01-01", tz="UTC")
_VALIDATION_START = pd.Timestamp("2024-01-01", tz="UTC")
_VALIDATION_END = pd.Timestamp("2026-01-01", tz="UTC")
_HOLDOUT_START = pd.Timestamp("2026-01-01", tz="UTC")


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


@dataclass(frozen=True)
class QualityReport:
    rows: int
    first: pd.Timestamp
    last: pd.Timestamp
    duplicates: int
    gaps: list[tuple[pd.Timestamp, pd.Timestamp, int]]
    daily_break_hour_utc: int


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

    commit = payload.get("commit")
    if not isinstance(commit, str) or not commit.strip():
        raise LockedSplit("Unlock JSON must contain a non-empty string key 'commit'.")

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


def _detect_daily_break_and_gaps(
    times: pd.Series,
) -> tuple[int, list[tuple[pd.Timestamp, pd.Timestamp, int]]]:
    diffs_min = times.diff().dt.total_seconds() / 60.0
    gap_positions = diffs_min[diffs_min > _GAP_ALERT_MINUTES].index

    break_hours: Counter[int] = Counter()
    raw_gaps: list[tuple[pd.Timestamp, pd.Timestamp, int, int, bool]] = []

    for pos in gap_positions:
        prev_ts = times.iloc[pos - 1]
        curr_ts = times.iloc[pos]
        diff_min = int(round(diffs_min.iloc[pos]))
        missing_min = max(0, diff_min - 1)
        is_weekend = diff_min >= _WEEKEND_MIN_MINUTES or (
            prev_ts.dayofweek == 4 and curr_ts.dayofweek == 6
        )
        is_daily_break = _DAILY_BREAK_MIN_MINUTES <= diff_min <= _DAILY_BREAK_MAX_MINUTES
        if is_daily_break:
            # Round break start to nearest hour so brokers closing at 20:56-20:59 (summer)
            # map cleanly to 21 UTC and 21:56-21:59 (winter) map cleanly to 22 UTC.
            break_start_hour = (prev_ts + pd.Timedelta(minutes=30)).hour
            break_hours[break_start_hour] += 1
        else:
            break_start_hour = -1
        raw_gaps.append((prev_ts, curr_ts, missing_min, break_start_hour, is_weekend))

    if not break_hours:
        raise ValueError(
            "Could not detect daily_break_hour_utc (expected a 45-75 min daily break in UTC hours {21, 22})."
        )

    daily_break_hour_utc = break_hours.most_common(1)[0][0]
    if daily_break_hour_utc not in VALID_DAILY_BREAK_HOURS_UTC:
        raise ValueError(
            f"Invalid daily_break_hour_utc={daily_break_hour_utc}; "
            f"expected one of {sorted(VALID_DAILY_BREAK_HOURS_UTC)}. Check source_tz."
        )

    gaps: list[tuple[pd.Timestamp, pd.Timestamp, int]] = []
    for prev_ts, curr_ts, missing_min, break_start_hour, is_weekend in raw_gaps:
        if is_weekend:
            continue
        if break_start_hour in VALID_DAILY_BREAK_HOURS_UTC:
            continue
        gaps.append((prev_ts, curr_ts, missing_min))

    return daily_break_hour_utc, gaps


def ingest(csv: Path, source_tz: str, root: Path) -> QualityReport:
    csv_path = Path(csv)
    if not csv_path.is_file():
        raise FileNotFoundError(f"M1 CSV file not found: {csv_path}")

    df = pd.read_csv(csv_path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"M1 CSV missing required columns: {missing}")

    if df.empty:
        raise ValueError("M1 CSV is empty.")

    df = df.loc[:, list(REQUIRED_COLUMNS)].copy()

    for col in ("open", "high", "low", "close", "tick_volume"):
        df[col] = pd.to_numeric(df[col], errors="raise")

    if (df["high"] < df["low"]).any():
        bad_count = int((df["high"] < df["low"]).sum())
        raise ValueError(f"Invalid OHLC rows where high < low: {bad_count}")

    parsed = pd.to_datetime(df["time"])
    if parsed.isna().any():
        raise ValueError("M1 CSV contains invalid or unparseable timestamps.")

    tz = ZoneInfo(source_tz)
    if parsed.dt.tz is None:
        parsed = parsed.dt.tz_localize(tz, nonexistent="raise", ambiguous="raise")
    df["time"] = parsed.dt.tz_convert("UTC")

    if (df["time"] >= _HOLDOUT_START).any():
        raise ValueError(
            "Holdout 2026 data (time >= 2026-01-01 UTC) is forbidden during ingest."
        )

    duplicates = int(df["time"].duplicated().sum())
    if duplicates > 0:
        raise ValueError(f"Duplicate timestamps detected in M1 CSV: {duplicates}")

    df = df.sort_values("time", kind="mergesort").reset_index(drop=True)
    daily_break_hour_utc, gaps = _detect_daily_break_and_gaps(df["time"])

    out_path = Path(root) / M1_RELATIVE_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)

    return QualityReport(
        rows=len(df),
        first=df["time"].iloc[0],
        last=df["time"].iloc[-1],
        duplicates=duplicates,
        gaps=gaps,
        daily_break_hour_utc=daily_break_hour_utc,
    )
