# HANDOFF — QLab

## Task hiện tại

**Toàn bộ code/test/template Task 0 → Task 10 đã hoàn tất** trên `dev`.
Task 9 (`fb121e1`) và Task 10 đang ở trạng thái **Chờ review**. Chưa merge
`main`, chưa tạo `configs/unlock_validation.json`.

## Đã xong lần này

- Sửa `qlab/gates.py`: thêm `neighbors()`, `daily_r_series()`,
  `dedup_by_correlation(threshold=0.7, keep=20)`, `gate_v2()` (tỷ lệ hàng xóm
  `E > 0 >= 0.70`, `e_cost_mult > 0`, `total_r_without_best_year > 0`).
- Sửa `qlab/data.py`: siết `_validate_unlock` bắt buộc thêm `"commit"` chuỗi
  không rỗng.
- Sửa `qlab/run.py`: thêm `run_v2()`, `run_v3()` và CLI `v2`/`v3`.
- Tạo template `docs/reports/V2.md` & `docs/reports/V3.md` (không bịa số liệu).
- Sửa `tests/test_gates.py` & `tests/test_data.py` (+4 test). TDD: FAIL
  (`ImportError`) → `python -m pytest -q`: **172 passed in 13.23s**.

## Việc kế tiếp

1. Tech Lead review Task 9 & Task 10 trên `dev` và kiểm `rules-frozen`.
2. Khi PO cung cấp dữ liệu thật + commission, chạy theo thứ tự:
   `ingest()` → V0 → V1 → V2 (commit unlock JSON) → V3 (chạy 1 lần).

## Đang chờ PO

- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác nhận commission XAUUSD (Exness Raw Spread) & tick 2026 cho `costs.yaml`.
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1/CSV.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa; duyệt merge `main` khi sẵn sàng.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
