# HANDOFF — QLab

## Task hiện tại

Task 1 (khung dự án và khóa dữ liệu) đã triển khai xong trên `dev`, trạng thái
**Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/data.py` (namespace package Python 3.11+, không tạo `__init__.py`):
  `Split`, `LockedSplit`, `Bars`, `load(split, root, unlock=None)` đọc
  `root / "data" / "m1.parquet"`.
  - `DISCOVERY`: `[2018-01-01, 2023-01-01)` UTC, cho warmup trước 2018, chặn `>= 2023-01-01`.
  - `VALIDATION`: `[2023-01-01, 2026-01-01)` UTC, bắt buộc `unlock` JSON có
    `"ids"` là list 1..20 chuỗi không rỗng, cho warmup trước 2023, chặn `>= 2026-01-01`.
  - `HOLDOUT`: luôn `raise LockedSplit`.
- Tạo `tests/test_data.py` (8 test cases, fixture 2017–2026 trong `tmp_path`).
  TDD: `pytest` FAIL (`ModuleNotFoundError: No module named 'qlab'`) →
  `python -m pytest tests/test_data.py -v` **8 passed**.
- Tạo `docs/rules.md` (chép nguyên **Global Constraints**, **Luật tín hiệu**,
  **Chi phí và khớp lệnh** từ `PLAN.md`).
- Tạo `configs/gates.yaml` đúng ngưỡng V1/V2/V3 trong `PLAN.md`.

## Việc kế tiếp

1. Tech Lead review Task 1 trên nhánh `dev`.
2. Sau khi đạt, chuyển sang **Task 2** (nhập và kiểm dữ liệu M1).

## Đang chờ PO

- Xác nhận tài khoản Exness Raw Spread và mức commission XAUUSD thực tế trước Task 4.
- Xác minh vị trí tick 2026 và nguồn M1 2017–2025 (Task 2/4).
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Bare `pytest` không tự thêm `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` ở `ac86e68` import `parity_schema` chưa chép theo Task 0.
- Repo public: mọi commit phải kiểm `git status`/`.gitignore` trước.
