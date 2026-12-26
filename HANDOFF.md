# HANDOFF — QLab

## Task hiện tại

Đã xong **`rules-v2`** (PR #3 đang mở, chưa merge) và đã điền
**`configs/costs.yaml`** (spread 2026 thật từ demo Exness × 1.25 + commission
tạm `0.07`). Đang chờ PO xuất **M1 `2020-10..2025-12`** từ MT5 (`Max bars =
Unlimited`) để nạp `ingest()` → V0 → V1 → V2 → V3.

## Đã xong lần này

- Mở PR #3 (`rules-v2`, `fd261f5`): Discovery `2021–2023`, Validation
  `2024–2025`, warmup `2020-10-01`, Holdout 2026 khóa, `v1.years_positive: 2`.
- Kết nối demo `Exness-MT5Trial7` (`XAUUSD`, contract 100 oz, digits 3):
  - Lấy `spread_by_hour × 1.25` từ **26.591.842 tick 2026** (`2026-01-05` →
    `2026-12-17 UTC`, chỉ đọc spread).
  - Điền tạm `commission_per_oz: 0.07` (biểu phí chính thức Exness Raw Spread,
    ghi rõ tại `docs/DECISIONS.md` mục 10).

## Việc kế tiếp

1. Khi PO chỉnh `Max bars = Unlimited` và xuất M1 `2020-10..2025-12` từ MT5
   (không có 2026) → chạy `ingest()` → cập nhật `docs/reports/data_quality.md`.
2. Chạy **V0** trên 1 quý trong `2021–2023` mà demo có đủ M1 → V1 → V2 → commit
   `configs/unlock_validation.json` → V3 (1 lần).

## Đang chờ PO

- Duyệt merge PR #3 (`rules-v2`): `https://github.com/quan0604/QLab/pull/3`.
- Chỉnh MT5 `Max bars in chart = Unlimited`, tải/xuất M1 `2020-10..2025-12`
  (không có 2026) và đặt trong `data/` (không commit).
- Khi market mở cửa: đặt & đóng 1 lệnh demo `0.01` lot `XAUUSD` để đối chiếu
  lại `commission_per_oz = 0.07`.

## Rủi ro, câu hỏi mở

- `commission_per_oz = 0.07` đang là giá trị tạm theo biểu phí chính thức,
  cần xác minh bằng lệnh demo thật khi market mở.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
