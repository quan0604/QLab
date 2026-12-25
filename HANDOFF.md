# HANDOFF — QLab

## Task hiện tại

Task 2 (nhập và kiểm dữ liệu M1) đã triển khai phần code/test trên `dev`,
trạng thái **Chờ review** (chờ PO cung cấp dữ liệu M1 thật cho
`docs/reports/data_quality.md`). Chưa merge `main`.

## Đã xong lần này

- Bổ sung `QualityReport` và `ingest(csv, source_tz, root)` vào `qlab/data.py`:
  - Kiểm cột bắt buộc, `high >= low`, chuyển `source_tz` → UTC.
  - Từ chối (`ValueError`): dữ liệu `>= 2026-01-01 UTC`, timestamp trùng,
    `daily_break_hour_utc` ngoài `{21, 22}`.
  - Báo `gaps` (> 5 phút trong phiên, loại nghỉ cuối tuần và nghỉ ngày 1h).
  - Ghi `root / "data" / "m1.parquet"` sắp xếp tăng dần UTC.
- Tạo `tests/test_ingest.py` (6 test cases). TDD: FAIL (`ImportError`) →
  `python -m pytest -v`: **14 passed**.
- Tạo `docs/reports/data_quality.md` ghi rõ chưa nạp dữ liệu thật + checklist
  xuất M1 từ Dukascopy / Exness MT5 và lệnh chạy `ingest()`.

## Việc kế tiếp

1. Tech Lead review Task 2 trên `dev`.
2. Khi PO cung cấp M1 thật 2017-10-01..2025-12-31, chạy `ingest()` và điền
   số liệu thật vào `docs/reports/data_quality.md`.

## Đang chờ PO

- Xác minh nguồn M1 2017–2025 (Dukascopy hoặc Exness MT5) và vị trí tick 2026.
- Xác nhận mức commission XAUUSD thực tế của Exness Raw Spread trước Task 4.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
