# QLab XAUUSD Research Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quét 1.008 tổ hợp chiến lược trong ngày trên XAUUSD, lọc qua các cổng V0–V3, trả về tối đa 3 ứng viên (có thể là 0).

**Architecture:** Python tính sẵn bảng kết cục của từng nến (8 bảng: 2 khung × 2 SL × 2 TP). Mỗi tổ hợp chỉ là phép chọn nến từ bảng đó, nên quét và thước đo may rủi dùng chung một engine. Một EA mẫu nhỏ trên MT5 dùng để kiểm engine.

**Tech Stack:** Python 3.11+, numpy, pandas, zoneinfo, pytest (numba nếu cần tốc độ); MQL5 cho EA mẫu.

**Spec:** https://claude.ai/artifact/UoB2yhQbgcfw3xFQVWtgDK (đã được PO duyệt). Plan này tự đủ để thực hiện.

**Ngoài plan này:** EA thật, V4 (2026), V5 (forward demo). Chúng có plan riêng khi đã có ứng viên qua V3.

## Global Constraints

- Chỉ XAUUSD, trong ngày. Thời gian lưu và tính bằng UTC.
- Discovery 2018-01-01..2022-12-31; Validation 2023-01-01..2025-12-31; Holdout 2026 **khóa hoàn toàn** trong plan này. Được nạp nến trước kỳ để warmup, không được giao dịch trên đó.
- Luật, cổng và không gian quét được commit và gắn tag `rules-frozen` **trước** lần chạy đầu tiên trên dữ liệu thị trường. Sau tag này chỉ sửa lỗi code lệch với luật; ghi vào `docs/DECISIONS.md` rồi chạy lại toàn bộ.
- Mọi chỉ số tính sau chi phí, đơn vị R. Winrate không phải tiêu chí.
- Mỗi lần một vị thế, tối đa 2 lệnh mỗi ngày UTC, đóng hết lúc 20:00 UTC (03:00 VN). Không chốt từng phần, không dời BE, không trailing.
- Rủi ro 0.25% mỗi lệnh khi tính drawdown.
- Dữ liệu thật, thông tin tài khoản và token không commit. Không tiền thật, không chi phí phát sinh, merge `main` cần PO duyệt.

## Luật tín hiệu (mô tả Long; Short đối xứng)

Tín hiệu xét trên nến đã đóng của khung (M15 hoặc H1); vào ở giá mở nến kế tiếp. ATR, RSI dùng cách làm mượt Wilder, chu kỳ 14. EMA khởi tạo bằng SMA.

| Mã | Điều kiện Long |
|---|---|
| `asia` | Biên Á = High/Low M1 từ 00:00 UTC đến 08:00 Europe/London. Close > đỉnh biên và close nến trước ≤ đỉnh biên. Mỗi hướng 1 lần mỗi ngày |
| `nyorb` | Biên = M1 09:30–10:00 America/New_York. Sau 10:00, close đầu tiên vượt đỉnh biên. Mỗi hướng 1 lần mỗi ngày |
| `sweep` | Đáy hôm trước (ngày cắt 17:00 New York): low < đáy − 0.1×ATR và close > đáy |
| `donchian` | Close > High cao nhất của 20 nến trước |
| `squeeze` | Bề rộng Bollinger(20, 2) nến trước ≤ phân vị 20 của 100 bề rộng gần nhất, và close > dải trên |
| `rsi` | RSI nến trước < 30 và RSI nến này ≥ 30 |
| `vwap` | VWAP từ 00:00 UTC (typical price × tick volume). Close < VWAP − 2×ATR, nến trước chưa thỏa |
| `pullback` | Close > EMA200, EMA50 > EMA200, low ≤ EMA50 và close > EMA50 |

| Khối | Giá trị |
|---|---|
| Lọc xu hướng | `none`; `ema_h1` (close nến H1 đã đóng gần nhất > EMA50 H1); `vwap` (close > VWAP ngày) |
| Lọc biến động | `none`; `atr` (ATR14 H1 đã đóng > trung vị ATR14 H1 của 20 ngày giao dịch trước) |
| Phiên (theo giờ vào) | `london` = [08:00 London, 09:30 New York); `newyork` = [09:30, 13:00) New York; `both` = hợp hai phiên |
| Khung / SL / TP | M15, H1 / 1.5 hoặc 2.5 ×ATR / 1.5 hoặc 2.5 ×khoảng SL |

Bỏ: `nyorb` với phiên `london` và `both` (`both` trùng hệt `newyork`); `vwap` trigger với lọc `vwap` (luôn rỗng). Còn **1.008** tổ hợp. Mã tổ hợp: `trigger|trend|vol|session|tf|sl|tp`.

## Chi phí và khớp lệnh

- Dữ liệu M1 là giá Bid. Spread theo giờ UTC = trung vị spread tick thật 2026 từng giờ × 1.25 (chỉ dùng spread, không đọc tín hiệu 2026).
- Long vào ở Bid + spread, SL/TP xét theo Bid. Short vào ở Bid, SL/TP xét theo Bid + spread.
- Slippage trừ 0.02R cho mỗi lần khớp market hoặc stop; TP là lệnh limit, không trừ. Commission lấy theo tài khoản PO.
- SL và TP cùng một nến M1: tính SL. Nến mở đã vượt SL: khớp ở giá mở.
- Ngày đóng cửa sớm: thoát ở nến M1 cuối của ngày.

## Review Focus

1. Thiếu nến hoặc có khoảng trống khi đang giữ lệnh: thoát ở giá có thật đầu tiên, không bịa giá (test ở Task 4).
2. Tuần Mỹ và Anh đổi giờ lệch nhau: phiên vẫn đúng (Task 3).
3. SL và TP trong cùng một phút: tính là thua (Task 4).
4. Ngày lễ đóng cửa sớm: không giữ lệnh sang hôm sau (Task 4).
5. Giờ server broker bị đọc nhầm thành UTC: phải phát hiện được khi nạp dữ liệu (Task 2).

## File Structure

Gốc dự án là một folder mới (đề xuất `C:\QLab`), tách khỏi dự án cũ. Mọi đường dẫn trong plan tính từ gốc này. Chỉ tạo các file dưới đây; cần thêm file thì ghi lý do vào `docs/DECISIONS.md` trước.

```
QLab/
  README.md      AGENTS.md      PLAN.md       STATUS.md     HANDOFF.md
  .gitignore
  docs/          rules.md  DECISIONS.md  INHERITED.md  reports/
  configs/       gates.yaml  space.yaml  costs.yaml  unlock_validation.json
  qlab/          data.py  indicators.py  sessions.py  costs.py  engine.py
                 signals.py  space.py  metrics.py  luck.py  gates.py  run.py
  tools/         (chỉ file kế thừa, ghi trong INHERITED.md)
  mql5/          QLab_RefEA.mq5
  tests/         test_<module>.py
  data/  tmp/    (không commit)
```

---

### Task 0: Tạo folder dự án và kế thừa

**Files:** Create `README.md`, `AGENTS.md`, `PLAN.md`, `STATUS.md`, `HANDOFF.md`, `.gitignore`, `docs/DECISIONS.md`, `docs/INHERITED.md`

- [x] `git init` trong folder mới; `.gitignore` loại `data/`, `tmp/`, `*.ex5`, `*.csv` ngoài `tests/`
- [x] Chép plan này thành `PLAN.md`; tạo các file còn lại theo mẫu trong prompt Leader
- [x] Đọc dự án cũ (chỉ đọc), chép đúng những phần dùng lại: công cụ đối chiếu, kiểm tick (`tools/tick_inventory.py`, `tools/gd1_audit.py` ở `ac86e68`), cách làm tròn lot và audit của EA build `ac86e68`, cách chấm R ở `20891f4`. Không có nguồn thì ghi "không tìm thấy", không viết lại theo trí nhớ
- [x] `INHERITED.md`: mỗi dòng gồm file nguồn, commit, file đích, dùng cho task nào. Dữ liệu tick 2026 ghi đường dẫn, không chép
- [x] Kiểm `git status` không có dữ liệu thật, tài khoản, token; commit

### Task 1: Khung dự án và khóa dữ liệu

**Files:** Create `qlab/data.py`, `tests/test_data.py`, `docs/rules.md` (chép ba mục luật ở trên), `configs/gates.yaml`

**Interfaces — Produces:** `class Split(Enum): DISCOVERY, VALIDATION, HOLDOUT`; `load(split: Split, root: Path, unlock: Path | None = None) -> Bars`; `Bars(m1: DataFrame[time, open, high, low, close, tick_volume], trade_start: Timestamp, trade_end: Timestamp)`; `class LockedSplit(Exception)`.

- [ ] Viết test (fixture tạo dữ liệu giả 2017–2026):

```python
def test_discovery_has_no_future(root):
    assert load(Split.DISCOVERY, root).m1.time.max() < ts("2023-01-01")
def test_holdout_always_locked(root, any_unlock):
    with pytest.raises(LockedSplit): load(Split.HOLDOUT, root, any_unlock)
def test_validation_needs_unlock(root):
    with pytest.raises(LockedSplit): load(Split.VALIDATION, root)
def test_validation_unlock_max_20(root, unlock_21_ids):
    with pytest.raises(LockedSplit): load(Split.VALIDATION, root, unlock_21_ids)
```
- [ ] `pytest tests/test_data.py` → FAIL
- [ ] Cài đặt. `gates.yaml` ghi đúng: V1 `n>=200, pf>=1.15, e>=0.08, years_positive>=3, t>luck_p95`; V2 `neighbor_share>=0.70, cost_mult=1.5, total_without_best_year>0, corr_group=0.7, keep<=20`; V3 `pf>=1.20, e>=0.08, years_positive>=2, max_dd<=0.15, keep<=3`
- [ ] `pytest` → PASS; commit

### Task 2: Nhập và kiểm dữ liệu M1

**Files:** Modify `data.py`; Create `tests/test_ingest.py`, `docs/reports/data_quality.md`

**Interfaces — Produces:** `ingest(csv: Path, source_tz: str, root: Path) -> QualityReport(rows, first, last, duplicates, gaps, daily_break_hour_utc)`

- [ ] Test: dòng trùng thời gian bị từ chối; khoảng trống > 5 phút trong phiên xuất hiện trong `gaps`; `daily_break_hour_utc` phải nằm trong {21, 22}, nếu không thì raise (bắt lỗi nhầm múi giờ)
- [ ] FAIL → cài đặt → PASS
- [ ] Nạp M1 XAUUSD từ 2017-10-01 đến 2025-12-31 (Dukascopy; nếu không lấy được thì checklist xuất từ broker cho PO). Không có 2026
- [ ] Ghi `data_quality.md`: độ phủ từng năm, khoảng trống; commit

### Task 3: Chỉ báo và phiên

**Files:** Create `indicators.py`, `sessions.py`, `tests/test_indicators.py`, `tests/test_sessions.py`

**Interfaces — Produces:** `resample(m1, tf) -> DataFrame`; `ema(x, n)`, `atr(bars, n=14)`, `rsi(x, n=14)`, `bollinger(x, n=20, k=2)`, `donchian(bars, n=20)`, `day_vwap(m1)` (đều trả numpy, `nan` khi chưa đủ warmup); `in_session(times_utc, name) -> ndarray[bool]`

- [ ] Test:

```python
def test_atr_constant_range(): assert atr(bars_with_range(2.0, n=50))[-1] == pytest.approx(2.0)
def test_ema_seed_is_sma(): assert ema(np.arange(1.,11.), 5)[4] == 3.0
def test_us_dst_before_uk_dst():   # 2026-03-10
    assert in_session(ts("2026-03-10 08:00"), "london")
    assert in_session(ts("2026-03-10 13:30"), "newyork")
    assert not in_session(ts("2026-03-10 13:30"), "london")
    assert not in_session(ts("2026-03-10 17:00"), "newyork")
```
- [ ] FAIL → cài đặt → PASS; commit

### Task 4: Chi phí và bảng kết cục

**Files:** Create `costs.py`, `engine.py`, `configs/costs.yaml`, `tests/test_engine.py`

**Interfaces — Consumes:** `atr`, `resample`. **Produces:** `Costs(spread_by_hour: tuple[float, ...], commission_per_oz: float, slip_r: float = 0.02, mult: float = 1.0)`; `build_outcomes(m1, tf, k_sl, m_tp, costs) -> Outcomes(bar_time, r_long, r_short, exit_long, exit_short)`

- [ ] Test (entry Bid 2000.00, spread 0.30, ATR 4, SL 1.5 → khoảng SL 6, TP 1.5R → long vào 2000.30, SL 1994.30, TP 2009.30, commission 0):

```python
def test_sl_and_tp_same_minute_is_loss():   # low 1994.00, high 2010.00
    assert long_r(scn) == pytest.approx(-1.04)
def test_tp_only():                          # high 2010.00
    assert long_r(scn) == pytest.approx(1.48)
def test_gap_through_sl_fills_at_open():     # open 1991.30
    assert long_r(scn) == pytest.approx(-1.54)
def test_exit_2000_utc(): assert exit_long(scn) == ts("... 20:00")
def test_early_close_exits_same_day():
    assert exit_long(scn) == last_m1_time_of_that_day
def test_gap_while_open_uses_real_price():
    assert exit_price(scn) in scn.m1[["open","close"]].values
```
- [ ] FAIL → cài đặt → PASS; commit

### Task 5: Tín hiệu và bộ lọc

**Files:** Create `signals.py`, `tests/test_signals.py`

**Interfaces — Produces:** `trigger(name: str, ctx: Context) -> ndarray[int8]` (+1/-1/0); `trend_ok(name, ctx, direction) -> ndarray[bool]`; `vol_ok(name, ctx) -> ndarray[bool]`; `Context.build(m1, tf)`

- [ ] Test cho mỗi trigger một chuỗi nến dựng sẵn: ra đúng +1 tại nến thỏa luật, chuỗi đối xứng ra −1, nến thiếu một điều kiện ra 0
- [ ] Test không nhìn trước, cho cả 8 trigger và các bộ lọc, hai khung:

```python
@pytest.mark.parametrize("cut", random_cuts(50, seed=1))
def test_no_lookahead(name, m1, cut):
    full = trigger(name, Context.build(m1, "M15"))
    part = trigger(name, Context.build(m1[m1.time < cut], "M15"))
    assert np.array_equal(full[:len(part) - 1], part[:-1])
```
- [ ] FAIL → cài đặt → PASS; commit

### Task 6: Không gian quét, chỉ số, khóa luật

**Files:** Create `space.py`, `metrics.py`, `configs/space.yaml`, `tests/test_space.py`, `tests/test_metrics.py`

**Interfaces — Produces:** `all_configs() -> list[Config]`; `select_trades(signal, outcomes, session_mask, max_per_day=2) -> Trades(time, direction, r)`; `summarize(trades) -> Stats(n, pf, e, t, years_positive, max_dd, total_r_without_best_year)`

- [ ] Test:

```python
def test_count(): 
    ids = [c.id for c in all_configs()]
    assert len(ids) == len(set(ids)) == 1008
def test_no_overlap(): # tín hiệu thứ hai khi đang giữ lệnh bị bỏ
    assert len(select_trades(*two_overlapping).r) == 1
def test_daily_limit(): assert len(select_trades(*three_same_day).r) == 2
def test_stats():
    s = summarize(trades([1.5, -1, -1, 1.5]))
    assert s.pf == 1.5 and s.e == 0.25
def test_dd(): assert summarize(trades([-1, -1])).max_dd == pytest.approx(0.004994, abs=1e-6)
```
- [ ] FAIL → cài đặt (`t = e / (std/√n)`) → PASS
- [ ] Reviewer độc lập đối chiếu `rules.md`, `gates.yaml`, `space.yaml` với code; commit; tag `rules-frozen`

### Task 7: V0 — EA mẫu và đối chiếu

**Files:** Create `mql5/QLab_RefEA.mq5`, `tests/test_parity.py`, `docs/reports/V0.md`; Modify `run.py`

**Interfaces — Produces:** `compare(py: Trades, ea_csv: Path) -> Parity(match_rate, max_price_diff)`; EA ghi CSV `entry_time_utc, direction, entry, sl, tp, exit_time_utc, exit`

- [ ] Test: hai danh sách giống hệt → 1.0; thiếu 1 trên 20 → 0.95; lệch hướng không tính là khớp
- [ ] EA chỉ chạy tổ hợp `donchian|none|none|both|M15|1.5|1.5`, chỉ trong Strategy Tester
- [ ] Checklist PO: chạy Tester 2022-10-01..2022-12-31 (kỳ Discovery), xuất M1 cùng kỳ và CSV lệnh. Broker không có 2022 thì chọn quý khác trong Discovery
- [ ] Python chạy trên M1 của broker: khớp thời điểm và hướng ≥ 95%, chênh SL/TP ≤ một spread
- [ ] Vào ngẫu nhiên 10.000 lệnh trên Discovery: expectancy bằng âm chi phí trung bình trong phạm vi 3 sai số chuẩn
- [ ] Ghi `V0.md`; commit. **Không qua V0 thì dừng, sửa engine**

### Task 8: Thước đo may rủi

**Files:** Create `luck.py`, `tests/test_luck.py`

**Interfaces — Consumes:** `all_configs`, `select_trades`, `summarize`. **Produces:** `luck_threshold(configs, outcomes, signals, n_perm: int = 100, seed: int = 0) -> LuckResult(p95_max_t, max_t_per_perm)`

Với mỗi lượt và mỗi tổ hợp: rút ngẫu nhiên cùng số tín hiệu trong từng nhóm (năm, giờ trong ngày, hướng) từ mọi nến thuộc nhóm, rồi qua cùng `select_trades`. Lấy t lớn nhất trong các tổ hợp có n ≥ 200.

- [ ] Test: số tín hiệu theo (năm, giờ, hướng) giữ nguyên; cùng seed cho cùng kết quả; trên dữ liệu giả có lợi thế cài sẵn, tổ hợp đó có t > `p95_max_t`; trên nhiễu thuần với 20 tổ hợp (seed cố định), không tổ hợp nào vượt
- [ ] FAIL → cài đặt → PASS; commit

### Task 9: Chạy V1

**Files:** Create `gates.py`, `tests/test_gates.py`, `docs/reports/V1.md`

**Interfaces — Produces:** `gate_v1(stats, luck_p95) -> (passed: bool, reasons: list[str])`, `gate_v2(...)`, `gate_v3(stats)`; lệnh `python -m qlab.run v1`

- [ ] Test biên: n=199 trượt, n=200 qua; pf=1.15 qua; t bằng `luck_p95` trượt
- [ ] FAIL → cài đặt → PASS
- [ ] Chạy 1.008 tổ hợp trên Discovery và 100 lượt may rủi
- [ ] `V1.md`: số tổ hợp qua từng điều kiện, ngưỡng may rủi, bảng đủ 1.008 kết quả (cả trượt); commit

### Task 10: V2 và V3

**Files:** Modify `gates.py`, `run.py`; Create `docs/reports/V2.md`, `docs/reports/V3.md`

- [ ] Test: "hàng xóm" là tổ hợp khác đúng một khối (không tính tổ hợp bị bỏ); hai chuỗi R ngày tương quan ≥ 0.7 vào cùng nhóm, giữ t cao hơn
- [ ] FAIL → cài đặt → PASS
- [ ] V2 trên Discovery: ≥ 70% hàng xóm có E > 0; chi phí × 1.5 vẫn E > 0; bỏ năm tốt nhất tổng R > 0; giữ ≤ 20
- [ ] Ghi file unlock (mã tổ hợp + commit), commit **trước** khi mở Validation
- [ ] V3 trên Validation, chạy một lần: theo `gates.yaml`; giữ ≤ 3
- [ ] `V3.md`: kết quả cả 20, đề xuất ĐI (lập plan EA + V4) hoặc DỪNG. Trượt hết là kết quả hợp lệ, không chỉnh để cứu; commit

---

## Báo cáo cho PO

Chỉ liên hệ khi cần PO thao tác, cần PO quyết định, hoặc khi V0, V1, V3 sẵn sàng. Không hạn chót, không họp.
