# HANDOFF — QLab

## Task hiện tại

Đợt 1 (**A.1–A.4**, commit `ae6c6f2`) và Đợt 2 (**B.5–B.8, C.9, C.11**) đã
hoàn tất trên nhánh **`dev`** sau mốc `main` tại `805071d`. **Chưa merge `main`,
chưa gắn tag `engine-v2`.**

## Đã xong lần này

- Đợt 1 (`ae6c6f2`): sửa nhìn trước `asia` mùa hè (`_date_ord(m1_lon) == m1_utc_day`),
  thêm `Outcomes.entry_time` và đồng bộ `select_trades`/`luck`/`run` theo
  `entry_time`, thêm `require_nonzero_costs()` chặn placeholder `0.0`.
- Đợt 2:
  - B.5: `run_v1`/`run_v2`/`run_v3` ghi báo cáo đầy đủ vào `docs/reports/V{1,2,3}.md`
    (hỗ trợ `--report-out`).
  - B.6: `run_v3` chặn chạy lại nếu `V3.md` đã có kết quả thật và kiểm tra file
    `unlock` đã được commit trong git (`verify_git=True` mặc định).
  - B.7: thêm `simulate_trades_with_prices()`, `run_v0()`, CLI `python -m qlab.run v0`.
  - B.8: tạo `requirements.txt` (`numpy, pandas, pyyaml, pyarrow, pytest, tzdata`).
  - C.9: ghi mục 7 & 8 vào `docs/DECISIONS.md`; giữ nguyên `rules-frozen`.

## Việc kế tiếp

1. Review Đợt 1–2 trên `dev`; nếu đạt, mở PR `dev` → `main` để PO duyệt merge
   và gắn tag `engine-v2`.
2. Khi PO cung cấp dữ liệu thật + commission, chạy: `ingest()` → `v0` → `v1`
   → `v2 --unlock-out configs/unlock_validation.json` → commit unlock → `v3`.

## Đang chờ PO

- Nguồn M1 2017–2025, tick 2026 & commission XAUUSD (Exness Raw Spread).
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ `2022-10-01..2022-12-31` + xuất M1/CSV.
- Duyệt PR `dev` → `main` sau review Đợt 1–2 (trước đây `main` ở `805071d`).

## Rủi ro, câu hỏi mở

- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi làm inventory tick 2026).
- `configs/costs.yaml` đang là placeholder (`0.0`); `run_v1/v2/v3` sẽ từ chối chạy.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
