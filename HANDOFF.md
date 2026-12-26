# HANDOFF — QLab

## Task hiện tại

**V0 PASS** trên `XAUUSD_V0` (`match_rate=0.9746`, `max_price_diff=0.00050`,
`random_entry_check PASS`). Đang chạy **V1** (`python -m qlab.run v1 --n-perm 100
--seed 0`) trên Discovery `2021–2023` (thực tế `2021-07-02..2023-12-31`).

## Đã xong lần này

- PO tạo custom symbol `XAUUSD_V0` (mở phiên thứ Sáu `00:00–22:00`), import
  `xauusd_v0_mt5.csv` (`spread=62`), chạy Strategy Tester `2022.10.01–2022.12.31`.
- Xác nhận ngay trong Contract Spec `XAUUSD` MT5 của PO: **`Phí = 3.5 USD/lô`**
  mỗi chiều = **`$0.07/oz` khứ hồi** (khớp 100% `configs/costs.yaml`).
- Thêm `--trade-start`/`--trade-end` vào `qlab.run v0`, sinh trực tiếp
  `docs/reports/V0.md`: **`V0 PASS: match_rate=0.9746, max_price_diff=0.00050`**
  (`entry diff = 0.00000`; `sl/tp/exit diff = 0.00050`; `EXIT_CODE=0`).

## Việc kế tiếp

1. Hoàn tất **V1** (`docs/reports/V1.md`) và báo kết quả đầy đủ cho PO.
2. Nếu có tổ hợp qua V1 → chạy **V2** → commit `configs/unlock_validation.json`
   → chạy **V3** (1 lần duy nhất).

## Đang chờ PO

- Duyệt merge **PR #3 (`rules-v2`)**: `https://github.com/quan0604/QLab/pull/3`.
- Khi market mở cửa: đối chiếu lại `commission_per_oz = 0.07` bằng 1 lệnh demo
  `0.01` lot (dù contract spec đã ghi rõ `3.5 USD/lot` mỗi chiều).

## Rủi ro, câu hỏi mở

- `H21 UTC` có `model_26x1.25 = 0.05625 < 0.0620` (ngoài phiên, sau `20:00 UTC`).
- 3 lệnh lệch duy nhất ở V0 (`2022-10-14 09:00`, `2022-10-28 07:15`,
  `2022-11-03 09:45`) cùng do `t_ns < busy_until_ns` (Python cho vào lại đúng
  phút lệnh trước đóng).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
