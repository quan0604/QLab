# HANDOFF — QLab

## Task hiện tại

Task 1 đã **Xong** (reviewed trên `dev`, commit `1d35ef4`). Chuyển sang
**Task 2** (nhập và kiểm dữ liệu M1). Chưa merge `main`.

## Đã xong lần này

- Tech Lead review Task 1 đạt: `qlab/data.py` khóa cứng Holdout 2026 và
  Validation (unlock JSON `{"ids": [...]}` 1..20 chuỗi), `docs/rules.md` khớp
  `PLAN.md`, `configs/gates.yaml` đúng ngưỡng V1–V3.
- Chạy lại `python -m pytest tests/test_data.py -v`: **8 passed in 0.69s**.
- Tick `PLAN.md`, cập nhật `STATUS.md` và push `origin/dev`.

## Việc kế tiếp

1. Giao brief Task 2 trên `dev`: bổ sung `ingest()` và `QualityReport` vào
   `qlab/data.py`, viết `tests/test_ingest.py` (TDD).
2. Khi PO xác nhận nguồn M1 2017-10-01..2025-12-31 (không có 2026), chạy nạp
   và ghi `docs/reports/data_quality.md`.

## Đang chờ PO

- Xác nhận mức commission XAUUSD thực tế của Exness Raw Spread trước Task 4.
- Xác minh nguồn M1 2017–2025 (Dukascopy hoặc xuất từ broker) và vị trí dữ
  liệu tick 2026 (Task 2/4).
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa (nếu còn ảnh hưởng đánh giá).

## Rủi ro, câu hỏi mở

- Task 10: có thể siết thêm `_validate_unlock` bắt buộc khóa `"commit"`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Bare `pytest` trên máy chưa tự add `C:\QLab` vào `sys.path`; chạy bằng
  `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
