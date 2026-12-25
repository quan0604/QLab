"""Kiem tra lan do GD1 (GD1-EXEC-001): GD1_DEALS, GD1_ORDERS, GD1_TICKGAP va EMA920_v11_*_META.

Muc dich: xac nhan mot lan chay Strategy Tester co du bang chung de dung spread hay khong.
Script KHONG tinh lai quote tu tick, KHONG doi gia tri trong file, KHONG doi logic chien luoc.

Ket luan (VERDICT) dung mot trong cac gia tri:
  INVALID              co loi cau truc, thieu file, luot bi dung, sai quy doi don vi, vi the khong dong
                       du (thieu deal thoat), deal giao dich khong ghep duoc voi lenh, khong khop Tester
  INSUFFICIENT_SAMPLE  khong co deal hoac khong co quote hop le du mau (--min-valid-quotes)
  NEEDS_CROSS_CHECK    co dau hieu khoang trong tick anh huong lenh, hoac co deal hach toan (commission,
                       charge, ...) can doi chieu voi Tester/Journal truoc khi ket luan
  INCOMPLETE_TESTER_RECON  chua doi chieu voi Tester (thieu --tester-deals, --tester-net, --tester-model)
  VALID                du tat ca dieu kien tren

Chi VALID moi duoc coi la lan do hop le. Thoat 0 chi khi VALID.

Quy tac (R3):
  - DEAL_TYPE giu nguyen ten enum MT5 (DEAL_TYPE_BUY, DEAL_TYPE_SELL, DEAL_TYPE_BALANCE, ...).
  - Mau spread chi gom deal BUY/SELL thuoc leg PART/RUN voi quote OK.
  - Deal BUY/SELL khong ghep duoc voi leg: INVALID. Deal hach toan (khong BUY/SELL): khong vao spread,
    khong vao PnL giao dich; tong tien cua chung tach rieng va buoc NEEDS_CROSS_CHECK.
  - Deal DEAL_TYPE_BALANCE/DEAL_TYPE_CREDIT (so du nap ban dau): nam ngoai PnL.
  - Moi vi the (position_id) cua chan phai co dung 1 deal vao, khoi luong deal ra khop khoi luong vao,
    va khong con mo khi ket thuc luot.

Cach chay (tu thu muc goc worktree):
    python tools/gd1_audit.py --dir <thu_muc_da_sao_tu_Common_Files> --config V31-A-20261127 --run 900001 \
        --tester-model "Every tick based on real ticks" --tester-deals 8 --tester-net 85.40
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field

CONFIG_RE = re.compile(r"^(V31-[ABC]-\d{8}|CUSTOM)$")
RUN_RE = re.compile(r"^\d{1,16}$")
FILE_RE = re.compile(r"^GD1_(?P<kind>DEALS|ORDERS|TICKGAP)_(?P<cfg>[A-Za-z0-9-]+)_(?P<run>\d{1,16})\.csv$")
KINDS = ("DEALS", "ORDERS", "TICKGAP")
TESTER_MODEL = "Every tick based on real ticks"
REL_TOL = 1e-6          # relative tolerance for unit ratio and volume checks
PRICE_TOL = 1e-6
VOL_ABS_TOL = 1e-8      # lot, absolute tolerance for position volume reconciliation
LOT_RULE = "FLOOR_STEP_V1"
VOLUME_SPEC_KEYS = ("mt5_volume_min", "mt5_volume_max", "mt5_volume_step")

HEADERS = {
    "DEALS": [
        "config_id", "run_id", "deal_ticket", "position_id", "leg", "entry_kind", "deal_type",
        "qty_tv", "lot_per_tv", "volume_lot",
        "deal_time_server", "deal_time_msc", "deal_time_utc_ms", "fill_px", "expected_px", "adverse_px",
        "bid", "ask", "quote_msc", "quote_age_ms", "quote_match", "quote_status", "quote_ties",
        "prev_quote_msc", "prev_quote_gap_ms", "spread_pts", "spread_px", "valid_for_spread",
        "spread_in_fill", "reason", "commission", "swap", "fee", "profit", "magic", "comment",
        "signal_close_utc_ms", "position_dir", "volume_raw_lot", "volume_req_lot",
        "order_ticket", "quote_source", "quote_route", "quote_win_n", "quote_exact_n", "quote_pairs_n",
        "quote_snap_n", "quote_snap_pairs", "quote_err", "cand_list",
    ],
    "ORDERS": [
        "config_id", "run_id", "seq", "req_tick_msc", "leg", "action", "side",
        "qty_tv", "lot_per_tv", "volume_lot", "req_sl", "req_tp",
        "retcode", "retcode_desc", "order_ticket", "deal_ticket", "result",
        "volume_raw_lot", "volume_fill_lot", "signal_close_utc_ms",
    ],
    "TICKGAP": [
        "config_id", "run_id", "gap_start_msc", "gap_end_msc", "gap_ms", "gap_start_server", "gap_end_server",
        "legs_open",
    ],
}
LEGACY_HEADERS = HEADERS | {
    "DEALS": HEADERS["DEALS"][:HEADERS["DEALS"].index("volume_raw_lot")],  # pre-lot schema: ends at position_dir
    "ORDERS": HEADERS["ORDERS"][:-3],
}
META_HEADER = "config_id,run_id,key,value"
# comment is free text from the deal and may be empty (MT5 leaves it blank on some deals).
OPTIONAL_EMPTY = {"comment"}

LEGS = {"PART", "RUN", "NONE"}
LEG_ONLY = ("PART", "RUN")
ORDER_LEGS = {"PART", "RUN", "ABORT", "END"}
ENTRY_KINDS = {"DEAL_ENTRY_IN", "DEAL_ENTRY_OUT", "DEAL_ENTRY_INOUT", "DEAL_ENTRY_OUT_BY"}
QUOTE_STATUS = {"OK", "MISSING_QUOTE", "STALE_QUOTE", "PRIOR_MS_ONLY", "TIE_CONFLICT", "INVALID_QUOTE"}
QUOTE_MATCH = {"EXACT_MS", "PRIOR_MS", "NONE"}
# How an OK quote was reached: every exact-ms tick shows one (bid, ask) pair, or exact-ms ticks differ
# but share one spread (EA orders only; a broker SL/TP/SO exit must have one pair).
QUOTE_ROUTE = {"EXACT_PAIR", "SPREAD_AGREE", "NONE"}
QUOTE_SOURCE = {"EA_ORDER", "BROKER_AUTO", "OTHER"}
BROKER_REASONS = {"DEAL_REASON_SL", "DEAL_REASON_TP", "DEAL_REASON_SO"}
GD1_CAND_MAX = 32          # must equal GD1_CAND_MAX in the EA source
CAND_ROLES = {"E", "P", "N"}
MONEY = ("commission", "swap", "fee", "profit")

# MT5 ENUM_DEAL_TYPE names (EnumToString output). Trade deals are BUY/SELL only.
TRADE_TYPES = {"DEAL_TYPE_BUY", "DEAL_TYPE_SELL"}
# Initial balance / credit: outside PnL, reported on their own.
DEPOSIT_TYPES = {"DEAL_TYPE_BALANCE", "DEAL_TYPE_CREDIT"}
# Accounting deals: commission, charge, interest, correction, bonus, dividend, tax, cancelled trades.
ACCOUNTING_TYPES = {
    "DEAL_TYPE_CHARGE", "DEAL_TYPE_CORRECTION", "DEAL_TYPE_BONUS",
    "DEAL_TYPE_COMMISSION", "DEAL_TYPE_COMMISSION_DAILY", "DEAL_TYPE_COMMISSION_MONTHLY",
    "DEAL_TYPE_COMMISSION_AGENT_DAILY", "DEAL_TYPE_COMMISSION_AGENT_MONTHLY",
    "DEAL_TYPE_INTEREST", "DEAL_TYPE_BUY_CANCELED", "DEAL_TYPE_SELL_CANCELED",
    "DEAL_DIVIDEND", "DEAL_DIVIDEND_FRANKED", "DEAL_TAX",
}
DEAL_TYPES = TRADE_TYPES | DEPOSIT_TYPES | ACCOUNTING_TYPES
RATIO_KEYS = ("tv_point_value", "tv_fx_rate", "mt5_tick_value", "mt5_tick_size", "gd1_lot_per_tv")


@dataclass
class Issue:
    level: str          # INVALID or NOTE
    file: str
    line: int
    message: str


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    verdict: str = ""

    def invalid(self, file: str, line: int, msg: str) -> None:
        self.issues.append(Issue("INVALID", file, line, msg))

    def note(self, file: str, line: int, msg: str) -> None:
        self.issues.append(Issue("NOTE", file, line, msg))

    @property
    def ok(self) -> bool:
        return not any(i.level == "INVALID" for i in self.issues)


def _num(value: str | None) -> float | None:
    if value is None or value == "NA":
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except ValueError:
        return None


def _int(value: str | None) -> int | None:
    if value is None or value == "NA":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def read_rows(path: str, report: Report) -> tuple[list[str], list[list[str]]]:
    """Read a CSV written by the EA. Checks ASCII, CRLF ending and the header is present."""
    name = os.path.basename(path)
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        report.invalid(name, 0, "file khong phai ASCII")
        return [], []
    if raw and not raw.endswith(b"\r\n"):
        report.invalid(name, 0, "dong cuoi khong co CRLF")
    lines = text.split("\r\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if any(line == "" for line in lines):
        report.invalid(name, 0, "co dong trong (EA khong ghi dong trong)")
    rows = list(csv.reader([line for line in lines if line != ""]))
    if not rows:
        report.invalid(name, 0, "file rong, thieu header")
        return [], []
    return rows[0], rows[1:]


def read_meta(path: str, report: Report, config_id: str, run_id: str) -> dict[str, str] | None:
    """META rows are config_id,run_id,key,value. A repeated key is invalid."""
    name = os.path.basename(path)
    header, rows = read_rows(path, report)
    if ",".join(header) != META_HEADER:
        report.invalid(name, 1, "header META khong dung: " + ",".join(header))
        return None
    meta: dict[str, str] = {}
    for idx, row in enumerate(rows, start=2):
        if len(row) < 4:
            report.invalid(name, idx, "dong META thieu truong")
            continue
        if row[:2] != [config_id, run_id]:
            report.invalid(name, idx, "config_id/run_id trong META khac ten file")
        key = row[2]
        if key in meta:
            report.invalid(name, idx, f"META trung khoa {key}")
        meta[key] = ",".join(row[3:])
    return meta


def check_meta(meta: dict[str, str], report: Report, name: str) -> dict:
    """Run status (halt, end of run), tester path, and the TV-to-MT5 unit ratio against the symbol specs."""
    info: dict = {"lot_per_tv": None, "expected_lot_per_tv": None}
    info["max_quote_age_ms"] = _int(meta.get("gd1_max_quote_age_ms"))
    if "gd1_deals" not in meta:
        report.invalid(name, 0, "META cuoi thieu gd1_deals: luot chua ket thuc hoac bi dung giua chung")
    halt = meta.get("gd1_halt_reason")
    info["halt_reason"] = halt
    if halt is None:
        report.invalid(name, 0, "META thieu gd1_halt_reason")
    elif halt != "NONE":
        report.invalid(name, 0, f"luot bi dung: gd1_halt_reason = {halt}")
    if meta.get("tester") != "1":
        report.invalid(name, 0, "META tester khac 1: khong phai Strategy Tester")
    if meta.get("gd1_mode") != "AUTO_TESTER":
        report.invalid(name, 0, f"gd1_mode = {meta.get('gd1_mode')}, can AUTO_TESTER")
    if meta.get("tester_order_path_compiled") != "1":
        report.invalid(name, 0, "tester_order_path_compiled khac 1 (duong lenh Tester khong duoc bien dich)")
    if meta.get("real_trading_compiled") != "0":
        report.invalid(name, 0, "real_trading_compiled phai bang 0 (tuong thich PAPER)")
    if meta.get("gd1_account_currency") != "USD":
        report.invalid(name, 0, f"tai khoan tester khong phai USD: {meta.get('gd1_account_currency')}")

    rule = meta.get("gd1_lot_rule")
    info["lot_rule"] = rule
    if rule is not None:
        if rule != LOT_RULE:
            report.invalid(name, 0, f"gd1_lot_rule khong ho tro: {rule}")
        vmin, vmax, step = (_num(meta.get(key)) for key in VOLUME_SPEC_KEYS)
        if vmin is None or vmax is None or step is None or not (0 < vmin <= vmax and 0 < step):
            report.invalid(name, 0, "dac ta min/max/step MT5 thieu hoac khong hop le")
        else:
            info["volume_spec"] = (vmin, vmax, step)
        for key in ("gd1_lot_signals_checked", "gd1_lot_signals_skipped", "gd1_orders"):
            count = _int(meta.get(key))
            if count is None or count < 0:
                report.invalid(name, 0, f"META thieu hoac sai so dem {key}")
            info[key] = count

    missing = [k for k in RATIO_KEYS if k not in meta]
    if missing:
        report.invalid(name, 0, "thieu dac ta " + ", ".join(missing) +
                       " - khong xac minh duoc ty le quy doi TV -> lot MT5, dung")
        return info
    pv, fx, tv, ts, lot = (_num(meta[k]) for k in RATIO_KEYS)
    if None in (pv, fx, tv, ts, lot):
        report.invalid(name, 0, "gia tri dac ta khong phai so - khong xac minh duoc ty le quy doi")
        return info
    if not (pv > 0 and fx > 0 and tv > 0 and ts > 0 and lot > 0):
        report.invalid(name, 0, "dac ta TV/MT5 bang 0 hoac am - khong xac minh duoc ty le quy doi, dung")
        return info
    mt5_money_per_price = tv / ts
    expected = (pv / fx) / mt5_money_per_price if mt5_money_per_price > 0 else 0
    info["lot_per_tv"] = lot
    info["expected_lot_per_tv"] = expected
    if not math.isfinite(expected) or expected <= 0 or abs(lot - expected) > REL_TOL * expected:
        report.invalid(name, 0, f"gd1_lot_per_tv {lot} khong khop dac ta ({expected}) - sai quy doi don vi")
    if abs(lot - 1.0) <= REL_TOL:
        info["ratio_note"] = "ty le 1:1"
    else:
        report.note(name, 0, f"ty le quy doi khac 1:1: {lot} lot MT5 cho 1 qty TV (tinh tu dac ta)")
        info["ratio_note"] = "khac 1:1"
    return info


def check_file(path: str, report: Report, config_id: str, run_id: str, meta_info: dict) -> dict:
    name = os.path.basename(path)
    m = FILE_RE.match(name)
    if not m:
        report.invalid(name, 0, "ten file khong dung mau GD1_<KIND>_<CONFIG_ID>_<RUN_ID>.csv")
        return {}
    kind, cfg, run = m.group("kind"), m.group("cfg"), m.group("run")
    if cfg != config_id:
        report.invalid(name, 0, f"CONFIG_ID trong ten file ({cfg}) khac {config_id}")
    if run != run_id:
        report.invalid(name, 0, f"RUN_ID trong ten file ({run}) khac {run_id}")

    header, rows = read_rows(path, report)
    expected = HEADERS if meta_info.get("lot_rule") is not None else LEGACY_HEADERS
    if header != expected[kind]:
        report.invalid(name, 1, "header khong khop schema GD1 " + kind)
        return {}

    width = len(header)
    for idx, row in enumerate(rows, start=2):
        if len(row) != width:
            report.invalid(name, idx, f"so truong {len(row)} != {width}")
            continue
        if row[0] != cfg or row[1] != run:
            report.invalid(name, idx, "config_id/run_id trong dong khac ten file")
        for col, value in zip(header, row):
            if value == "" and col not in OPTIONAL_EMPTY:
                report.invalid(name, idx, f"co gia tri rong o cot {col} (phai dung NA)")

    if kind == "DEALS":
        return check_deals(name, header, rows, report, meta_info)
    if kind == "ORDERS":
        return check_orders(name, header, rows, report, meta_info)
    return check_gaps(name, rows, report)


def check_orders(name: str, header: list[str], rows: list[list[str]], report: Report, meta_info: dict) -> dict:
    modern = meta_info.get("lot_rule") is not None
    counts = {"SENT": 0, "FAILED": 0, "READY": 0, "SKIPPED": 0}
    opens_sent = 0
    last_seq = 0
    orders = []
    for idx, row in enumerate(rows, start=2):
        if len(row) != len(header):
            continue
        d = {"line": idx, **dict(zip(header, row))}
        orders.append(d)
        seq = _int(d["seq"])
        if seq is None or seq <= last_seq:
            report.invalid(name, idx, "seq khong tang dan")
        else:
            last_seq = seq
        plan = modern and d["action"] == "LOT_CHECK"
        allowed_results = ("READY", "SKIPPED") if plan else ("SENT", "FAILED")
        if d["result"] not in allowed_results:
            report.invalid(name, idx, f"result khong hop le: {d['result']}")
        else:
            counts[d["result"]] += 1
        if d["leg"] not in ORDER_LEGS:
            report.invalid(name, idx, f"leg khong hop le trong ORDERS: {d['leg']}")
        if modern:
            check_lot_order(name, d, meta_info, report)
        else:
            check_units(name, idx, d, meta_info.get("lot_per_tv"), report, action=d["action"], result=d["result"])
        if d["action"] == "OPEN" and d["result"] == "SENT":
            opens_sent += 1
    if counts["FAILED"]:
        report.note(name, 0, f"{counts['FAILED']} lenh that bai, xem gd1_halt_reason trong META")
    return {"orders": counts["SENT"] + counts["FAILED"], "orders_sent": counts["SENT"],
            "orders_failed": counts["FAILED"], "lot_check_rows": counts["READY"] + counts["SKIPPED"],
            "open_orders_sent": opens_sent, "_orders": orders}


def check_units(name: str, idx: int, d: dict, lot_meta: float | None, report: Report, action: str | None = None,
                result: str | None = None) -> None:
    """Both units are recorded: qty_tv (Pine) and volume_lot (MT5). volume_lot must equal qty_tv * lot_per_tv."""
    qty, lot_row, vol = _num(d["qty_tv"]), _num(d["lot_per_tv"]), _num(d["volume_lot"])
    if action in ("OPEN", None) and result in ("SENT", None) and d.get("leg") in LEG_ONLY:
        if qty is None or lot_row is None or vol is None:
            report.invalid(name, idx, "lenh/deal co leg nhung thieu qty_tv, lot_per_tv hoac volume_lot")
            return
    if qty is None or lot_row is None or vol is None:
        return
    if lot_meta is not None and abs(lot_row - lot_meta) > REL_TOL * lot_meta:
        report.invalid(name, idx, f"lot_per_tv {lot_row} khac META gd1_lot_per_tv {lot_meta}")
    expect = qty * lot_row
    if abs(vol - expect) > VOL_ABS_TOL + REL_TOL * abs(expect):
        report.invalid(name, idx, f"volume_lot {vol} != qty_tv {qty} x lot_per_tv {lot_row}: sai quy doi don vi")


def lot_equal(left: float | None, right: float | None) -> bool:
    return (left is not None and right is not None and math.isfinite(left) and math.isfinite(right)
            and abs(left - right) <= 8 * max(math.ulp(left), math.ulp(right)))


def floor_lot(raw: float, step: float) -> float:
    units = raw / step
    nearest = round(units)
    if abs(units - nearest) <= 4 * sys.float_info.epsilon * max(1, units):
        units = nearest
    return math.floor(units) * step


def check_lot_values(name: str, d: dict, meta: dict, report: Report, request_col: str) -> str | None:
    """Recompute one leg from original TV quantity and verify the recorded quantity at each stage."""
    qty, ratio, raw, request = (_num(d[k]) for k in ("qty_tv", "lot_per_tv", "volume_raw_lot", request_col))
    idx = d["line"]
    if None in (qty, ratio, raw, request) or qty < 0 or ratio <= 0 or raw < 0 or request < 0:
        report.invalid(name, idx, "thieu hoac sai qty_tv, lot_per_tv, volume_raw_lot, lot request")
        return None
    if not lot_equal(ratio, meta.get("lot_per_tv")) or not lot_equal(raw, qty * ratio):
        report.invalid(name, idx, "volume_raw_lot khong khop qty_tv x lot_per_tv hoac ty le META: sai quy doi don vi")
    spec = meta.get("volume_spec")
    if spec is None:
        return None
    vmin, vmax, step = spec
    if not math.isfinite(raw / step):
        report.invalid(name, idx, "so buoc lot vuot pham vi so")
        return None
    expected = floor_lot(raw, step)
    if not lot_equal(request, expected):
        report.invalid(name, idx, f"lot request {request} khac lot lam tron xuong {expected}")
    if qty == 0:
        return "ZERO_LEG"
    if expected + 4 * sys.float_info.epsilon * vmin < vmin:
        return "BELOW_MIN"
    if expected - 4 * sys.float_info.epsilon * vmax > vmax:
        return "ABOVE_MAX"
    return "OK"


def check_lot_order(name: str, d: dict, meta: dict, report: Report) -> None:
    idx = d["line"]
    action = d["action"]
    if (_int(d["signal_close_utc_ms"]) or 0) <= 0 or d["side"] not in ("BUY", "SELL"):
        report.invalid(name, idx, "ORDERS thieu khoa nen tin hieu UTC hoac huong")
    if action in ("LOT_CHECK", "OPEN"):
        status = check_lot_values(name, d, meta, report, "volume_lot")
        if d["leg"] not in LEG_ONLY:
            report.invalid(name, idx, "leg cua LOT_CHECK/OPEN can PART hoac RUN")
        if action == "LOT_CHECK":
            if (d["retcode_desc"] != status or d["retcode"] != "0" or d["order_ticket"] != "0"
                    or d["deal_ticket"] != "0" or d["volume_fill_lot"] != "NA"
                    or d["req_sl"] != "NA" or d["req_tp"] != "NA"):
                report.invalid(name, idx, "LOT_CHECK sai ly do hoac chua du lieu cua lenh da gui")
            return
        if status != "OK":
            report.invalid(name, idx, "OPEN co lot khong hop le hoac chan goc bang 0")
    elif action in ("CLOSE", "MODIFY_SL"):
        if any(d[key] != "NA" for key in ("qty_tv", "lot_per_tv", "volume_raw_lot")):
            report.invalid(name, idx, "CLOSE/MODIFY_SL khong quy doi tu TV qty")
        if action == "MODIFY_SL":
            if d["leg"] != "RUN" or any(d[key] != "NA" for key in ("volume_lot", "volume_fill_lot")):
                report.invalid(name, idx, "MODIFY_SL chi dung cho RUN va khong co khoi luong")
            return
        if d["leg"] not in ("ABORT", "END") or (_num(d["volume_lot"]) or 0) <= 0:
            report.invalid(name, idx, "CLOSE sai leg hoac thieu lot request")
    else:
        report.invalid(name, idx, f"action khong hop le: {action}")
        return
    if d["result"] == "SENT" and (
            (_int(d["deal_ticket"]) or 0) <= 0 or (_int(d["order_ticket"]) or 0) <= 0
            or not lot_equal(_num(d["volume_fill_lot"]), _num(d["volume_lot"]))):
        report.invalid(name, idx, "lot khop tu CTrade khac lot request hoac thieu ticket")


def check_gaps(name: str, rows: list[list[str]], report: Report) -> dict:
    gaps = []
    for idx, row in enumerate(rows, start=2):
        if len(row) != len(HEADERS["TICKGAP"]):
            continue
        d = dict(zip(HEADERS["TICKGAP"], row))
        start, end, gap = _int(d["gap_start_msc"]), _int(d["gap_end_msc"]), _int(d["gap_ms"])
        if start is None or end is None or gap is None or end <= start or gap != end - start:
            report.invalid(name, idx, "khoang trong tick khong nhat quan (start/end/gap_ms)")
            continue
        gaps.append((start, end, d["legs_open"]))
    return {"tick_gaps": len(gaps), "_gaps": gaps}


def parse_candidates(text: str) -> list[dict] | None:
    """cand_list: seq:msc:bid:ask:flags:role joined by '|' (observation order). NA = no candidates."""
    if text == "NA":
        return []
    out = []
    for item in text.split("|"):
        parts = item.split(":")
        if len(parts) != 6:
            return None
        seq, msc, bid, ask, flags, role = parts
        if role not in CAND_ROLES:
            return None
        try:
            out.append({"seq": int(seq), "msc": int(msc), "bid": bid, "ask": ask,
                        "bid_f": float(bid), "ask_f": float(ask), "flags": int(flags), "role": role})
        except ValueError:
            return None
    return out


def parse_snap_pairs(text: str) -> list[tuple[str, str]] | None:
    """quote_snap_pairs: bid:ask|bid:ask (OnTick snapshots at the deal ms). NA = none."""
    if text == "NA":
        return []
    out = []
    for item in text.split("|"):
        parts = item.split(":")
        if len(parts) != 2:
            return None
        out.append((parts[0], parts[1]))
    return out


def _unmatched(snap: list[tuple[str, str]], exact: list[tuple[str, str]]) -> int:
    """Snapshots that find no distinct exact-ms history tick with the same bid and ask."""
    used = [False] * len(exact)
    missing = 0
    for item in snap:
        for j, e in enumerate(exact):
            if not used[j] and e == item:
                used[j] = True
                break
        else:
            missing += 1
    return missing


def expected_quote(cands: list[dict], exact_n: int, snap_pairs: list[tuple[str, str]], source: str,
                   deal_msc: int, max_age_ms: int | None, err_in: str = "NA") -> dict:
    """Recompute status, route, quote and err from the candidate list and the OnTick snapshots.
    Mirrors Gd1LinkQuote in the EA; the first failing rule decides, and a non-OK status never becomes OK."""
    def out(status: str, route: str = "NONE", quote: dict | None = None, err: str = "NA") -> dict:
        return {"status": status, "route": route, "quote": quote, "err": err}

    if err_in.startswith("COPYTICKS_FAILED_"):
        return out("MISSING_QUOTE", err=err_in)
    if not cands:
        return out("MISSING_QUOTE", err="NO_TICKS_IN_WINDOW")
    exact = [c for c in cands if c["role"] == "E"]
    prior = [c for c in cands if c["role"] == "P"]
    partial = err_in.startswith("COPYTICKS_PARTIAL_")
    if exact:
        last = exact[-1]
        quote = {"msc": deal_msc, "bid": last["bid"], "ask": last["ask"], "match": "EXACT_MS"}
        if partial:
            return out("TIE_CONFLICT", err=err_in)
        if exact_n > GD1_CAND_MAX:
            return out("TIE_CONFLICT", err="TOO_MANY_EXACT")
        if any(not (c["bid_f"] > 0 and c["ask_f"] >= c["bid_f"]) for c in exact):
            return out("INVALID_QUOTE")
        if len(snap_pairs) > exact_n:
            return out("TIE_CONFLICT", err="SNAP_GT_HISTORY")
        if len(snap_pairs) < exact_n:
            return out("TIE_CONFLICT", err="SNAP_LT_HISTORY")
        exact_pairs = [(c["bid"], c["ask"]) for c in exact]
        if _unmatched(snap_pairs, exact_pairs) > 0:
            return out("TIE_CONFLICT", err="SNAP_QUOTE_MISMATCH")
        if len(set(exact_pairs)) == 1:
            return out("OK", "EXACT_PAIR", quote)
        spread0 = exact[0]["ask_f"] - exact[0]["bid_f"]
        same = all(abs((c["ask_f"] - c["bid_f"]) - spread0) <= 1e-9 for c in exact)
        if source == "EA_ORDER" and same:
            return out("OK", "SPREAD_AGREE", quote)
        return out("TIE_CONFLICT", err="PAIR_CONFLICT")
    if prior:
        p = prior[-1]
        quote = {"msc": p["msc"], "bid": p["bid"], "ask": p["ask"], "match": "PRIOR_MS"}
        if partial:
            return out("TIE_CONFLICT", err=err_in)
        if not (p["bid_f"] > 0 and p["ask_f"] >= p["bid_f"]):
            return out("INVALID_QUOTE")
        if snap_pairs:
            return out("TIE_CONFLICT", err="SNAP_GT_HISTORY")
        stale = max_age_ms is not None and deal_msc - p["msc"] > max_age_ms
        return out("STALE_QUOTE" if stale else "PRIOR_MS_ONLY", "NONE", quote)
    return out("MISSING_QUOTE", err=err_in if partial else "NO_PRIOR_TICK")


def check_deals(name: str, header: list[str], rows: list[list[str]], report: Report, meta_info: dict) -> dict:
    max_age_ms = meta_info.get("max_quote_age_ms")
    seen: set[str] = set()
    ok_spreads: list[float] = []
    status_counts: dict[str, int] = {s: 0 for s in sorted(QUOTE_STATUS)}
    offsets: set[int] = set()
    point_values: list[float] = []
    deals: list[dict] = []
    ambiguous: list[dict] = []                       # trade legs whose spread is not recognised (flag)
    sample_by_source: dict[str, int] = {}            # spread sample size by quote_source

    for idx, row in enumerate(rows, start=2):
        if len(row) != len(header):
            continue
        d = {"line": idx, **dict(zip(header, row))}
        deals.append(d)
        ticket = d["deal_ticket"]
        if ticket in seen:
            report.invalid(name, idx, f"deal trung ticket {ticket} (EA phai ghi moi deal mot lan)")
        seen.add(ticket)

        dtype = d["deal_type"]
        is_trade = dtype in TRADE_TYPES
        is_leg = d["leg"] in LEG_ONLY
        if d["leg"] not in LEGS:
            report.invalid(name, idx, f"leg khong hop le: {d['leg']}")
        if dtype not in DEAL_TYPES:
            report.invalid(name, idx, f"deal_type khong phai ten enum MT5 duoc ho tro: {dtype}")
        if is_trade and not is_leg:
            report.invalid(name, idx, f"deal giao dich {ticket} ({dtype}) khong ghep duoc voi lenh cua luot "
                                      f"(leg {d['leg']}): can kiem tra truoc khi ket luan")
        if not is_trade and d["leg"] != "NONE":
            report.invalid(name, idx, f"deal hach toan {ticket} ({dtype}) khong duoc gan voi leg {d['leg']}")
        if d["entry_kind"] not in ENTRY_KINDS:
            report.invalid(name, idx, f"entry_kind khong hop le: {d['entry_kind']}")
        if d["quote_match"] not in QUOTE_MATCH:
            report.invalid(name, idx, f"quote_match khong hop le: {d['quote_match']}")
        if meta_info.get("lot_rule") is None:
            check_units(name, idx, d, meta_info.get("lot_per_tv"), report)
        elif is_leg:
            lot_status = check_lot_values(name, d, meta_info, report, "volume_req_lot")
            if lot_status != "OK" or (_num(d["volume_lot"]) or 0) <= 0:
                report.invalid(name, idx, "deal co leg nhung thieu khoi luong khop hop le")
            if any((_int(d[key]) or 0) <= 0 for key in ("order_ticket", "position_id", "deal_ticket")):
                report.invalid(name, idx, "deal co leg nhung thieu order/position/deal ticket")
        elif d["volume_raw_lot"] != "NA" or d["volume_req_lot"] != "NA":
            report.invalid(name, idx, "deal khong thuoc leg nhung co lot raw/request cua leg")
        if not is_leg and (d["qty_tv"] != "NA" or d["lot_per_tv"] != "NA"):
            report.invalid(name, idx, "deal khong thuoc leg nhung qty_tv/lot_per_tv khong NA")

        status = d["quote_status"]
        if status not in QUOTE_STATUS:
            report.invalid(name, idx, f"quote_status khong hop le: {status}")
            continue
        status_counts[status] += 1

        msc = _int(d["deal_time_msc"])
        utc = _int(d["deal_time_utc_ms"])
        if msc is None or utc is None:
            report.invalid(name, idx, "deal_time_msc/deal_time_utc_ms khong phai so")
            continue
        off_ms = msc - utc
        if off_ms % 1000 != 0:
            report.invalid(name, idx, "deal_time_utc_ms khong cung phan mili giay voi deal_time_msc")
        else:
            offsets.add(off_ms // 1000)

        qmsc, qage = _int(d["quote_msc"]), _int(d["quote_age_ms"])
        bid, ask = _num(d["bid"]), _num(d["ask"])
        spread_px, spread_pts = _num(d["spread_px"]), _num(d["spread_pts"])

        # Schema without candidate columns (legacy, pre-GD1-QUOTE-002): no evidence to pick a pair.
        has_cand = "cand_list" in d
        if has_cand:
            # Candidate quotes (GD1-QUOTE-002): source of the deal, and status/route/quote recomputed from the list.
            source = d["quote_source"]
            want_source = ("EA_ORDER" if d["reason"] == "DEAL_REASON_EXPERT"
                           else ("BROKER_AUTO" if d["reason"] in BROKER_REASONS else "OTHER"))
            if source not in QUOTE_SOURCE:
                report.invalid(name, idx, f"quote_source khong hop le: {source}")
            elif source != want_source:
                report.invalid(name, idx, f"quote_source {source} khong khop reason {d['reason']} (can {want_source})")
            if d["quote_route"] not in QUOTE_ROUTE:
                report.invalid(name, idx, f"quote_route khong hop le: {d['quote_route']}")
            cands = parse_candidates(d["cand_list"])
            exact_n, snap_n = _int(d["quote_exact_n"]), _int(d["quote_snap_n"])
            snap_pairs = parse_snap_pairs(d["quote_snap_pairs"])
            win_n, pairs_n = _int(d["quote_win_n"]), _int(d["quote_pairs_n"])
            if snap_pairs is None:
                report.invalid(name, idx, f"quote_snap_pairs khong doc duoc: {d['quote_snap_pairs'][:80]}")
            elif snap_n is not None and len(snap_pairs) != snap_n:
                report.invalid(name, idx, f"quote_snap_n {snap_n} khac so cap quote_snap_pairs ({len(snap_pairs)})")
            if cands is None:
                report.invalid(name, idx, f"cand_list khong doc duoc: {d['cand_list'][:80]}")
            elif exact_n is None or snap_n is None or win_n is None or pairs_n is None or msc is None:
                report.invalid(name, idx, "quote_win_n/quote_exact_n/quote_pairs_n/quote_snap_n khong phai so")
            else:
                listed_e = [c for c in cands if c["role"] == "E"]
                truncated = exact_n > GD1_CAND_MAX
                if (not truncated and len(listed_e) != exact_n) or (truncated and len(listed_e) != GD1_CAND_MAX):
                    report.invalid(name, idx, f"quote_exact_n {exact_n} khac so tick E trong cand_list ({len(listed_e)})")
                seqs = [c["seq"] for c in cands]
                if seqs != sorted(set(seqs)):
                    report.invalid(name, idx, "cand_list: thu tu quan sat (seq) khong tang dan")
                for c in cands:
                    if c["role"] == "E" and c["msc"] != msc:
                        report.invalid(name, idx, "cand_list: tick E khong cung mili giay voi deal")
                    if c["role"] == "P" and not c["msc"] < msc:
                        report.invalid(name, idx, "cand_list: tick P khong truoc deal")
                    if c["role"] == "N" and not c["msc"] > msc:
                        report.invalid(name, idx, "cand_list: tick N khong sau deal")
                if win_n < len(cands):
                    report.invalid(name, idx, f"quote_win_n {win_n} nho hon so ung vien ghi lai ({len(cands)})")
                if not truncated and pairs_n != len({(c["bid"], c["ask"]) for c in listed_e}):
                    report.invalid(name, idx, "quote_pairs_n khac so cap bid/ask trong cand_list")
                exp = expected_quote(cands, exact_n, snap_pairs or [], source, msc, max_age_ms, d["quote_err"])
                if status != exp["status"]:
                    report.invalid(name, idx, f"quote_status {status} khac {exp['status']} tinh tu cand_list")
                if d["quote_err"] != exp["err"]:
                    report.invalid(name, idx, f"quote_err {d['quote_err']} khac {exp['err']} tinh tu cand_list")
                if d["quote_route"] != exp["route"]:
                    report.invalid(name, idx, f"quote_route {d['quote_route']} khac {exp['route']} tinh tu cand_list")
                q = exp["quote"]
                if q is not None:
                    if (d["quote_msc"], d["bid"], d["ask"], d["quote_match"]) != (
                            str(q["msc"]), q["bid"], q["ask"], q["match"]):
                        report.invalid(name, idx, "quote dung cho spread khac quote tinh tu cand_list")

        # Spread sample: only a trade deal of a run leg with an OK quote (R3).
        in_sample = is_trade and is_leg and status == "OK"
        source = d.get("quote_source", "NO_CANDIDATE_COLUMNS")
        if is_trade and is_leg and (status != "OK" or not has_cand):
            ambiguous.append({"type": "AMBIGUOUS_SPREAD", "deal_ticket": ticket, "line": idx,
                              "quote_status": status, "quote_err": d.get("quote_err", "NA"),
                              "quote_source": source})
        if in_sample:
            sample_by_source[source] = sample_by_source.get(source, 0) + 1
        expected_valid = "1" if in_sample else "0"
        if d["valid_for_spread"] != expected_valid:
            report.invalid(name, idx, f"valid_for_spread {d['valid_for_spread']} khong dung quy tac "
                                      f"(can {expected_valid}: quote OK, deal BUY/SELL, thuoc leg)")
        expected_fill_flag = "1" if (is_trade and is_leg) else "NA"
        if d["spread_in_fill"] != expected_fill_flag:
            report.invalid(name, idx, f"spread_in_fill phai bang {expected_fill_flag} "
                                      "(deal giao dich thuoc leg: gia khop da gom spread)")

        if qmsc is not None and qage is not None and qage != msc - qmsc:
            report.invalid(name, idx, "quote_age_ms != deal_time_msc - quote_msc")

        if status == "OK":
            if d["quote_match"] != "EXACT_MS" or qage != 0:
                report.invalid(name, idx, "quote_status OK nhung khong khop dung mili giay")
            if bid is None or ask is None or not (bid > 0 and ask >= bid):
                report.invalid(name, idx, "quote_status OK nhung bid/ask khong hop le")

        if in_sample:
            if spread_px is None or spread_pts is None:
                report.invalid(name, idx, "quote_status OK nhung spread NA")
            elif bid is not None and ask is not None and abs(spread_px - (ask - bid)) > PRICE_TOL:
                report.invalid(name, idx, "spread_px != ask - bid")
            if spread_pts is not None:
                ok_spreads.append(spread_pts)
                if spread_px and spread_px > 0 and spread_pts > 0:
                    point_values.append(spread_px / spread_pts)
        else:
            if d["spread_pts"] != "NA" or d["spread_px"] != "NA":
                report.invalid(name, idx, f"deal ngoai mau spread ({status}, {dtype}, leg {d['leg']}) "
                                          "nhung spread khong NA (co the lam lech thong ke)")
            if status == "STALE_QUOTE" and (qage is None or qage <= 0):
                report.invalid(name, idx, "STALE_QUOTE nhung quote_age_ms khong duong")

        prev, prev_gap = _int(d["prev_quote_msc"]), _int(d["prev_quote_gap_ms"])
        if prev is not None and qmsc is not None:
            if not (prev < qmsc) or prev_gap != qmsc - prev:
                report.invalid(name, idx, "prev_quote_gap_ms khong khop prev_quote_msc / quote_msc")

        exp_px = _num(d["expected_px"])
        adv = _num(d["adverse_px"])
        fill = _num(d["fill_px"])
        if exp_px is None:
            if adv is not None:
                report.invalid(name, idx, "adverse_px co gia tri nhung expected_px NA")
        elif fill is not None and adv is not None and is_trade:
            want = (fill - exp_px) if dtype == "DEAL_TYPE_BUY" else (exp_px - fill)
            if abs(adv - want) > PRICE_TOL:
                report.invalid(name, idx, "adverse_px khong khop fill/expected/deal_type")

        for key in MONEY:
            if _num(d[key]) is None:
                report.invalid(name, idx, f"{key} khong phai so")

        if is_leg and d["signal_close_utc_ms"] == "NA":
            report.invalid(name, idx, "deal co leg nhung signal_close_utc_ms NA")

    if len(offsets) > 1:
        report.note(name, 0, f"UTC offset khac nhau giua cac deal (DST?): {sorted(offsets)}")
    if point_values and (max(point_values) - min(point_values)) > 1e-6 * max(point_values):
        report.invalid(name, 0, "spread_px/spread_pts khong cung mot ty le point")

    lifecycle = check_lifecycle(name, deals, report, precise=meta_info.get("lot_rule") is not None)
    money = money_summary(deals)

    summary = {
        "deals": len(deals),
        "quote_status": status_counts,
        "spread_valid_n": len(ok_spreads),
        "spread_sample_by_source": sample_by_source,
        "ambiguous_trade_legs": ambiguous,
        "spread_pts_median": round(statistics.median(ok_spreads), 4) if ok_spreads else None,
        "spread_pts_min": min(ok_spreads) if ok_spreads else None,
        "spread_pts_max": max(ok_spreads) if ok_spreads else None,
        "money_by_leg": money["by_leg"],
        "money_total": money["total"],
        "accounting_deals": money["accounting_deals"],
        "lifecycle": [{k: v for k, v in p.items()} for p in lifecycle],
        "utc_offsets_sec": sorted(offsets),
    }
    summary["_deals"] = deals
    summary["_net"] = money["total"]["net"]
    summary["_lifecycle"] = lifecycle
    return summary


def money_summary(deals: list[dict]) -> dict:
    """Money kept apart: trade deals (BUY/SELL), accounting deals, and initial balance/credit.

    Net for the Tester comparison = trade net + accounting net. Balance/credit is excluded.
    Spread is never subtracted here: DEAL_PRICE already includes it.
    """
    def zero() -> dict:
        return {k: 0.0 for k in MONEY}

    trade, account, deposit = zero(), zero(), zero()
    by_leg = {leg: zero() for leg in ("PART", "RUN", "NONE")}
    accounting_deals: list[dict] = []
    deposit_n = 0
    for d in deals:
        vals = {k: (_num(d[k]) or 0.0) for k in MONEY}
        dtype = d["deal_type"]
        if dtype in TRADE_TYPES:
            for k in MONEY:
                trade[k] += vals[k]
            bucket = d["leg"] if d["leg"] in LEG_ONLY else "NONE"
            for k in MONEY:
                by_leg[bucket][k] += vals[k]
        elif dtype in DEPOSIT_TYPES:
            deposit_n += 1
            deposit["profit"] += vals["profit"]
        else:
            for k in MONEY:
                account[k] += vals[k]
                by_leg["NONE"][k] += vals[k]
            accounting_deals.append({"deal_ticket": d["deal_ticket"], "deal_type": dtype,
                                     "net": round(sum(vals.values()), 2), "line": d["line"]})

    trade_net = trade["profit"] + trade["commission"] + trade["swap"] + trade["fee"]
    account_net = account["profit"] + account["commission"] + account["swap"] + account["fee"]
    net = trade_net + account_net
    r = lambda x: round(x, 2)  # noqa: E731
    return {
        "by_leg": {leg: {k: r(v) for k, v in vals.items()} for leg, vals in by_leg.items()},
        "accounting_deals": accounting_deals,
        "total": {
            "trade": {k: r(trade[k]) for k in MONEY} | {"net": r(trade_net)},
            "accounting": {k: r(account[k]) for k in MONEY} | {"net": r(account_net)},
            "initial_deposit": {"deals": deposit_n, "amount": r(deposit["profit"])},
            "net": r(net),
            "spread_subtracted_again": False,
        },
    }


def check_lifecycle(name: str, deals: list[dict], report: Report, *, precise: bool = False) -> list[dict]:
    """Each leg position (position_id of PART or RUN) must have exactly one entry deal, exit volume equal to
    entry volume, and must not be open when the run ends. Totals matching Tester are NOT enough."""
    by_pos: dict[str, dict] = {}
    for d in deals:
        if d["leg"] not in LEG_ONLY or d["deal_type"] not in TRADE_TYPES:
            continue
        pid = d["position_id"]
        key = (d["signal_close_utc_ms"], d["position_dir"])
        slot = by_pos.setdefault(pid, {"leg": d["leg"], "in": [], "out": [], "line": d["line"], "key": key})
        if slot["leg"] != d["leg"]:
            report.invalid(name, d["line"], f"vi the {pid} co deal thuoc hai leg ({slot['leg']}, {d['leg']})")
        if precise and slot["key"] != key:
            report.invalid(name, d["line"], f"vi the {pid} doi khoa tin hieu UTC hoac huong trong vong doi")
        vol = _num(d["volume_lot"]) or 0.0
        if d["entry_kind"] == "DEAL_ENTRY_IN":
            slot["in"].append(vol)
        elif d["entry_kind"] in ("DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY"):
            slot["out"].append(vol)
        else:
            report.invalid(name, d["line"], f"vi the {pid} ({d['leg']}): deal {d['deal_ticket']} "
                                            f"kieu {d['entry_kind']} khong duoc ho tro")

    out: list[dict] = []
    for pid, slot in sorted(by_pos.items()):
        leg = slot["leg"]
        vol_in = math.fsum(slot["in"])
        vol_out = math.fsum(slot["out"])
        n_in = len(slot["in"])
        tol = 8 * max(math.ulp(vol_in), math.ulp(vol_out)) if precise else VOL_ABS_TOL + REL_TOL * vol_in
        if n_in != 1:
            report.invalid(name, slot["line"], f"vi the {pid} ({leg}): co {n_in} deal vao, can dung 1")
        if not slot["out"] or vol_out + tol < vol_in:
            report.invalid(name, slot["line"],
                           f"vi the {pid} ({leg}): vao {vol_in:.8f} lot, ra {vol_out:.8f} lot: "
                           "thieu deal thoat, vi the con mo khi ket thuc luot")
        elif vol_out > vol_in + tol:
            report.invalid(name, slot["line"],
                           f"vi the {pid} ({leg}): ra {vol_out:.8f} lot nhieu hon vao {vol_in:.8f} lot")
        out.append({"position_id": pid, "leg": leg, "entries": n_in, "volume_in": round(vol_in, 8),
                    "volume_out": round(vol_out, 8), "closed": bool(slot["out"]) and vol_out + tol >= vol_in})
    return out


def matching_lots(left: dict, right: dict, field_pairs: tuple[tuple[str, str], ...]) -> bool:
    return all(lot_equal(_num(left[a]), _num(right[b])) for a, b in field_pairs)


def check_lot_reconciliation(name: str, orders: list[dict], deals: list[dict], meta: dict, report: Report) -> dict:
    """Reconcile both preflight legs and each sent request with the corresponding broker fill."""
    checks = defaultdict(list)
    opens = defaultdict(list)
    sent_by_deal = set()
    sent_open_deals = set()
    deals_by_ticket = {d["deal_ticket"]: d for d in deals}
    for order in orders:
        key, leg, action = order["signal_close_utc_ms"], order["leg"], order["action"]
        if action == "LOT_CHECK":
            checks[key].append(order)
        if action == "OPEN":
            opens[key, leg].append(order)
        if action not in ("OPEN", "CLOSE") or order["result"] != "SENT":
            continue
        ticket = order["deal_ticket"]
        deal = deals_by_ticket.get(ticket)
        if ticket in sent_by_deal or deal is None:
            report.invalid(name, order["line"], f"deal {ticket} thieu hoac duoc ghep voi nhieu request")
            continue
        sent_by_deal.add(ticket)
        if action == "OPEN":
            sent_open_deals.add(ticket)
        ok_entry = (deal["entry_kind"] == "DEAL_ENTRY_IN" and deal["leg"] == leg) if action == "OPEN" else (
            deal["entry_kind"] in ("DEAL_ENTRY_OUT", "DEAL_ENTRY_OUT_BY") and deal["leg"] in LEG_ONLY)
        if (not ok_entry or deal["signal_close_utc_ms"] != key or deal["deal_type"] != "DEAL_TYPE_" + order["side"]
                or deal["order_ticket"] != order["order_ticket"]
                or not matching_lots(order, deal, (("volume_lot", "volume_lot"), ("volume_fill_lot", "volume_lot")))):
            report.invalid(name, order["line"], f"request {order['seq']} khong khop ticket/chan/huong/lot deal {ticket}")

    skipped = []
    for key, pair in checks.items():
        by_leg = {row["leg"]: row for row in pair}
        if len(pair) != 2 or set(by_leg) != set(LEG_ONLY) or len({r["side"] for r in pair}) != 1:
            report.invalid(name, pair[0]["line"], f"{key}: LOT_CHECK phai co dung PART va RUN cung huong")
            continue
        needed = {leg for leg, row in by_leg.items() if row["retcode_desc"] == "OK"}
        ready = bool(needed) and all(r["retcode_desc"] in ("OK", "ZERO_LEG") for r in pair)
        if any(r["result"] != ("READY" if ready else "SKIPPED") for r in pair):
            report.invalid(name, pair[0]["line"], f"{key}: ket qua LOT_CHECK trai voi ly do cua hai chan")
        if not ready:
            skipped.append({"signal_close_utc_ms": key, **{leg: row["retcode_desc"] for leg, row in by_leg.items()}})
        for leg in LEG_ONLY:
            requests = opens.pop((key, leg), [])
            expected_count = int(ready and leg in needed)
            if len(requests) != expected_count:
                report.invalid(name, pair[0]["line"],
                               f"{key} {leg}: so OPEN {len(requests)} khac {expected_count} theo LOT_CHECK")
            for order in requests:
                same = tuple((key, key) for key in ("qty_tv", "lot_per_tv", "volume_raw_lot", "volume_lot"))
                if (not matching_lots(order, by_leg[leg], same) or order["side"] != by_leg[leg]["side"]
                        or _int(order["seq"]) is None
                        or any(_int(row["seq"]) is None or int(row["seq"]) >= int(order["seq"]) for row in pair)):
                    report.invalid(name, order["line"], f"{key} {leg}: OPEN khong khop tien kiem hai chan truoc gui")
    for (key, leg), requests in opens.items():
        report.invalid(name, requests[0]["line"], f"{key} {leg}: OPEN thieu LOT_CHECK")

    for deal in deals:
        if deal["deal_type"] not in TRADE_TYPES or deal["leg"] not in LEG_ONLY:
            continue
        key, leg = deal["signal_close_utc_ms"], deal["leg"]
        plan = next((p for p in checks.get(key, ()) if p["leg"] == leg), None)
        entry = deal["entry_kind"] == "DEAL_ENTRY_IN"
        side = "BUY" if deal["position_dir"] == "1" else "SELL"
        lifecycle_side = side if entry else ("SELL" if side == "BUY" else "BUY")
        lot_pairs = (("qty_tv", "qty_tv"), ("lot_per_tv", "lot_per_tv"), ("volume_raw_lot", "volume_raw_lot"),
                     ("volume_req_lot", "volume_lot"))
        if (plan is None or plan["result"] != "READY" or plan["retcode_desc"] != "OK"
                or deal["position_dir"] not in ("1", "-1") or side != plan["side"]
                or deal["deal_type"] != "DEAL_TYPE_" + lifecycle_side or not matching_lots(deal, plan, lot_pairs)
                or (entry and (deal["deal_ticket"] not in sent_open_deals
                               or not lot_equal(_num(deal["volume_lot"]), _num(deal["volume_req_lot"]))))):
            report.invalid(name, 0, f"deal {deal['deal_ticket']}: khong khop LOT_CHECK, lot request hoac OPEN")

    counts = {"gd1_lot_signals_checked": len(checks), "gd1_lot_signals_skipped": len(skipped),
              "gd1_orders": sum(o["action"] != "LOT_CHECK" for o in orders)}
    for key, observed in counts.items():
        if meta.get(key) != observed:
            report.invalid(name, 0, f"{key} META={meta.get(key)} khac ORDERS={observed}")
    return {"checked_signals": len(checks), "skipped_signals": skipped,
            "skipped_by_leg_reason": dict(Counter(f"{leg}_{row[leg]}" for row in skipped for leg in LEG_ONLY
                                                if row[leg] not in ("OK", "ZERO_LEG")))}


def affected_by_gaps(deals: list[dict], gaps: list[tuple[int, int, str]]) -> list[dict]:
    """Deals whose time lies strictly inside a logged tick gap (no quote evidence there)."""
    out = []
    for d in deals:
        msc = _int(d["deal_time_msc"])
        if msc is None:
            continue
        for start, end, legs_open in gaps:
            if start < msc < end:
                out.append({"deal_ticket": d["deal_ticket"], "leg": d["leg"], "deal_time_msc": msc,
                            "gap_start_msc": start, "gap_end_msc": end, "legs_open_in_gap": legs_open})
                break
    return out


def tick_gap_cross_checks(deals: list[dict], gaps: list[tuple[int, int, str]]) -> list[dict]:
    """Signs that a tick gap may have affected an order. Each needs a check against session calendar,
    tick history or Journal before it can be called an effect on the run.

    DEAL_IN_TICK_GAP            deal fell inside the gap (no quote evidence there)
    POSITION_OPEN_ACROSS_GAP    a leg position was open when the gap began and was still open when it ended
    DEAL_QUOTE_AT_FIRST_TICK_AFTER_GAP  deal linked to the first tick after the gap (quote ages across the gap)
    """
    out: list[dict] = []
    spans: dict[str, dict] = {}
    for d in deals:
        msc = _int(d["deal_time_msc"])
        if msc is None or d["leg"] not in LEG_ONLY or d["deal_type"] not in TRADE_TYPES:
            continue
        span = spans.setdefault(d["position_id"], {"entry": None, "exit": None})
        if d["entry_kind"] == "DEAL_ENTRY_IN":
            span["entry"] = msc if span["entry"] is None else min(span["entry"], msc)
        else:
            span["exit"] = msc if span["exit"] is None else max(span["exit"], msc)

    for start, end, legs_open in gaps:
        for d in deals:
            msc = _int(d["deal_time_msc"])
            if msc is not None and start < msc < end:
                out.append({"type": "DEAL_IN_TICK_GAP", "deal_ticket": d["deal_ticket"], "leg": d["leg"],
                            "gap_start_msc": start, "gap_end_msc": end})
            if _int(d["quote_msc"]) == end:
                out.append({"type": "DEAL_QUOTE_AT_FIRST_TICK_AFTER_GAP", "deal_ticket": d["deal_ticket"],
                            "leg": d["leg"], "gap_start_msc": start, "gap_end_msc": end,
                            "prev_quote_msc": d["prev_quote_msc"], "quote_status": d["quote_status"]})
        for pid, span in sorted(spans.items()):
            if span["entry"] is None or not (span["entry"] < start):
                continue
            if span["exit"] is None or span["exit"] >= end:
                out.append({"type": "POSITION_OPEN_ACROSS_GAP", "position_id": pid,
                            "entry_msc": span["entry"], "exit_msc": span["exit"],
                            "gap_start_msc": start, "gap_end_msc": end, "legs_open_in_gap": legs_open})
    return out


def audit_dir(folder: str, config_id: str | None, run_id: str | None, tester: dict | None = None,
              min_valid_quotes: int = 1) -> Report:
    """Audit one run. tester = {"deals": int|None, "net": float|None, "model": str|None} from the Tester report."""
    report = Report()
    tester = tester or {}
    if config_id is None or run_id is None:
        report.invalid("(tham so)", 0, "can --config va --run de xac dinh dung mot lan chay")
        report.verdict = "INVALID"
        return report

    present = set(os.listdir(folder)) if os.path.isdir(folder) else set()
    required = [f"GD1_{k}_{config_id}_{run_id}.csv" for k in KINDS]
    meta_name = f"EMA920_v11_{config_id}_{run_id}_META.csv"
    for name in required + [meta_name]:
        if name not in present:
            report.invalid("(thu muc)", 0, f"thieu file {name}: lan chay chua du bo file")
    if not all(name in present for name in required + [meta_name]):
        report.verdict = "INVALID"
        report.summary = {"verdict": report.verdict}
        return report

    other = sorted({FILE_RE.match(n).group("run") for n in present
                    if FILE_RE.match(n) and FILE_RE.match(n).group("run") != run_id})
    if other:
        report.note("(thu muc)", 0, f"thu muc con file cua RUN_ID khac {other}: khong dung trong lan nay")

    meta = read_meta(os.path.join(folder, meta_name), report, config_id, run_id)
    meta_info: dict = {}
    if meta is not None:
        meta_info = check_meta(meta, report, meta_name)

    per_file: dict[str, dict] = {}
    for kind in KINDS:
        name = f"GD1_{kind}_{config_id}_{run_id}.csv"
        per_file[name] = check_file(os.path.join(folder, name), report, config_id, run_id, meta_info)

    deal_name = f"GD1_DEALS_{config_id}_{run_id}.csv"
    order_name = f"GD1_ORDERS_{config_id}_{run_id}.csv"
    gap_name = f"GD1_TICKGAP_{config_id}_{run_id}.csv"
    gaps = per_file[gap_name].pop("_gaps", [])
    orders = per_file[order_name].pop("_orders", [])
    deals = per_file[deal_name].pop("_deals", [])
    net = per_file[deal_name].pop("_net", 0.0)
    lifecycle = per_file[deal_name].pop("_lifecycle", [])
    opens_sent = per_file[order_name].get("open_orders_sent", 0)

    entry_legs = [d for d in deals if d["entry_kind"] == "DEAL_ENTRY_IN" and d["leg"] in LEG_ONLY]
    if opens_sent != len(entry_legs):
        report.invalid(order_name, 0,
                       f"lenh mo gui thanh cong ({opens_sent}) khac so deal vao cua chan ({len(entry_legs)}): "
                       "thieu deal khi doi chieu")
    for o in orders:
        if o["action"] in ("OPEN", "CLOSE") and o["result"] == "SENT" and o["deal_ticket"] != "0":
            if not any(d["deal_ticket"] == o["deal_ticket"] for d in deals):
                report.invalid(order_name, 0, f"deal {o['deal_ticket']} cua lenh {o['seq']} ({o['action']}) "
                                              "khong co trong DEALS")

    # EA orders: each deal sent by the EA must be the deal of a logged order (order and deal ticket).
    for d in deals:
        if d.get("quote_source") == "EA_ORDER" and not any(
                o.get("deal_ticket") == d["deal_ticket"] and o.get("order_ticket") == d["order_ticket"]
                for o in orders):
            report.invalid(deal_name, d.get("line", 0),
                           f"deal {d['deal_ticket']} do EA gui khong khop lenh {d['order_ticket']} trong ORDERS")

    lot_recon = None
    if meta_info.get("lot_rule") is not None:
        lot_recon = check_lot_reconciliation(order_name, orders, deals, meta_info, report)
    cross = tick_gap_cross_checks(deals, gaps)
    ambiguous_spread = per_file[deal_name].get("ambiguous_trade_legs", [])
    for d in deals:
        if d["deal_type"] not in TRADE_TYPES and d["deal_type"] not in DEPOSIT_TYPES:
            cross.append({"type": "ACCOUNTING_DEAL", "deal_ticket": d["deal_ticket"], "deal_type": d["deal_type"],
                          "note": "deal hach toan: doi chieu voi bao cao Tester/Journal"})
    valid_n = per_file[deal_name].get("spread_valid_n", 0)
    deals_total = len(deals)

    tester_recon = {}
    recon_missing = []
    if tester.get("deals") is None:
        recon_missing.append("deals")
    elif tester["deals"] != deals_total:
        report.invalid(deal_name, 0, f"so deal Tester ({tester['deals']}) khac so deal EA ghi ({deals_total}): "
                                     "thieu deal hoac lan chay bi dung")
    tester_recon["deals"] = {"tester": tester.get("deals"), "ea": deals_total}
    if tester.get("net") is None:
        recon_missing.append("net")
    elif round(net * 100) != round(tester["net"] * 100):   # Tester reports cents: compare in cents
        report.invalid(deal_name, 0, f"ket qua rong tu deal ({net:.2f}) khac Tester ({tester['net']:.2f})")
    tester_recon["net"] = {"tester": tester.get("net"), "ea": round(net, 2)}
    if tester.get("model") is None:
        recon_missing.append("model")
    elif tester["model"] != TESTER_MODEL:
        report.invalid(meta_name, 0, f"Tester model '{tester['model']}' khac '{TESTER_MODEL}' (bat buoc)")
    tester_recon["model"] = {"tester": tester.get("model"), "required": TESTER_MODEL}

    report.summary = {
        "files": sorted(per_file),
        "per_file": per_file,
        "meta": meta_info,
        "lot_reconciliation": lot_recon,
        "lifecycle": lifecycle,
        "deals_inside_tick_gap": affected_by_gaps(deals, gaps),
        "tick_gap_cross_checks": cross,
        "spread_quote_review": ambiguous_spread,
        "spread_excluded_statuses": sorted(s for s in QUOTE_STATUS if s != "OK"),
        "net_money": round(net, 2),
        "tester_reconciliation": tester_recon,
        "tester_fields_missing": recon_missing,
        "min_valid_quotes": min_valid_quotes,
        "deals_total": deals_total,
        "spread_valid_n": valid_n,
    }

    if not report.ok:
        verdict = "INVALID"
    elif deals_total == 0 or valid_n < min_valid_quotes:
        verdict = "INSUFFICIENT_SAMPLE"
    elif cross:
        verdict = "NEEDS_CROSS_CHECK"
    elif recon_missing:
        verdict = "INCOMPLETE_TESTER_RECON"
    else:
        verdict = "VALID"
    report.verdict = verdict
    report.summary["verdict"] = verdict
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Kiem tra mot lan do GD1: file, META, quy doi don vi, doi chieu Tester.")
    ap.add_argument("--dir", required=True, help="thu muc chua GD1_*.csv va META (vi du Common\\Files da sao)")
    ap.add_argument("--config", required=True, help="CONFIG_ID, vi du V31-A-20261127")
    ap.add_argument("--run", required=True, help="RUN_ID (chu so)")
    ap.add_argument("--tester-model", default=None, help=f'Tester model tu bao cao, bat buoc: "{TESTER_MODEL}"')
    ap.add_argument("--tester-deals", type=int, default=None, help="so deal trong bao cao Tester")
    ap.add_argument("--tester-net", type=float, default=None, help="Total Net Profit trong bao cao Tester")
    ap.add_argument("--min-valid-quotes", type=int, default=1, help="so quote OK toi thieu de co mau spread")
    ap.add_argument("--json", default=None, help="ghi tom tat ra file JSON (thu muc phai ton tai)")
    args = ap.parse_args(argv)
    if not CONFIG_RE.match(args.config):
        print("CONFIG_ID khong hop le", file=sys.stderr)
        return 2
    if not RUN_RE.match(args.run):
        print("RUN_ID phai chi gom chu so", file=sys.stderr)
        return 2
    tester = {"model": args.tester_model, "deals": args.tester_deals, "net": args.tester_net}
    report = audit_dir(args.dir, args.config, args.run, tester, args.min_valid_quotes)
    for issue in report.issues:
        print(f"{issue.level} {issue.file}:{issue.line} {issue.message}")
    printable = {k: v for k, v in report.summary.items() if not k.startswith("_")}
    print(json.dumps(printable, ensure_ascii=False, indent=2, default=str))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(printable, fh, ensure_ascii=False, indent=2, default=str)
    print("VERDICT", report.verdict)
    print("RESULT", "VALID" if report.verdict == "VALID" else "NOT_VALID")
    return 0 if report.verdict == "VALID" else 1


if __name__ == "__main__":
    raise SystemExit(main())
