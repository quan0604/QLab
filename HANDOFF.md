# HANDOFF — QLab

## Task hiện tại

**Dữ liệu M1 thật (`data/m1.parquet`) đã nạp xong** (**1.588.433** nến,
`2021-07-02..2025-12-31`, 0 duplicate, không có 2026) và **`configs/costs.yaml`**
đã điền spread 2026 thật × 1.25 + commission tạm `0.07`. Sẵn sàng chạy **V0**!

## Đã xong lần này

- Vá `qlab/data.py` (`break_start_hour` làm tròn `+30m` để khớp nến cuối
  `20:56–20:58` mùa hè của Exness) + test `test_ingest_handles_early_2057_summer_break_utc`
  (7/7 `test_ingest.py` PASS).
- Lọc bỏ `3.479` nến gộp D1/H1 trước `2021-07-02 10:06 UTC`, chạy `ingest()`
  ra `data/m1.parquet` (`1.588.433` dòng) và cập nhật `docs/reports/data_quality.md`.

## Việc kế tiếp

1. **V0:** PO biên dịch `mql5/QLab_RefEA.mq5` và chạy Strategy Tester trên
   **`2022-10-01..2022-12-31`** (`InpBrokerUtcOffsetHours=0`, xuất CSV
   `qlab_ref_ea.csv` về `data/`), rồi mình chạy `python -m qlab.run v0`.
2. V0 đạt → chạy `v1` → `v2 --unlock-out configs/unlock_validation.json` →
   commit file unlock → `v3` (chạy 1 lần).

## Đang chờ PO

- Duyệt merge **PR #3 (`rules-v2`)**: `https://github.com/quan0604/QLab/pull/3`.
- Chạy Strategy Tester `QLab_RefEA.mq5` kỳ **`2022-10-01..2022-12-31`** và lưu
  `qlab_ref_ea.csv` vào `C:\QLab\data\`.
- Khi market mở cửa: đặt & đóng 1 lệnh demo `0.01` lot `XAUUSD` để đối chiếu
  lại `commission_per_oz = 0.07`.

## Rủi ro, câu hỏi mở

- Exness MT5 không có M1 thật trước `2021-07-02 10:06 UTC` (đã ghi rõ trong
  `docs/reports/data_quality.md`).
- `commission_per_oz = 0.07` là giá trị tạm theo biểu phí chính thức Exness.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
