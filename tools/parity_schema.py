"""Hang so, schema va bo phan tich o (cell) dung chung cho parity (GD0-DATA-003, R3).

Pine: docs/contracts/pine_audit2_v311.md (PR #1). v3.1.1 la chinh thuc, v3.1 chi de chan doan.
EA:   docs/contracts/mt5_audit_v11.md (PR #2), EA 1.1.
Moi o duoc phan tich theo kieu khai bao; NA chi hop le khi kieu cho phep, khong nhan chuoi rac.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

TOOL_VERSION = "0.4.0-GD0-DATA-005"
DEFAULT_FROM = "2026-11-01T17:00:00Z"  # 02/11/2026 00:00 Asia/Ho_Chi_Minh, bao gom
DEFAULT_TO = "2026-11-27T17:00:00Z"    # 28/11/2026 00:00 Asia/Ho_Chi_Minh, loai tru
JACCARD_TECH_THRESHOLD = 0.90          # nguong ky thuat Leader de xuat, KHONG phai Gate
M5_MS = 300_000
MINUTE_MS = 60_000
MIN_VALID_MS = 10**11                  # duoi gia tri nay gan nhu chac chan la giay
CONFIG_RE = re.compile(r"^(V31-[ABC]-\d{8}|CUSTOM)$")
EA_FILE_RE = re.compile(r"^EMA920_v11_(?P<cfg>[A-Za-z0-9-]+)_(?P<run>\d{1,16})_(?P<kind>[A-Z_]+)\.csv$")
NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
SRV_RE = re.compile(r"\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}")
PLAIN_WARN_RE = re.compile(r"\b(QTY_MISMATCH|RECOVERY),")
PINE_OFFICIAL = "3.1.1"
PINE_LEGACY = "3.1"

# Phan loai khop
MATCHED = "MATCHED"
TV_ONLY = "TV_ONLY"
EA_ONLY = "EA_ONLY"
WRONG_DIRECTION = "WRONG_DIRECTION"
DUPLICATE_TV = "DUPLICATE_TV"
DUPLICATE_EA = "DUPLICATE_EA"
AMBIGUOUS = "AMBIGUOUS"
INVALID_DATA = "INVALID_DATA"
CLASSES = [MATCHED, TV_ONLY, EA_ONLY, WRONG_DIRECTION, DUPLICATE_TV, DUPLICATE_EA, AMBIGUOUS]

# Ket luan (ky thuat, khong phai Gate)
V_INVALID = "INVALID_DATA"
V_UNVERIFIED = "UNVERIFIED"
V_NA = "N/A"
V_NOT_MET = "THRESHOLD_NOT_MET"
V_MET = "THRESHOLD_MET"
V_MET_PRICE = "THRESHOLD_MET_PRICE_EXCEEDS"
VERDICT_TEXT = {
    V_INVALID: "INVALID_DATA: du lieu khong hop le, khong ket luan (xem muc 5 va 7)",
    V_UNVERIFIED: "UNVERIFIED: chua du dieu kien ket luan (xem ly do o muc 1)",
    V_NA: "N/A: khong co tin hieu trong cua so (mau so bang 0)",
    V_NOT_MET: "Chua dat nguong ky thuat Jaccard >= 90% (day khong phai Gate FAIL)",
    V_MET: "Dat nguong ky thuat Jaccard >= 90% (day khong phai Gate PASS)",
    V_MET_PRICE: "Dat nguong ky thuat Jaccard >= 90% nhung co chenh gia vuot dung sai (khong phai Gate PASS)",
}

CAUSES = ["FEED", "TIMEZONE", "ATR", "EMA", "PIVOT", "PDHL", "FILL", "SIZE",
          "POSITION_STATE", "CODE", "UNKNOWN"]
CAUSE_STATUS = ["CONFIRMED", "HYPOTHESIS", "OPEN"]


class InvalidData(Exception):
    """Ban ghi khong dung duoc. Duoc bao cao la INVALID_DATA, khong bi bo qua im lang."""


class UsageError(Exception):
    """Khong the phan tich: thieu file, lan chay bi tron, tham so sai."""


@dataclass
class Rec:
    source: str            # "TV" hoac "EA"
    config_id: str
    key: int               # signal_close_utc_ms (ms UTC, M5)
    direction: int         # 1 long, -1 short
    ref: str               # file:dong de truy vet
    run_id: str = ""
    vals: dict[str, Any] = field(default_factory=dict)


@dataclass
class Invalid:
    source: str
    ref: str
    reason: str
    raw: str = ""


@dataclass
class Pair:
    tv: Rec | None
    ea: Rec | None
    cls: str


@dataclass
class CheckRow:
    scope: str     # PINE | EA
    name: str
    status: str    # OK | INVALID | UNVERIFIED | INFO
    detail: str


# ----------------------------------------------------------------------------
# Doc file
# ----------------------------------------------------------------------------

def decode_bytes(raw: bytes, path: str) -> str:
    """UTF-8 (co/khong BOM) hoac UTF-16 (Pine Logs tren Windows). Thong bao loi khong kem duong dan day du."""
    name = os.path.basename(path)
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise InvalidData(f"{name}: UTF-16 hong ({exc.reason})") from exc
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidData(f"{name}: khong phai UTF-8 hoac UTF-16") from exc


def read_text(path: str) -> str:
    with open(path, "rb") as fh:
        return decode_bytes(fh.read(), path)


# ----------------------------------------------------------------------------
# Thoi gian, khoa, huong
# ----------------------------------------------------------------------------

def ms_value(text: str, name: str, m5: bool = False) -> int:
    """So nguyen mili giay UTC. Tu choi giay, khong chinh phut, va (tuy chon) khong M5."""
    if not re.fullmatch(r"\d+", text):
        raise InvalidData(f"{name}: khong phai so nguyen mili giay '{text[:32]}'")
    ms = int(text)
    if ms < MIN_VALID_MS:
        raise InvalidData(f"{name}: {ms} giong giay, can mili giay")
    if ms % MINUTE_MS:
        raise InvalidData(f"{name}: {ms} khong can chinh theo phut")
    if m5 and ms % M5_MS:
        raise InvalidData(f"{name}: {ms} khong phai thoi diem dong nen M5")
    return ms


def parse_time_ms(value: str | int) -> int:
    """Doi so CLI --from/--to: epoch mili giay hoac ISO 8601 co Z/offset. Tra ve ms UTC."""
    if isinstance(value, bool):
        raise ValueError("kieu boolean khong phai thoi gian")
    if isinstance(value, int):
        ms = value
    else:
        text = str(value).strip()
        if re.fullmatch(r"-?\d+", text):
            ms = int(text)
        else:
            import datetime as dt
            try:
                parsed = dt.datetime.fromisoformat(text)
            except ValueError as exc:
                raise ValueError(f"thoi gian khong hop le '{text}'") from exc
            if parsed.tzinfo is None:
                raise ValueError(f"thoi gian '{text}' thieu mui gio (dung Z hoac offset)")
            ms = int(round(parsed.timestamp() * 1000))
    if ms < MIN_VALID_MS:
        raise ValueError(f"gia tri {ms} giong giay, can mili giay")
    return ms


def ms_to_iso(ms: int) -> str:
    import datetime as dt
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def in_window(ms: int, start_ms: int, end_ms: int) -> bool:
    return start_ms <= ms < end_ms


def parse_dir_text(text: str) -> int:
    if text not in ("1", "-1"):
        raise InvalidData(f"huong '{text[:16]}' khong phai 1 hoac -1")
    return int(text)


def parse_key_text(text: str) -> int:
    """Khoa M5 (signal_close_utc_ms / pKey): so nguyen ms UTC, chinh phut, dong nen M5."""
    return ms_value(text.strip(), "khoa", m5=True)


# ----------------------------------------------------------------------------
# Bo phan tich o: kieu khai bao cho ca Pine va EA
# ----------------------------------------------------------------------------

def _finite(text: str, name: str) -> float:
    if not NUM_RE.fullmatch(text):
        raise InvalidData(f"{name}: so khong hop le '{text[:32]}'")
    value = float(text)
    if not math.isfinite(value):
        raise InvalidData(f"{name}: gia tri khong huu han")
    return value


def _pos(value: float, name: str) -> float:
    if value <= 0:
        raise InvalidData(f"{name}: phai duong, gap {value}")
    return value


def parse_cell(kind: str, raw: str, name: str) -> Any:
    """Phan tich mot o theo kieu. NA chi duoc chap nhan khi kieu ghi *_na. Chuoi rac luon bi tu choi."""
    base, _, arg = kind.partition(":")
    allowed = arg.split("|") if arg else []
    text = raw.strip()
    if text == "":
        raise InvalidData(f"{name}: gia tri trong")
    if base == "text":
        return text
    if base == "srv":
        if not SRV_RE.fullmatch(text):
            raise InvalidData(f"{name}: thoi gian server khong dung YYYY.MM.DD HH:MM")
        return text
    if base == "bool":
        if text in ("true", "false"):
            return text == "true"
        if text in ("0", "1"):
            return text == "1"
        raise InvalidData(f"{name}: boolean khong hop le '{text[:16]}'")
    if base == "dir":
        return parse_dir_text(text)
    if base == "cfg":
        if not CONFIG_RE.fullmatch(text):
            raise InvalidData(f"{name}: CONFIG_ID '{text[:24]}' khong hop le")
        return text
    if base == "key":
        return ms_value(text, name, m5=True)
    if base == "key_na":
        return None if text == "NA" else ms_value(text, name, m5=True)
    if base == "ms":
        return ms_value(text, name)
    if base == "ms_na":
        return None if text == "NA" else ms_value(text, name)
    if base == "int":
        if not re.fullmatch(r"\d+", text):
            raise InvalidData(f"{name}: so nguyen khong am khong hop le '{text[:16]}'")
        return int(text)
    if base == "int_na":
        if text == "NA":
            return None
        if not re.fullmatch(r"\d+", text):
            raise InvalidData(f"{name}: so nguyen khong am khong hop le '{text[:16]}'")
        return int(text)
    if base == "enum":
        if text not in allowed:
            raise InvalidData(f"{name}: '{text[:24]}' khong thuoc {allowed}")
        return text
    if base == "enum_na":
        if text == "NA":
            return None
        if text not in allowed:
            raise InvalidData(f"{name}: '{text[:24]}' khong thuoc {allowed} hoac NA")
        return text
    if base == "tokens":
        text = text.removesuffix("|")  # EA terminates reason tokens with a pipe.
        parts = text.split("|")
        for part in parts:
            if part not in allowed:
                raise InvalidData(f"{name}: ma '{part[:24]}' khong thuoc {allowed}")
        if "NONE" in parts and len(parts) > 1:
            raise InvalidData(f"{name}: NONE khong duoc ghep voi ma khac")
        return text
    if base == "num":
        return _finite(text, name)
    if base == "num_na":
        return None if text == "NA" else _finite(text, name)
    if base == "pos":
        return _pos(_finite(text, name), name)
    if base == "pos_na":
        return None if text == "NA" else _pos(_finite(text, name), name)
    if base == "tp2":
        if text == "trail":
            return "TRAIL"
        if text == "NA":
            return None
        return _finite(text, name)
    raise ValueError(f"loi lap trinh: kieu o '{kind}'")


def check_record(body: list[str], spec: list[tuple[str, str]], ref: str) -> dict[str, Any]:
    """Kiem tra so truong (tinh ca token loai) va parse tung o. Ném InvalidData neu sai."""
    expected = len(spec) + 1
    if len(body) != expected:
        raise InvalidData(f"{body[0]} co {len(body)} truong, can {expected} (dong bi cat hoac sai phien ban)")
    out: dict[str, Any] = {}
    for i, (name, kind) in enumerate(spec, start=1):
        out[name] = parse_cell(kind, body[i], f"{body[0]}.{name}")
    return out


# ----------------------------------------------------------------------------
# Schema Pine AUDIT2 (chi so = thu tu sau token loai; body[0] la loai)
# ----------------------------------------------------------------------------

PINE_META_BASE = [
    ("version", "text"), ("tickerid", "text"), ("timeframe", "text"), ("timezone", "text"),
    ("currency", "text"), ("mintick", "pos"), ("pointvalue", "pos"), ("mincontract", "pos"),
    ("qtyStep", "pos"), ("riskPct", "num"), ("modelSlipTicks", "int"), ("extraStopPx", "num"),
    ("feeReserve", "num"), ("initialCapital", "pos"), ("auditFrom", "ms"), ("auditTo", "ms"),
]
PINE_POSITION_BASE = [
    ("pKey", "key"), ("entryTime", "ms"), ("exitTime", "ms"), ("direction", "dir"),
    ("signalClose", "pos"), ("plannedEntry", "pos"), ("actualEntry", "pos"), ("initialSL", "pos"),
    ("finalSL", "pos"), ("TP1", "pos_na"), ("runnerTP", "pos_na"), ("plannedQty", "num"),
    ("filledQty", "num"), ("summedLegQty", "num"), ("riskCash", "num"), ("allInRiskCash", "num"),
    ("riskBudget", "num"), ("netPnL", "num"), ("R", "num"), ("summedLegProfit", "num"),
    ("summedLegFees", "num"), ("legCount", "int"), ("roomAtPlanR", "num_na"), ("roomAtFillR", "num_na"),
    ("plannedRiskATR", "num_na"), ("filledRiskATR", "num_na"), ("TP1Hit", "bool"), ("noSplit", "bool"),
    ("recovery", "bool"), ("closedDelta", "num"),
]
PINE_COMMON = {
    "ORDER": [
        ("pKey", "key"), ("pBar", "int"), ("direction", "dir"), ("signalClose", "pos"),
        ("plannedEntry", "pos"), ("initialSL", "pos"), ("plannedQty", "num_na"), ("TP1Qty", "num_na"),
        ("runnerQty", "num_na"), ("riskBudget", "num_na"), ("TP1", "pos_na"), ("runnerTP", "pos_na"),
        ("ATR", "num_na"), ("plannedRisk", "num_na"), ("nearestSR", "pos_na"), ("roomR", "num_na"),
        ("allInRiskCash", "num_na"), ("FXRate", "pos"),
    ],
    "FILL": [
        ("pKey", "key"), ("entryTime", "ms"), ("actualEntry", "pos"), ("fillDelta", "num"),
        ("filledQty", "num"), ("riskToInitialSL", "num_na"), ("riskCash", "num_na"),
        ("allInRiskCash", "num_na"), ("riskBudget", "num_na"), ("roomAtFill", "num_na"),
        ("TP1AfterFill", "pos_na"), ("runnerTPAfterFill", "pos_na"),
    ],
    "LEG": [
        ("pKey", "key_na"), ("closedTradeIndex", "int"), ("entryTime", "ms"), ("exitTime", "ms"),
        ("entryId", "text"), ("exitId", "text"), ("exitReason", "text"), ("qty", "pos"),
        ("entryPrice", "pos"), ("exitPrice", "pos"), ("profit", "num"), ("commission", "num"),
        ("maxRunup", "num"), ("maxDrawdown", "num"), ("slSnapshot", "pos_na"),
        ("TP1Snapshot", "pos_na"), ("runnerTPSnapshot", "pos_na"),
    ],
    "SUMMARY": [
        ("closedPositions", "int"), ("strategyClosedTrades", "int"), ("aggregateNetPnL", "num"),
        ("strategyNetProfit", "num"), ("openPositionSize", "num"), ("inPosition", "bool"),
        ("unownedLegs", "int"), ("legGaps", "int"), ("exitQtyMismatches", "int"),
        ("overBudgetLosses", "int"), ("rejectedOrders", "int"), ("recoveryPositions", "int"),
        ("overBudgetPositions", "int"), ("fillMismatches", "int"), ("qtyMismatches", "int"),
    ],
    "RESEARCH_SUMMARY": [
        ("candidateBars", "int"), ("acceptedBars", "int"), ("rejectedBars", "int"),
        ("rejectedByNewGate", "int"), ("lastRejectReasons", "text"),
    ],
    "GAP": [("seenClosed", "int"), ("firstNew", "int")],
    "NO_FILL": [("pKey", "key"), ("pBar", "int")],
    "SIZE_REJECT": [("timeClose", "key"), ("direction", "dir"), ("qty", "num"), ("distance", "num"),
                    ("riskCash", "num")],
}


def pine_specs(official: bool) -> dict[str, list[tuple[str, str]]]:
    """v3.1.1 them CONFIG_ID o cuoi META va POSITION. v3.1 khong co."""
    meta = list(PINE_META_BASE)
    pos = list(PINE_POSITION_BASE)
    if official:
        meta.append(("CONFIG_ID", "cfg"))
        pos.append(("CONFIG_ID", "cfg"))
    specs = dict(PINE_COMMON)
    specs["META"] = meta
    specs["POSITION"] = pos
    return specs


# ----------------------------------------------------------------------------
# Schema EA 1.1 (docs/contracts/mt5_audit_v11.md, muc 5)
# ----------------------------------------------------------------------------

EA_HEADERS: dict[str, list[str]] = {
    "META": ["key", "value"],
    "BAR": ["bar_open_server", "bar_close_utc_ms", "open", "high", "low", "close", "ema_fast", "ema_slow",
            "ema_trend", "atr", "chop", "cross_up", "cross_dn", "prev_x", "session_ok", "spread_pts"],
    "CANDIDATE": ["signal_close_utc_ms", "bar_open_server", "dir", "result", "reasons", "close", "ema_fast",
                  "ema_slow", "atr", "chop", "sep_atr", "risk_atr", "ext_atr", "prev_x", "spread_pts"],
    "SIGNAL": ["signal_close_utc_ms", "bar_open_server", "signal_close_server", "signal_close_vn", "dir", "mode",
               "signal_close_price", "entry_expected", "entry_sim", "sl_initial", "tp1_expected", "tp2_expected",
               "risk_px", "qty_total_tv", "qty_tp1_tv", "qty_run_tv", "budget_tv", "risk_cash_tv", "unit_risk_tv",
               "zone_level", "atr", "ema_fast", "ema_slow", "spread_pts", "mt5_size_check"],
    "LEG": ["signal_close_utc_ms", "leg", "event_bar_close_utc_ms", "why", "fill", "leg_R", "expected_level",
            "fill_kind"],
    "SLMOVE": ["signal_close_utc_ms", "event_bar_close_utc_ms", "old_sl", "new_sl", "ext_extreme"],
    "POSITION": ["signal_close_utc_ms", "dir", "mode", "entry_sim", "sl_initial", "sl_final", "tp1_expected",
                 "tp1_post_fill", "tp1_fill", "tp2_expected", "tp2_post_fill", "tp2_fill", "tp1_hit", "part_why",
                 "run_why", "exit_bar_close_utc_ms", "R", "pnl_tv", "equity_tv"],
    "SIZE_REJECT": ["event_bar_close_utc_ms", "dir", "qty_tv", "dist_px", "budget_tv", "reason"],
    "SUMMARY": ["positions", "win", "loss", "be", "winrate_pct", "sumR", "net_tv", "equity_tv", "spread_n",
                "spread_median_pts", "spread_min_pts", "spread_max_pts", "spread_unit", "end_state", "stop_reason",
                "first_processed_bar_utc_ms", "last_processed_bar_utc_ms", "processed_bars", "skipped_bars",
                "process_resets", "data_gap_bars", "max_data_gap_sec", "data_missing_events", "write_errors",
                "run_complete", "incomplete_reason"],
}
REQUIRED_KINDS = ["META", "BAR", "CANDIDATE", "SIGNAL", "LEG", "SLMOVE", "POSITION", "SIZE_REJECT", "SUMMARY"]
META_REQUIRED = ["ea_version", "run_id_source", "config_id", "run_id", "symbol", "period", "mode", "tester",
                 "start_server", "real_trading_compiled", "external_notify_compiled", "server_tz",
                 "mt5_point", "tv_tick_size", "tv_point_value", "tv_fx_rate", "tv_qty_step"]
STOP_REASONS = "PROGRAM|REMOVED|RECOMPILE|CHART_CHANGE|CHART_CLOSE|PARAMETERS|ACCOUNT|TEMPLATE|INIT_FAILED|TERMINAL_CLOSE"
INCOMPLETE_TOKENS = "NONE|LOG_OFF|WARMUP_NOT_MET|DATA_MISSING|PROCESS_GAP|WRITE_ERROR|HTF_DATA_MISSING"
EA_HTF_SPEC = {
    "htf_c": "pos_na",
    "htf_e": "pos_na",
    "htf_bar_open_utc_ms": "ms_na",
    "htf_status": "enum:READY|MISSING",
}
SIZE_CHECKS = "OK|BELOW_MT5_MIN|ABOVE_MT5_MAX|NOT_MT5_STEP_MULTIPLE|MT5_SPEC_MISSING"
EA_SPEC: dict[str, dict[str, str]] = {
    "META": {"key": "text", "value": "text"},
    "BAR": {"bar_open_server": "srv", "bar_close_utc_ms": "ms", "open": "pos", "high": "pos", "low": "pos",
            "close": "pos", "ema_fast": "pos", "ema_slow": "pos", "ema_trend": "num_na", "atr": "num_na",
            "chop": "num_na", "cross_up": "bool", "cross_dn": "bool", "prev_x": "int", "session_ok": "bool",
            "spread_pts": "int"},
    "CANDIDATE": {"signal_close_utc_ms": "key", "bar_open_server": "srv", "dir": "text", "result": "text",
                  "reasons": "text", "close": "pos", "ema_fast": "pos", "ema_slow": "pos", "atr": "num_na",
                  "chop": "num_na", "sep_atr": "num_na", "risk_atr": "num_na", "ext_atr": "num_na",
                  "prev_x": "int", "spread_pts": "int"},
    "SIGNAL": {"signal_close_utc_ms": "key", "bar_open_server": "srv", "signal_close_server": "srv",
               "signal_close_vn": "srv", "dir": "dir", "mode": "enum:PAPER", "signal_close_price": "pos",
               "entry_expected": "pos", "entry_sim": "pos", "sl_initial": "pos", "tp1_expected": "pos_na",
               "tp2_expected": "tp2", "risk_px": "num", "qty_total_tv": "num", "qty_tp1_tv": "num",
               "qty_run_tv": "num", "budget_tv": "num", "risk_cash_tv": "num", "unit_risk_tv": "num",
               "zone_level": "num_na", "atr": "num_na", "ema_fast": "pos", "ema_slow": "pos",
               "spread_pts": "int", "mt5_size_check": f"enum:{SIZE_CHECKS}"},
    "LEG": {"signal_close_utc_ms": "key", "leg": "enum:TP1|RUN", "event_bar_close_utc_ms": "ms",
            "why": "enum:TP1|TP2|SL|BE/Trail", "fill": "pos", "leg_R": "num", "expected_level": "pos_na",
            "fill_kind": "enum:LIMIT_LEVEL|LIMIT_GAP_OPEN|STOP_LEVEL_SLIP|STOP_GAP_OPEN_SLIP"},
    "SLMOVE": {"signal_close_utc_ms": "key", "event_bar_close_utc_ms": "ms", "old_sl": "pos", "new_sl": "pos",
               "ext_extreme": "num_na"},
    "POSITION": {"signal_close_utc_ms": "key", "dir": "dir", "mode": "enum:PAPER", "entry_sim": "pos",
                 "sl_initial": "pos", "sl_final": "pos", "tp1_expected": "pos_na", "tp1_post_fill": "pos_na",
                 "tp1_fill": "pos_na", "tp2_expected": "tp2", "tp2_post_fill": "tp2", "tp2_fill": "pos_na",
                 "tp1_hit": "bool", "part_why": "enum_na:TP1|SL", "run_why": "enum_na:TP2|SL|BE/Trail",
                 "exit_bar_close_utc_ms": "ms", "R": "num", "pnl_tv": "num", "equity_tv": "num"},
    "SIZE_REJECT": {"event_bar_close_utc_ms": "ms", "dir": "dir", "qty_tv": "num", "dist_px": "num",
                    "budget_tv": "num", "reason": "enum:QTY_BELOW_STEP"},
    "SUMMARY": {"positions": "int", "win": "int", "loss": "int", "be": "int", "winrate_pct": "num",
                "sumR": "num", "net_tv": "num", "equity_tv": "num", "spread_n": "int",
                "spread_median_pts": "num_na", "spread_min_pts": "int_na", "spread_max_pts": "int_na",
                "spread_unit": "text", "end_state": "enum:FLAT|OPEN_AT_STOP",
                "stop_reason": f"enum:{STOP_REASONS}", "first_processed_bar_utc_ms": "ms_na",
                "last_processed_bar_utc_ms": "ms_na", "processed_bars": "int", "skipped_bars": "int",
                "process_resets": "int", "data_gap_bars": "int", "max_data_gap_sec": "num",
                "data_missing_events": "int", "write_errors": "int", "run_complete": "bool",
                "incomplete_reason": f"tokens:{INCOMPLETE_TOKENS}"},
}


def ea_format_issues(raw: bytes) -> list[str]:
    """Hop dong: ASCII thuan, ket thuc dong CRLF, dong cuoi co CRLF."""
    issues = []
    if any(b > 127 for b in raw):
        issues.append("khong phai ASCII thuan")
    lf, crlf = raw.count(b"\n"), raw.count(b"\r\n")
    if lf != crlf:
        issues.append("co dong ket thuc khong phai CRLF")
    if raw and not raw.endswith(b"\r\n"):
        issues.append("thieu CRLF o dong cuoi")
    return issues


# ----------------------------------------------------------------------------
# Muc so sanh gia (D04). Moi muc: ten, giai doan, khoa TV, khoa EA, dieu kien bat buoc.
# Dieu kien bat buoc chi quyet dinh NA-NA: NA-NA o muc bat buoc khong duoc coi la PASS.
# ----------------------------------------------------------------------------

def _has(d: dict, key: str) -> bool:
    return d.get(key) is not None


@dataclass(frozen=True)
class Level:
    name: str
    phase: str
    tv: str
    ea: str
    required: Callable[[dict, dict], bool]


def _tp_required(tp_tv: str, tp_ea: str, leg_key: str) -> Callable[[dict, dict], bool]:
    return lambda t, e: _has(t, tp_tv) or _has(e, tp_ea) or bool(t.get(leg_key))


def _post_required(tp_tv: str, tp_ea: str) -> Callable[[dict, dict], bool]:
    return lambda t, e: ((t.get("has_fill") or e.get("has_position"))
                         and (_has(t, tp_tv) or _has(e, tp_ea)))


LEVELS: list[Level] = [
    Level("entry_expected", "du kien", "planned_entry", "entry_expected", lambda t, e: True),
    Level("sl_initial", "du kien", "sl_initial", "sl_initial", lambda t, e: True),
    Level("tp1_expected", "du kien", "tp1", "tp1_expected", _tp_required("tp1", "tp1_expected", "has_tp1_leg")),
    Level("tp2_expected", "du kien", "tp2", "tp2_expected", _tp_required("tp2", "tp2_expected", "has_tp2_leg")),
    Level("entry_fill", "sau fill", "entry_fill", "entry_fill",
          lambda t, e: bool(t.get("has_fill") or t.get("has_position") or e.get("has_position"))),
    Level("sl_initial_fill", "sau fill", "sl_initial_pos", "sl_initial_pos",
          lambda t, e: bool(t.get("has_position") or e.get("has_position"))),
    Level("tp1_post_fill", "sau fill", "tp1_after", "tp1_post_fill", _post_required("tp1", "tp1_expected")),
    Level("tp2_post_fill", "sau fill", "tp2_after", "tp2_post_fill", _post_required("tp2", "tp2_expected")),
    Level("tp1_fill", "thoat TP", "tp1_fill", "tp1_fill",
          lambda t, e: bool(t.get("has_tp1_leg") or _has(e, "tp1_fill"))),
    Level("tp2_fill", "thoat TP", "tp2_fill", "tp2_fill",
          lambda t, e: bool(t.get("has_tp2_leg") or _has(e, "tp2_fill"))),
    Level("sl_final", "sau fill", "sl_final", "sl_final",
          lambda t, e: bool(t.get("has_position") or e.get("has_position"))),
]
