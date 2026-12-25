# HANDOFF — QLab

## Task hiện tại

Task 3 (chỉ báo và phiên) đã triển khai trên `dev` (sau commit Task 2
`48f8ff6`), trạng thái **Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/indicators.py`:
  - `resample(m1, tf)` hỗ trợ `M15`/`H1` theo UTC (`label="left", closed="left"`), bỏ nến rỗng.
  - `ema` (seed SMA), `atr` (Wilder), `rsi` (Wilder), `bollinger` (`ddof=0`),
    `donchian` (shift 1 loại nến hiện tại), `day_vwap` (reset `00:00 UTC`).
  - Tất cả chỉ báo trả `np.ndarray` float64, `np.nan` khi chưa đủ warmup.
- Tạo `qlab/sessions.py`:
  - `in_session(times_utc, name)` dùng `zoneinfo` (`Europe/London`,
    `America/New_York`) cho `london`, `newyork`, `both`; hỗ trợ scalar
    `Timestamp` / `Series` / `DatetimeIndex`, sai tên raise `ValueError`.
- Tạo `tests/test_indicators.py` và `tests/test_sessions.py` (11 test mới).
  TDD: FAIL (`ModuleNotFoundError`) → `python -m pytest -v`: **25 passed**.

## Việc kế tiếp

1. Tech Lead review Task 2 & Task 3 trên nhánh `dev`.
2. Sau khi đạt, chuyển sang **Task 4** (chi phí và bảng kết cục).

## Đang chờ PO

- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác nhận mức commission XAUUSD thực tế của Exness Raw Spread trước Task 4.
- Xác minh vị trí tick 2026 và việc H1/H2 cũ đã xem 2026 chưa.

## Rủi ro, câu hỏi mở

- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
