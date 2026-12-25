# HANDOFF — QLab

## Task hiện tại

Toàn bộ **code + unit test (Task 0–10)** đã hoàn tất và qua review trên nhánh
**`dev`** (**172 passed**), đã khóa tag **`rules-frozen`** (`5e19845`). Chưa
merge `main`. Phần chạy dữ liệu thật (Task 2, 7, 9, 10) đang **Chờ PO**.

## Đã xong lần này

- Tech Lead review Task 9 (`fb121e1`) và Task 10 (`2e6ca6c`):
  - `git diff rules-frozen -- docs/rules.md configs/gates.yaml configs/space.yaml` rỗng.
  - Không tạo sớm `configs/unlock_validation.json`, không bịa số liệu `V0–V3.md`.
  - `_validate_unlock` bắt buộc cả `"ids"` (1..20) và `"commit"` không rỗng.
  - `python -m pytest -q`: **172 passed in 13.64s**.
- Tick `PLAN.md`, cập nhật `STATUS.md` và push `origin/dev`.

## Việc kế tiếp

1. Khi PO sẵn sàng: cung cấp M1 2017–2025, commission Exness Raw Spread và
   tick 2026 (chỉ lấy `spread_by_hour × 1.25`).
2. Chạy **V0** (`QLab_RefEA.mq5` trên Strategy Tester) → đạt mới chạy
   `qlab.run v1` → `qlab.run v2 --unlock-out configs/unlock_validation.json`
   → commit file unlock → `qlab.run v3 --unlock configs/unlock_validation.json`.

## Đang chờ PO

- Xác nhận nguồn M1 2017–2025, tick 2026 & commission XAUUSD (Exness Raw Spread).
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1/CSV.
- Quyết định merge `dev` → `main` (mốc `rules-frozen` + hoàn thiện toàn bộ engine).

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
