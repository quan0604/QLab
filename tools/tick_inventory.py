#!/usr/bin/env python3
"""Streaming, bounded-memory inventory for an explicitly described tick CSV.

Input schema and timezone are caller supplied. Exact duplicate counting uses
temporary external-sort runs; the raw input file is opened read-only.
"""
from __future__ import annotations

import argparse
import csv
import contextlib
import datetime as dt
import heapq
import json
import math
import os
import random
import sqlite3
import struct
import sys
import tempfile
from typing import Any, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from parity_schema import InvalidData, parse_time_ms

UTC = dt.timezone.utc
EPOCH = dt.datetime(1970, 1, 1, tzinfo=UTC)
KEY_BYTES = struct.Struct(">qdd").size
DEFAULT_CHUNK_RECORDS = 100_000
DEFAULT_RESERVOIR_SIZE = 200_000
GAP_SAMPLE_LIMIT = 100
DUPLICATE_FAN_IN = 64
DAILY_BUFFER_SIZE = 2_048
DAILY_REPORT_MEMORY_LIMIT = 10_000


def _canonical_path(path: str) -> str:
    """Canonicalize existing and not-yet-created paths, including symlinked parents."""
    return os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))


def _paths_alias(left: str, right: str) -> bool:
    if _canonical_path(left) == _canonical_path(right):
        return True
    # samefile also detects hard links, which do not share a canonical pathname.
    try:
        return os.path.exists(left) and os.path.exists(right) and os.path.samefile(left, right)
    except OSError:
        return False


def validate_output_paths(input_paths: list[str | None], output_paths: list[str | None]) -> None:
    """Reject aliases, existing outputs, and invalid parents before processing input."""
    inputs = [os.fspath(path) for path in input_paths if path]
    outputs = [os.fspath(path) for path in output_paths if path]
    for index, output in enumerate(outputs):
        for source in inputs:
            if _paths_alias(output, source):
                raise InvalidData(f"output path collides with an input: {output}")
        for other in outputs[:index]:
            if _paths_alias(output, other):
                raise InvalidData("output paths collide with each other")
    for output in outputs:
        parent = os.path.dirname(os.path.abspath(output))
        if not os.path.isdir(parent):
            raise InvalidData(f"output parent directory does not exist: {parent}")
        if os.path.lexists(output):
            raise InvalidData(f"output already exists; refusing to overwrite: {output}")


class _Reservoir:
    """Deterministic bounded Algorithm-R sample for one streaming distribution."""

    def __init__(self, capacity: int, seed: int) -> None:
        self.capacity = capacity
        self.seen = 0
        self.values: list[float] = []
        self.rng = random.Random(seed)

    def add(self, value: float) -> None:
        self.seen += 1
        if len(self.values) < self.capacity:
            self.values.append(value)
            return
        index = self.rng.randrange(self.seen)
        if index < self.capacity:
            self.values[index] = value


def _spread_distribution(*, total_samples: int, valid_count: int, positive_count: int,
                          zero_count: int, negative_count: int, invalid_samples: int,
                          quality: _Reservoir, eligible: _Reservoir) -> dict[str, Any]:
    def quantiles(reservoir: _Reservoir) -> tuple[dict[str, float | None], str, float]:
        ordered = sorted(reservoir.values)
        result = {f"p{int(q * 100)}": _quantile(ordered, q)
                  for q in (0.05, 0.25, 0.50, 0.75, 0.95, 0.99)}
        if reservoir.seen <= len(ordered):
            method = "exact; linear interpolation at q*(n-1)"
            rank_error = 0.0
        else:
            rank_error = min(1.0, math.sqrt(math.log(40.0) / (2 * len(ordered))))
            method = ("approximate deterministic Algorithm-R reservoir; linear interpolation at q*(n-1); "
                      f"95% DKW-style rank-error estimate <= {rank_error:.6f}; price error is not bounded")
        return result, method, rank_error

    quality_q, quality_method, quality_error = quantiles(quality)
    eligible_q, eligible_method, eligible_error = quantiles(eligible)
    return {
        "total_samples": total_samples,
        "valid_quote_samples": valid_count,
        "sample_count": valid_count,
        "positive_spread_count": positive_count,
        "zero_spread_count": zero_count,
        "negative_spread_count": negative_count,
        "invalid_samples": invalid_samples,
        "median": quality_q["p50"],
        "p5": quality_q["p5"], "p25": quality_q["p25"],
        "p75": quality_q["p75"], "p95": quality_q["p95"], "p99": quality_q["p99"],
        "reservoir_capacity": quality.capacity,
        "actual_sample_size": len(quality.values),
        "quantile_method": quality_method,
        "rank_error_95": quality_error,
        "quality_population": "all finite positive bid/ask pairs; zero and negative spreads are included",
        "spread_evidence_eligible": {
            "eligibility_rule": "strictly positive spread (ask - bid > 0); inventory does not establish formal evidence",
            "sample_count": eligible.seen,
            "median": eligible_q["p50"],
            "p5": eligible_q["p5"], "p25": eligible_q["p25"],
            "p75": eligible_q["p75"], "p95": eligible_q["p95"], "p99": eligible_q["p99"],
            "reservoir_capacity": eligible.capacity,
            "actual_sample_size": len(eligible.values),
            "quantile_method": eligible_method,
            "rank_error_95": eligible_error,
            "formal_verification": "NOT_ESTABLISHED_BY_INVENTORY",
        },
    }


def _to_ns(value: dt.datetime) -> int:
    utc = value.astimezone(UTC)
    delta = utc - EPOCH
    return ((delta.days * 86_400 + delta.seconds) * 1_000_000_000
            + delta.microseconds * 1_000)


def _localize_strict(value: dt.datetime, zone: ZoneInfo) -> dt.datetime:
    """Reject ambiguous/nonexistent local wall times instead of choosing a DST fold."""
    candidates: list[dt.datetime] = []
    for fold in (0, 1):
        aware = value.replace(tzinfo=zone, fold=fold)
        round_trip = aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
        if round_trip == value and all(aware.utcoffset() != item.utcoffset() for item in candidates):
            candidates.append(aware)
    if not candidates:
        raise ValueError("nonexistent local time")
    if len(candidates) > 1:
        raise ValueError("ambiguous local time (DST fold must be resolved in source data)")
    return candidates[0]


def parse_timestamp(raw: str, zone: ZoneInfo, time_format: str | None = None,
                    epoch_unit: str | None = None) -> tuple[int, dt.datetime]:
    text = raw.strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.isdecimal():
        if epoch_unit not in {"s", "ms", "us", "ns"}:
            raise ValueError("epoch timestamp requires explicit --epoch-unit")
        multiplier = {"s": 1_000_000_000, "ms": 1_000_000, "us": 1_000, "ns": 1}[epoch_unit]
        ns = int(text) * multiplier
        seconds, remainder = divmod(ns, 1_000_000_000)
        aware = EPOCH + dt.timedelta(seconds=seconds, microseconds=remainder // 1_000)
        return ns, aware
    if time_format:
        parsed = dt.datetime.strptime(text, time_format)
    else:
        parsed = dt.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
    if parsed.tzinfo is None:
        parsed = _localize_strict(parsed, zone)
    return _to_ns(parsed), parsed.astimezone(UTC)


def _iso_ns(ns: int) -> str:
    seconds, remainder = divmod(ns, 1_000_000_000)
    stamp = EPOCH + dt.timedelta(seconds=seconds)
    suffix = f".{remainder:09d}" if remainder else ""
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + suffix + "Z"


def _read_run(path: str) -> Iterator[bytes]:
    with open(path, "rb") as fh:
        while True:
            item = fh.read(KEY_BYTES)
            if not item:
                return
            if len(item) != KEY_BYTES:
                raise InvalidData("temporary duplicate-index run is truncated")
            yield item


def _merge_runs(paths: list[str], output: str) -> None:
    with open(output, "wb") as fh:
        for item in heapq.merge(*(_read_run(path) for path in paths)):
            fh.write(item)


def _reduce_runs(paths: list[str], temp_root: str, fan_in: int = 64) -> list[str]:
    level = 0
    current = paths
    while len(current) > fan_in:
        merged: list[str] = []
        for i in range(0, len(current), fan_in):
            group = current[i:i + fan_in]
            target = os.path.join(temp_root, f"final-{level}-{len(merged)}.bin")
            _merge_runs(group, target)
            merged.append(target)
            for path in group:
                os.remove(path)
        current = merged
        level += 1
    return current


def _count_sorted_duplicates(paths: list[str]) -> int:
    previous: bytes | None = None
    duplicates = 0
    for item in heapq.merge(*(_read_run(path) for path in paths)):
        if item == previous:
            duplicates += 1
        previous = item
    return duplicates


def _spill_keys(keys: list[bytes], temp_root: str, index: int) -> str:
    keys.sort()
    path = os.path.join(temp_root, f"keys-{index:08d}.bin")
    with open(path, "wb") as fh:
        for key in keys:
            fh.write(key)
    return path


def _parse_closures(path: str | None) -> list[tuple[int, int, str]]:
    if not path:
        return []
    intervals: list[tuple[int, int, str]] = []
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh, strict=True)
            required = {"start_utc_ms", "end_utc_ms", "description"}
            if not reader.fieldnames or set(h.strip() for h in reader.fieldnames) != required:
                raise InvalidData("market closure CSV schema: can cot start_utc_ms,end_utc_ms,description")
            for n, row in enumerate(reader, 2):
                try:
                    start = parse_time_ms((row.get("start_utc_ms") or "").strip()) * 1_000_000
                    end = parse_time_ms((row.get("end_utc_ms") or "").strip()) * 1_000_000
                except ValueError as exc:
                    raise InvalidData(f"market closure CSV dong {n}: {exc}") from exc
                if start >= end:
                    raise InvalidData(f"market closure CSV dong {n}: start must precede end")
                intervals.append((start, end, (row.get("description") or "").strip()))
    except (OSError, csv.Error) as exc:
        raise InvalidData(f"khong doc duoc market closure CSV: {exc}") from exc
    return sorted(intervals)


def _gap_classification(start: int, end: int, closures: list[tuple[int, int, str]]) -> str:
    overlaps = [(a, b) for a, b, _ in closures if a < end and b > start]
    if any(a <= start and b >= end for a, b in overlaps):
        return "DECLARED_MARKET_CLOSURE"
    if overlaps:
        return "OVERLAPS_DECLARED_CLOSURE_AND_UNVERIFIED"
    return "UNVERIFIED_GAP"


def _quantile(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values:
        return None
    index = q * (len(sorted_values) - 1)
    low = math.floor(index)
    high = math.ceil(index)
    if low == high:
        return sorted_values[low]
    fraction = index - low
    return sorted_values[low] * (1 - fraction) + sorted_values[high] * fraction


def inventory(*, path: str, timestamp_column: str, bid_column: str, ask_column: str,
              timezone_name: str, audit_from: str | None = None, audit_to: str | None = None,
              time_format: str | None = None, epoch_unit: str | None = None,
              gap_threshold_seconds: float, chunk_records: int = DEFAULT_CHUNK_RECORDS,
              reservoir_size: int = DEFAULT_RESERVOIR_SIZE, temp_dir: str | None = None,
              market_closures_csv: str | None = None,
              daily_output_csv: str | None = None) -> dict[str, Any]:
    validate_output_paths([path, market_closures_csv], [daily_output_csv])
    if chunk_records < 1 or reservoir_size < 1:
        raise InvalidData("chunk-records and reservoir-size must be positive")
    if not math.isfinite(gap_threshold_seconds) or gap_threshold_seconds <= 0:
        raise InvalidData("gap-threshold-seconds must be a positive finite number")
    if (audit_from is None) != (audit_to is None):
        raise InvalidData("audit window requires both --audit-from and --audit-to")
    try:
        zone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise InvalidData(f"timezone IANA khong hop le: {timezone_name}") from exc
    audit_start_ns = audit_end_ns = None
    if audit_from is not None and audit_to is not None:
        audit_start_ns = parse_time_ms(audit_from) * 1_000_000
        audit_end_ns = parse_time_ms(audit_to) * 1_000_000
        if audit_start_ns >= audit_end_ns:
            raise InvalidData("audit-from must precede audit-to")
    closures = _parse_closures(market_closures_csv)
    if temp_dir and not os.path.isdir(temp_dir):
        raise InvalidData("temp-dir must be an existing directory")

    total_rows = timestamp_count = audit_count = valid_quotes = invalid_samples = 0
    invalid_timestamps = invalid_quotes = malformed_rows = 0
    negative_spreads = zero_spreads = positive_spreads = 0
    audit_total_samples = audit_invalid_samples = audit_valid_quotes = 0
    audit_positive_spreads = audit_zero_spreads = audit_negative_spreads = 0
    audit_unassigned_invalid_samples = 0
    first_ns: int | None = None
    last_ns: int | None = None
    min_ns: int | None = None
    max_ns: int | None = None
    previous_ns: int | None = None
    reversals = 0
    gap_count = declared_gap_count = overlap_gap_count = unverified_gap_count = 0
    gap_total_seconds = 0.0
    gap_max_seconds = 0.0
    gap_samples: list[dict[str, Any]] = []
    full_spread_reservoir = _Reservoir(reservoir_size, 0xC0DEC0DE)
    audit_spread_reservoir = _Reservoir(reservoir_size, 0xA0D17)
    full_eligible_reservoir = _Reservoir(reservoir_size, 0xE11A1B1E)
    audit_eligible_reservoir = _Reservoir(reservoir_size, 0xA0D17E11)
    key_chunk: list[bytes] = []
    run_levels: list[list[str]] = []
    merge_counts: list[int] = []
    audit_from_ms = None if audit_start_ns is None else audit_start_ns // 1_000_000
    audit_to_ms = None if audit_end_ns is None else audit_end_ns // 1_000_000

    try:
        with tempfile.TemporaryDirectory(prefix="tick-inventory-", dir=temp_dir) as temp_root, \
                contextlib.closing(sqlite3.connect(os.path.join(temp_root, "daily-counts.sqlite3"))) as daily_db:
            daily_db.execute("PRAGMA cache_size = -2048")  # Bound SQLite page cache to about 2 MiB.
            daily_db.execute("PRAGMA temp_store = FILE")
            daily_db.execute("CREATE TABLE day_counts (day TEXT PRIMARY KEY, tick_count INTEGER NOT NULL)")
            daily_buffer: dict[str, int] = {}

            def flush_daily_buffer() -> None:
                if not daily_buffer:
                    return
                daily_db.executemany(
                    "INSERT INTO day_counts(day, tick_count) VALUES (?, ?) "
                    "ON CONFLICT(day) DO UPDATE SET tick_count = tick_count + excluded.tick_count",
                    daily_buffer.items(),
                )
                daily_buffer.clear()

            def add_key_run(run_path: str) -> None:
                level = 0
                while True:
                    if level == len(run_levels):
                        run_levels.append([])
                        merge_counts.append(0)
                    run_levels[level].append(run_path)
                    if len(run_levels[level]) < DUPLICATE_FAN_IN:
                        return
                    group = run_levels[level]
                    run_levels[level] = []
                    target = os.path.join(temp_root, f"merge-{level}-{merge_counts[level]}.bin")
                    merge_counts[level] += 1
                    _merge_runs(group, target)
                    for source_run in group:
                        os.remove(source_run)
                    run_path = target
                    level += 1

            try:
                fh = open(path, "r", encoding="utf-8-sig", newline="")
            except OSError as exc:
                raise InvalidData(f"tick CSV khong doc duoc: {exc}") from exc
            with fh:
                try:
                    reader = csv.DictReader(fh, strict=True)
                    headers = reader.fieldnames or []
                    if not headers or len(set(headers)) != len(headers):
                        raise InvalidData("tick CSV schema thieu header hoac co cot trung")
                    required = (timestamp_column, bid_column, ask_column)
                    missing = [name for name in required if name not in headers]
                    if missing:
                        raise InvalidData(f"tick CSV schema thieu cot duoc khai bao: {', '.join(missing)}")
                    for row in reader:
                        total_rows += 1
                        if None in row:
                            malformed_rows += 1
                            invalid_samples += 1
                            try:
                                malformed_ns, _ = parse_timestamp(
                                    (row.get(timestamp_column) or "").strip(), zone, time_format, epoch_unit)
                            except (ValueError, OverflowError):
                                audit_unassigned_invalid_samples += 1
                            else:
                                if audit_start_ns is not None and audit_start_ns <= malformed_ns < audit_end_ns:
                                    audit_total_samples += 1
                                    audit_invalid_samples += 1
                            continue
                        raw_timestamp = (row.get(timestamp_column) or "").strip()
                        try:
                            stamp_ns, stamp_utc = parse_timestamp(raw_timestamp, zone, time_format, epoch_unit)
                        except (ValueError, OverflowError):
                            invalid_timestamps += 1
                            invalid_samples += 1
                            audit_unassigned_invalid_samples += 1
                            continue
                        timestamp_count += 1
                        first_ns = stamp_ns if first_ns is None else first_ns
                        last_ns = stamp_ns
                        min_ns = stamp_ns if min_ns is None else min(min_ns, stamp_ns)
                        max_ns = stamp_ns if max_ns is None else max(max_ns, stamp_ns)
                        day_key = stamp_utc.astimezone(zone).date().isoformat()
                        daily_buffer[day_key] = daily_buffer.get(day_key, 0) + 1
                        if len(daily_buffer) >= DAILY_BUFFER_SIZE:
                            flush_daily_buffer()
                        in_audit = audit_start_ns is not None and audit_start_ns <= stamp_ns < audit_end_ns
                        if in_audit:
                            audit_count += 1
                            audit_total_samples += 1
                        if previous_ns is not None:
                            if stamp_ns < previous_ns:
                                reversals += 1
                            elif stamp_ns - previous_ns > gap_threshold_seconds * 1_000_000_000:
                                start_ns = previous_ns
                                end_ns = stamp_ns
                                gap_seconds = (end_ns - start_ns) / 1_000_000_000
                                classification = _gap_classification(start_ns, end_ns, closures)
                                gap_count += 1
                                gap_total_seconds += gap_seconds
                                gap_max_seconds = max(gap_max_seconds, gap_seconds)
                                if classification == "DECLARED_MARKET_CLOSURE":
                                    declared_gap_count += 1
                                elif classification == "OVERLAPS_DECLARED_CLOSURE_AND_UNVERIFIED":
                                    overlap_gap_count += 1
                                else:
                                    unverified_gap_count += 1
                                if len(gap_samples) < GAP_SAMPLE_LIMIT:
                                    gap_samples.append({
                                        "from_utc": _iso_ns(start_ns), "to_utc": _iso_ns(end_ns),
                                        "seconds": gap_seconds, "classification": classification,
                                    })
                        previous_ns = stamp_ns

                        try:
                            bid = float((row.get(bid_column) or "").strip())
                            ask = float((row.get(ask_column) or "").strip())
                            if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask <= 0:
                                raise ValueError("invalid quote")
                        except (ValueError, TypeError):
                            invalid_quotes += 1
                            invalid_samples += 1
                            if in_audit:
                                audit_invalid_samples += 1
                            continue
                        valid_quotes += 1
                        if in_audit:
                            audit_valid_quotes += 1
                        spread = ask - bid
                        if spread < 0:
                            negative_spreads += 1
                            if in_audit:
                                audit_negative_spreads += 1
                        elif spread == 0:
                            zero_spreads += 1
                            if in_audit:
                                audit_zero_spreads += 1
                        else:
                            positive_spreads += 1
                            if in_audit:
                                audit_positive_spreads += 1
                            full_eligible_reservoir.add(spread)
                            if in_audit:
                                audit_eligible_reservoir.add(spread)
                        full_spread_reservoir.add(spread)
                        if in_audit:
                            audit_spread_reservoir.add(spread)
                        key_chunk.append(struct.pack(">qdd", stamp_ns, bid, ask))
                        if len(key_chunk) >= chunk_records:
                            add_key_run(_spill_keys(key_chunk, temp_root, total_rows))
                            key_chunk = []
                except csv.Error as exc:
                    raise InvalidData(f"tick CSV malformed quoting near line {reader.line_num}: {exc}") from exc
            if key_chunk:
                add_key_run(_spill_keys(key_chunk, temp_root, total_rows))
            flush_daily_buffer()
            daily_db.commit()
            key_runs = [run for level_runs in run_levels for run in level_runs]
            key_runs = _reduce_runs(key_runs, temp_root)
            exact_duplicates = _count_sorted_duplicates(key_runs) if key_runs else 0

            daily_bucket_count = int(daily_db.execute("SELECT COUNT(*) FROM day_counts").fetchone()[0])
            daily_detail_included = daily_bucket_count <= DAILY_REPORT_MEMORY_LIMIT
            day_counts = (dict(daily_db.execute("SELECT day, tick_count FROM day_counts ORDER BY day"))
                          if daily_detail_included else None)
            if daily_output_csv:
                with open(daily_output_csv, "x", encoding="utf-8", newline="") as day_fh:
                    writer = csv.writer(day_fh, lineterminator="\n")
                    writer.writerow(("date", "tick_count"))
                    cursor = daily_db.execute("SELECT day, tick_count FROM day_counts ORDER BY day")
                    while batch := cursor.fetchmany(4_096):
                        writer.writerows(batch)

            full_spread_stats = _spread_distribution(
                total_samples=total_rows, valid_count=valid_quotes, positive_count=positive_spreads,
                zero_count=zero_spreads, negative_count=negative_spreads, invalid_samples=invalid_samples,
                quality=full_spread_reservoir, eligible=full_eligible_reservoir)
            audit_spread_stats = (_spread_distribution(
                total_samples=audit_total_samples, valid_count=audit_valid_quotes,
                positive_count=audit_positive_spreads, zero_count=audit_zero_spreads,
                negative_count=audit_negative_spreads, invalid_samples=audit_invalid_samples,
                quality=audit_spread_reservoir, eligible=audit_eligible_reservoir)
                if audit_start_ns is not None else None)
            full_spread_stats["unassigned_invalid_samples"] = 0
            if audit_spread_stats is not None:
                audit_spread_stats["unassigned_invalid_samples"] = audit_unassigned_invalid_samples

            return {
                "schema_version": 1,
                "status": "INVENTORY_ONLY",
                "source_file": os.path.basename(path),
                "timezone": timezone_name,
                "timestamp_format": time_format or "ISO-8601; naive values localized only in declared timezone",
                "epoch_unit": epoch_unit,
                "gap_threshold_seconds": gap_threshold_seconds,
                "memory_complexity": {
                    "stream_state": "O(1) per tick for ordering/gaps and aggregate counters",
                    "duplicate_key_chunk": (f"O(chunk_records={chunk_records}); {KEY_BYTES} payload bytes/key "
                                            "plus Python object overhead"),
                    "duplicate_run_paths": (f"O({DUPLICATE_FAN_IN} * merge_levels); online fan-in reduction "
                                            "avoids a path per input chunk"),
                    "spread_quantiles": (f"O(4 * reservoir_size={4 * reservoir_size}) values across full/audit quality "
                                         "and positive-only evidence-eligible distributions"),
                    "daily_aggregation": (f"O({DAILY_BUFFER_SIZE}) buffered day keys + 2 MiB SQLite page cache; "
                                          f"JSON detail capped at {DAILY_REPORT_MEMORY_LIMIT} day keys"),
                    "gap_samples": f"O({GAP_SAMPLE_LIMIT}) retained samples",
                },
                "duplicate_sort_scratch_estimate": (f"up to about {2 * KEY_BYTES} bytes per valid quote "
                                                    "during merge overlap, excluding filesystem overhead and the daily SQLite DB"),
                "total_tick_count": total_rows,
                "timestamp_count": timestamp_count,
                "first_timestamp_utc": _iso_ns(first_ns) if first_ns is not None else None,
                "last_timestamp_utc": _iso_ns(last_ns) if last_ns is not None else None,
                "min_timestamp_utc": _iso_ns(min_ns) if min_ns is not None else None,
                "max_timestamp_utc": _iso_ns(max_ns) if max_ns is not None else None,
                "audit_window": ({"from_utc_ms": audit_from_ms, "to_utc_ms": audit_to_ms}
                                 if audit_start_ns is not None else None),
                "audit_tick_count": audit_count if audit_start_ns is not None else None,
                "tick_count_by_day": day_counts,
                "daily_aggregation": {
                    "method": "SQLite-backed UPSERT with a bounded in-memory day buffer",
                    "buffer_day_limit": DAILY_BUFFER_SIZE,
                    "sqlite_cache_limit_bytes": 2 * 1024 * 1024,
                    "distinct_local_day_count": daily_bucket_count,
                    "json_day_detail_status": "INCLUDED" if daily_detail_included else "OMITTED_MEMORY_LIMIT",
                    "json_day_detail_limit": DAILY_REPORT_MEMORY_LIMIT,
                    "daily_output_csv": os.path.basename(daily_output_csv) if daily_output_csv else None,
                    "daily_output_note": ("Full daily counts are streamed to the requested CSV." if daily_output_csv else
                                          "When day detail exceeds the JSON limit, rerun with --daily-output-csv."),
                },
                "exact_duplicate_count": exact_duplicates,
                "duplicate_definition": "same parsed UTC nanosecond timestamp and same parsed finite bid/ask float values; extra occurrences counted",
                "timestamp_reversal_count": reversals,
                "gap_stats": {
                    "count_over_threshold": gap_count,
                    "total_seconds": gap_total_seconds,
                    "max_seconds": gap_max_seconds,
                    "declared_market_closure_count": declared_gap_count,
                    "closure_overlap_and_unverified_count": overlap_gap_count,
                    "unverified_gap_count": unverified_gap_count,
                    "closure_schedule_supplied": bool(closures),
                    "classification_note": "A gap is not called missing data. Only intervals fully covered by caller-supplied UTC closure windows are labeled declared closure; other intervals remain unverified.",
                    "samples": gap_samples,
                },
                "bid_ask_valid_count": valid_quotes,
                "negative_spread_count": negative_spreads,
                "zero_spread_count": zero_spreads,
                "positive_spread_count": positive_spreads,
                "full_period_spread_stats": full_spread_stats,
                "audit_window_spread_stats": audit_spread_stats,
                "spread_stats": {
                    "sample_count": full_spread_reservoir.seen,
                    "median": full_spread_stats["median"],
                    "p5": full_spread_stats["p5"], "p25": full_spread_stats["p25"],
                    "p75": full_spread_stats["p75"], "p95": full_spread_stats["p95"],
                    "p99": full_spread_stats["p99"],
                    "percentile_method": full_spread_stats["quantile_method"],
                    "reservoir_capacity": reservoir_size,
                    "sample_size": len(full_spread_reservoir.values),
                },
                "missing_or_invalid_sample_count": invalid_samples,
                "invalid_timestamp_count": invalid_timestamps,
                "invalid_bid_ask_count": invalid_quotes,
                "malformed_row_count": malformed_rows,
                "real_data_qualification": "NOT_PERFORMED_BY_UTILITY; inventory does not prove export completeness or broker market schedule",
            }
    except OSError as exc:
        raise InvalidData(f"tick inventory temp/index operation failed: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Streaming tick CSV inventory; requires explicit columns and timezone.")
    parser.add_argument("--input", required=True, help="read-only tick CSV path")
    parser.add_argument("--timestamp-column", required=True)
    parser.add_argument("--bid-column", required=True)
    parser.add_argument("--ask-column", required=True)
    parser.add_argument("--timezone", required=True, help="IANA timezone for naive timestamps and day buckets")
    parser.add_argument("--time-format", help="explicit strptime format; default parses ISO-8601")
    parser.add_argument("--epoch-unit", choices=("s", "ms", "us", "ns"), help="required for numeric epoch timestamps")
    parser.add_argument("--audit-from", help="UTC ISO-8601 or epoch milliseconds; inclusive")
    parser.add_argument("--audit-to", help="UTC ISO-8601 or epoch milliseconds; exclusive")
    parser.add_argument("--gap-threshold-seconds", type=float, required=True)
    parser.add_argument("--chunk-records", type=int, default=DEFAULT_CHUNK_RECORDS)
    parser.add_argument("--reservoir-size", type=int, default=DEFAULT_RESERVOIR_SIZE)
    parser.add_argument("--temp-dir", help="existing directory for temporary exact-duplicate sort runs")
    parser.add_argument("--market-closures-csv", help="optional declared UTC windows: start_utc_ms,end_utc_ms,description")
    parser.add_argument("--daily-output-csv", help="optional streamed per-day aggregation CSV output")
    parser.add_argument("--out", help="write JSON report here; default stdout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        # All destinations are checked before reading or processing either input.
        validate_output_paths(
            [args.input, args.market_closures_csv], [args.out, args.daily_output_csv])
        report = inventory(
            path=args.input, timestamp_column=args.timestamp_column, bid_column=args.bid_column,
            ask_column=args.ask_column, timezone_name=args.timezone, audit_from=args.audit_from,
            audit_to=args.audit_to, time_format=args.time_format, epoch_unit=args.epoch_unit,
            gap_threshold_seconds=args.gap_threshold_seconds, chunk_records=args.chunk_records,
            reservoir_size=args.reservoir_size, temp_dir=args.temp_dir,
            market_closures_csv=args.market_closures_csv, daily_output_csv=args.daily_output_csv,
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.out:
            with open(args.out, "x", encoding="utf-8", newline="\n") as fh:
                fh.write(rendered)
            print(f"Wrote {args.out}")
        else:
            sys.stdout.write(rendered)
        return 0
    except (InvalidData, OSError, ValueError) as exc:
        print(f"tick_inventory.py: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
