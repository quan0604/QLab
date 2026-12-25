# HANDOFF — QLab

## Task hiện tại

Task 7 (code xong, **`Chờ PO`** chạy Strategy Tester) và **Task 8 Xong**
(`fdbdfa9`). Chuyển sang **Task 9** (`qlab/gates.py`, `tests/test_gates.py`,
`qlab.run v1`, `docs/reports/V1.md`). Chưa merge `main`.

## Đã xong lần này

- Tech Lead review Task 7 (`80f7968`) và Task 8 (`fdbdfa9`):
  - `git diff rules-frozen -- docs/rules.md configs/gates.yaml configs/space.yaml` rỗng.
  - `QLab_RefEA.mq5` khóa `MQL_TESTER`, cố định 1 tổ hợp, đúng luật DST/ATR/Donchian.
  - `compare()`, `random_entry_check()`, `permute_signal()`, `luck_threshold()` đúng spec.
  - `python -m pytest -q`: **164 passed in 13.11s**.
- Tick `PLAN.md`, cập nhật `STATUS.md` và push `origin/dev`.

## Việc kế tiếp

1. Giao brief **Task 9** (cài cổng `gate_v1`/`gate_v2`/`gate_v3` + CLI
   `python -m qlab.run v1` + template `V1.md`) và **Task 10** (phần code).
2. Khi PO cung cấp dữ liệu thật + commission và qua **V0**, chạy thật V1 → V2 → V3.

## Đang chờ PO

- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1/CSV.
- Xác nhận commission XAUUSD (Exness Raw Spread), tick 2026 & nguồn M1 2017–2025.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
