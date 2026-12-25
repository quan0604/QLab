# HANDOFF — QLab

## Task hiện tại

Task 8 (thước đo may rủi) đã triển khai trên `dev` (tiếp nối sau Task 7
`80f7968`), trạng thái **Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/luck.py`:
  - `LuckResult(p95_max_t, max_t_per_perm)`.
  - `permute_signal(signal, bar_time, rng)`: hoán vị không hoàn lại, bảo toàn
    chính xác số tín hiệu theo `(year_utc, hour_utc, direction)`.
  - `luck_threshold(configs, outcomes, signals, n_perm=100, seed=0)`: cache
    nhóm `(year, hour)`, lấy `max(t)` trong các tổ hợp `n >= 200` mỗi lượt,
    tính `p95_max_t = percentile(95)`.
- Tạo `tests/test_luck.py` (4 test). TDD: FAIL (`ModuleNotFoundError`) →
  `python -m pytest -q`: **164 passed in 13.17s**.

## Việc kế tiếp

1. Tech Lead review Task 7 & Task 8 trên `dev`.
2. Tiếp theo là **Task 9** (`qlab/gates.py`, `tests/test_gates.py`,
   `docs/reports/V1.md`).

## Đang chờ PO

- Duyệt merge `dev` → `main` mốc `rules-frozen` (tùy chọn).
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1.
- Xác nhận commission XAUUSD (Exness Raw Spread), tick 2026 & nguồn M1 2017–2025.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
