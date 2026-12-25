# HANDOFF — QLab

## Task hiện tại

Task 7 (V0 — EA mẫu và đối chiếu) đã triển khai trên `dev` (sau tag
`rules-frozen` = `5e19845`), trạng thái **Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/run.py`: `Parity`, `compare(py, ea_csv, py_prices=None, tol_minutes=1)`
  (ghép 1-1 cùng direction & chênh giờ vào <= tol) và
  `random_entry_check(outcomes, avg_cost_r, n_trades=10_000, seed=0)`.
- Tạo `mql5/QLab_RefEA.mq5`: chỉ chạy trong Strategy Tester (`MQL_TESTER`),
  duy nhất `donchian|none|none|both|M15|1.5|1.5`, ATR(14) Wilder, phiên `both`
  tự tính DST UK/US, tối đa 1 vị thế / 2 lệnh mỗi ngày UTC, đóng `20:00 UTC`,
  ghi CSV `MQL5/Files/qlab_ref_ea.csv` (không chứa secret, không tạo `.ex5`).
- Tạo `docs/reports/V0.md`: trạng thái **Chờ PO chạy Strategy Tester** (không
  bịa số liệu) kèm checklist 5 bước.
- Tạo `tests/test_parity.py` (5 test). TDD: FAIL (`ModuleNotFoundError`) →
  `python -m pytest -q`: **160 passed in 12.40s**.

## Việc kế tiếp

1. Tech Lead review Task 7 trên `dev`.
2. Tiếp theo là **Task 8** (`qlab/luck.py`, `tests/test_luck.py`).

## Đang chờ PO

- Duyệt merge `dev` → `main` mốc `rules-frozen` (tùy chọn trước V0).
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1.
- Xác nhận commission XAUUSD (Exness Raw Spread), tick 2026 & nguồn M1 2017–2025.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
