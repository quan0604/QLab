from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from qlab.data import QualityReport, Split, ingest, load


def _make_m1_df(
    start_utc: str = "2022-01-03 00:00",
    days: int = 3,
    break_hour_utc: int = 22,
    extra_drop: list[pd.Timestamp] | None = None,
    source_tz: str = "UTC",
) -> pd.DataFrame:
    """Build synthetic M1 bars with a 60-minute daily break at `break_hour_utc`."""
    frames = []
    start = pd.Timestamp(start_utc, tz="UTC")
    end = start + pd.Timedelta(days=days)
    times = pd.date_range(start, end, freq="min", inclusive="left", tz="UTC")

    # Drop the 60-minute daily break window [break_hour_utc:00, break_hour_utc+1:00)
    mask = times.hour != break_hour_utc
    times = times[mask]

    if extra_drop:
        drop_set = set(extra_drop)
        times = times[~times.isin(drop_set)]

    local_times = times.tz_convert(source_tz).tz_localize(None)
    n = len(local_times)
    df = pd.DataFrame(
        {
            "time": local_times.strftime("%Y-%m-%d %H:%M:%S"),
            "open": [1800.0 + i * 0.01 for i in range(n)],
            "high": [1800.5 + i * 0.01 for i in range(n)],
            "low": [1799.5 + i * 0.01 for i in range(n)],
            "close": [1800.2 + i * 0.01 for i in range(n)],
            "tick_volume": [50] * n,
        }
    )
    return df


def _write_csv(df: pd.DataFrame, path: Path) -> Path:
    df.to_csv(path, index=False)
    return path


def test_ingest_rejects_duplicates(tmp_path: Path) -> None:
    df = _make_m1_df(days=2, break_hour_utc=22)
    dup_df = pd.concat([df, df.iloc[[10]]], ignore_index=True)
    csv_path = _write_csv(dup_df, tmp_path / "dup.csv")

    with pytest.raises(ValueError, match="(?i)duplicate"):
        ingest(csv_path, "UTC", tmp_path / "proj")


def test_ingest_rejects_2026(tmp_path: Path) -> None:
    df = _make_m1_df(start_utc="2025-12-30 00:00", days=3, break_hour_utc=22)
    csv_path = _write_csv(df, tmp_path / "has_2026.csv")

    with pytest.raises(ValueError, match="2026"):
        ingest(csv_path, "UTC", tmp_path / "proj")


def test_ingest_detects_gap_over_5min(tmp_path: Path) -> None:
    # Drop 10 minutes inside the London session (2022-01-04 10:01 .. 10:10 UTC)
    gap_mins = list(
        pd.date_range("2022-01-04 10:01", "2022-01-04 10:10", freq="min", tz="UTC")
    )
    df = _make_m1_df(days=3, break_hour_utc=22, extra_drop=gap_mins)
    csv_path = _write_csv(df, tmp_path / "gap.csv")

    report = ingest(csv_path, "UTC", tmp_path / "proj")
    assert isinstance(report, QualityReport)
    assert report.daily_break_hour_utc == 22
    assert len(report.gaps) == 1
    gap_start, gap_end, missing = report.gaps[0]
    assert gap_start == pd.Timestamp("2022-01-04 10:00", tz="UTC")
    assert gap_end == pd.Timestamp("2022-01-04 10:11", tz="UTC")
    assert missing == 10


def test_ingest_rejects_wrong_timezone(tmp_path: Path) -> None:
    # Data actually generated with break at 22:00 UTC, but labeled as America/New_York
    # so naive conversion shifts break to 03:00 UTC (wrong)
    df = _make_m1_df(days=2, break_hour_utc=22, source_tz="UTC")
    csv_path = _write_csv(df, tmp_path / "wrong_tz.csv")

    with pytest.raises(ValueError, match="daily_break_hour_utc"):
        ingest(csv_path, "America/New_York", tmp_path / "proj")

    # Data with break at 19:00 UTC even when passed as UTC
    df_19 = _make_m1_df(days=2, break_hour_utc=19, source_tz="UTC")
    csv_19 = _write_csv(df_19, tmp_path / "break_19.csv")

    with pytest.raises(ValueError, match="daily_break_hour_utc"):
        ingest(csv_19, "UTC", tmp_path / "proj")


def test_ingest_valid_writes_parquet_and_roundtrips_with_load(tmp_path: Path) -> None:
    # Generate data with daily break at 22:00 UTC, serialized in Etc/GMT-2 (UTC+2)
    df = _make_m1_df(days=3, break_hour_utc=22, source_tz="Etc/GMT-2")
    csv_path = _write_csv(df, tmp_path / "valid.csv")
    root = tmp_path / "proj"

    report = ingest(csv_path, "Etc/GMT-2", root)
    assert isinstance(report, QualityReport)
    assert report.rows == len(df)
    assert report.duplicates == 0
    assert report.gaps == []
    assert report.daily_break_hour_utc == 22
    assert report.first == pd.Timestamp("2022-01-03 00:00", tz="UTC")
    assert report.last == pd.Timestamp("2022-01-05 23:59", tz="UTC")
    assert (root / "data" / "m1.parquet").is_file()

    bars = load(Split.DISCOVERY, root)
    assert len(bars.m1) == len(df)
    assert str(bars.m1["time"].dt.tz) == "UTC"
    assert bars.m1["time"].iloc[0] == report.first
    assert bars.m1["time"].iloc[-1] == report.last
    assert bars.m1["time"].is_monotonic_increasing


def test_ingest_rejects_invalid_ohlc(tmp_path: Path) -> None:
    df = _make_m1_df(days=2, break_hour_utc=22)
    df.loc[5, "high"] = 1790.0
    df.loc[5, "low"] = 1800.0
    csv_path = _write_csv(df, tmp_path / "bad_ohlc.csv")

    with pytest.raises(ValueError, match="(?i)ohlc|high"):
        ingest(csv_path, "UTC", tmp_path / "proj")


def test_ingest_handles_early_2057_summer_break_utc(tmp_path: Path) -> None:
    # Exness summer XAUUSD closes at 20:57 UTC and reopens at 22:01 UTC (64 min break)
    rows = []
    for day in ("2022-07-05", "2022-07-06"):
        t_all = pd.date_range(f"{day} 00:00", f"{day} 23:59", freq="1min", tz="UTC")
        keep = (t_all <= pd.Timestamp(f"{day} 20:57", tz="UTC")) | (
            t_all >= pd.Timestamp(f"{day} 22:01", tz="UTC")
        )
        for ts in t_all[keep]:
            rows.append(
                {
                    "time": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "open": 1800.0,
                    "high": 1800.5,
                    "low": 1799.5,
                    "close": 1800.0,
                    "tick_volume": 50,
                }
            )
    csv_path = _write_csv(pd.DataFrame(rows), tmp_path / "exness_summer.csv")
    report = ingest(csv_path, "UTC", tmp_path / "proj")
    assert report.daily_break_hour_utc == 21
    assert report.gaps == []
