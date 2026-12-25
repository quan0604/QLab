# HANDOFF — QLab

## Task hiện tại

Task 5 (tín hiệu và bộ lọc) đã triển khai trên `dev` (từ `50e6148`), trạng thái
**Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/signals.py`:
  - `Context.build(m1, tf)`: resample `tf` & `H1`, tính chỉ báo (`atr`, `rsi`,
    `ema50`, `ema200`, `bollinger(20, 2)`, `donchian(20)`, `day_vwap`), biên Á
    `[00:00 UTC, 08:00 London)`, NY ORB `[09:30, 10:00) NY`, High/Low ngày cắt
    `17:00 NY`, map H1 đã đóng mới nhất (`h1_close <= bar_close`) — không nhìn trước.
  - `trigger(name, ctx)` (`int8`, `+1/-1/0`) cho cả 8 trigger: `asia`, `nyorb`,
    `sweep`, `donchian`, `squeeze`, `rsi`, `vwap`, `pullback`.
  - `trend_ok(name, ctx, direction)` (`none`, `ema_h1`, `vwap`) và
    `vol_ok(name, ctx)` (`none`, `atr`).
- Tạo `tests/test_signals.py` (unit test cả 8 trigger + bộ lọc + 50 cuts × 2
  khung `test_no_lookahead`). TDD: FAIL (`ModuleNotFoundError`) →
  `python -m pytest -q`: **145 passed in 12.09s**.

## Việc kế tiếp

1. Tech Lead review Task 5 trên nhánh `dev`.
2. Sau khi đạt, chuyển sang **Task 6** (`space.py`, `metrics.py`, `space.yaml`),
   review đối chiếu rồi gắn tag `rules-frozen`.

## Đang chờ PO

- Xác nhận commission XAUUSD (Exness Raw Spread) & vị trí tick 2026 cho `costs.yaml`.
- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
