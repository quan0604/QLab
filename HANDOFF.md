# HANDOFF — QLab

## Task hiện tại

Task 9 (cổng V1 và lệnh chạy V1) đã triển khai phần code/test/template trên
`dev` (từ `1436f5a`), trạng thái **Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/gates.py`: `load_gates()` (đọc `configs/gates.yaml`),
  `gate_v1(stats, luck_p95)` (dùng `t > luck_p95` nghiêm ngặt, trả đủ lý do
  trượt) và `gate_v3(stats)`.
- Sửa `qlab/run.py`: thêm `run_v1(root, n_perm=100, seed=0)` và CLI
  `python -m qlab.run v1` (tính sẵn 8 bảng `Outcomes` trên `Split.DISCOVERY`,
  lọc đúng `[trade_start, trade_end)`, quét 1.008 tổ hợp + `luck_threshold`).
- Tạo `docs/reports/V1.md`: template chờ dữ liệu M1 thật, `costs.yaml` thật
  và qua V0 (không ghi số liệu giả).
- Tạo `tests/test_gates.py` (4 test biên). TDD: FAIL (`ModuleNotFoundError`) →
  `python -m pytest -q`: **168 passed in 13.39s**.

## Việc kế tiếp

1. Tech Lead review Task 9 trên `dev`.
2. Tiếp theo là **Task 10** (bổ sung `gate_v2`, hàng xóm, gom nhóm tương quan
   trong `qlab/gates.py`, template `V2.md`/`V3.md`).

## Đang chờ PO

- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1/CSV.
- Xác nhận commission XAUUSD (Exness Raw Spread), tick 2026 & nguồn M1 2017–2025.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi `docs/rules.md`, `gates.yaml`, `space.yaml`.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
