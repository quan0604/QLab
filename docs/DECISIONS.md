# DECISIONS — QLab

Ghi nối tiếp các quyết định đã chốt. Mục mới thêm ở cuối, không sửa quyết
định cũ; muốn đổi phải ghi quyết định thay thế và lý do.

## 1. Quy tắc git và nhánh

- Chỉ 2 nhánh `main` và `dev`; không mở nhánh phụ. Làm việc trực tiếp trên `dev`.
- Merge vào `main` chỉ khi PO duyệt ở các mốc lớn: trước `rules-frozen`, V0, V1, V3.
- Tag `rules-frozen` gắn trên `dev` sau review Task 6, trước khi chạy dữ liệu
  thị trường thật lần đầu. Sau tag này chỉ sửa lỗi code lệch với luật, ghi vào
  file này rồi chạy lại toàn bộ.

## 2. Repo public và an toàn dữ liệu

- Repo `quan0604/QLab` là public → siết `.gitignore` (`data/`, `tmp/`, `*.ex5`,
  `*.csv` ngoài `tests/`, `.env`, `*.key`, `*.token`, `__pycache__/`,
  `.pytest_cache/`) và kiểm `git status` trước mọi commit.
- Tuyệt đối không commit dữ liệu thị trường thật, thông tin tài khoản, API key hay token.

## 3. H1/H2 cũ

- H1/H2 cũ đã dừng. Chưa rõ trước đây đã xem dữ liệu 2026 chưa — cần xác minh
  nếu việc này còn ảnh hưởng đánh giá (đặc biệt khi dùng spread tick 2026).

## 4. Broker và tài khoản

- Broker: Exness. Tech Lead đề xuất tài khoản **Raw Spread**, chờ PO xác nhận
  mức commission XAUUSD thực tế trước Task 4.

## 5. Dữ liệu

- PO chưa chắc vị trí tick 2026 và M1 2017–2025 (cần xác minh ở Task 2/4).

## 6. Quy ước hiểu plan (áp dụng trước tag `rules-frozen`)

1. `years_positive` = số năm dương lịch UTC có tổng R > 0;
   `t = e / (std / sqrt(n))` dùng `ddof=1`.
2. Tín hiệu xét trên nến đã đóng (`M15`/`H1`), vào ở giá mở nến kế tiếp; kiểm
   lọc `session` theo giờ vào. `asia` lấy M1 `[00:00 UTC, 08:00 Europe/London)`;
   `nyorb` lấy M1 `[09:30, 10:00) America/New_York`.
3. `commission_per_oz` tính `$/oz` khứ hồi (round-turn, gồm cả mở và đóng lệnh);
   `spread_by_hour` gồm 24 giá trị UTC (0–23) từ trung vị spread tick 2026 × 1.25.
4. Tag `rules-frozen` gắn trên `dev` sau review Task 6, trước khi chạy dữ liệu
   thị trường thật.

## 7. Merge `dev` → `main` tại `805071d`

- Ngày 2026-12-25: merge `dev` → `main` tại commit `805071d` theo duyệt trực
  tiếp của PO (`"merge vaof main di"`).
- Từ đợt sửa sau `805071d`, mọi đợt merge vào `main` mở PR `dev` → `main` để
  người review kiểm tra trước khi PO duyệt merge.

## 8. Sửa lỗi A.1–A.4 và B.5–B.8 sau `rules-frozen` (trước khi chạy dữ liệu thật)

- Sửa các lỗi kỹ thuật A.1–A.4 (Đợt 1, commit `ae6c6f2`) và B.5–B.8 (Đợt 2)
  theo báo cáo review `QLAB_REVIEW_805071d.md` *trước khi chạy bất kỳ dữ liệu
  thị trường thật nào*:
  - A.1: chặn rò rỉ nến M1 `23:00–23:59 UTC` mùa hè vào biên Á (`asia`).
  - A.2/A.3: bổ sung `entry_time` vào `Outcomes`; thống nhất `select_trades`,
    `luck`, và lọc phiên/khung `[trade_start, trade_end)` theo `entry_time`.
  - A.4: thêm `require_nonzero_costs()` chặn chi phí placeholder `0.0`.
  - B.5: ghi báo cáo đầy đủ V1, V2, V3 ra `docs/reports/`.
  - B.6: khóa chạy lại V3 và đối chiếu file unlock đã commit trong git.
  - B.7: thêm helper xuất giá `entry, sl, tp, exit` và CLI `python -m qlab.run v0`.
  - B.8: thêm `requirements.txt`.
- **Không đổi** `docs/rules.md`, `configs/gates.yaml`, `configs/space.yaml`
  (giữ nguyên tag `rules-frozen`).

## 9. Đổi mốc dữ liệu và cổng `rules-v2` (2026-12-26, PO duyệt trước mọi lần chạy thật)

- Lý do: PO muốn dùng dữ liệu gần hơn; chưa có bất kỳ lần chạy dữ liệu thị
  trường thật nào.
- Mốc mới:
  - Warmup: từ `2020-10-01`.
  - Discovery: `2021-01-01` đến `2023-12-31` (`[2021-01-01, 2024-01-01)` UTC).
  - Validation: `2024-01-01` đến `2025-12-31` (`[2024-01-01, 2026-01-01)` UTC).
  - Holdout 2026: **vẫn khóa hoàn toàn**.
- Cổng `configs/gates.yaml`:
  - `v1.years_positive`: `3` → `2` (trên 3 năm Discovery 2021–2023).
  - `v3.years_positive`: giữ `2` (trên 2 năm Validation 2024–2025).
  - Mọi ngưỡng khác và `configs/space.yaml` giữ nguyên.
- Chi phí (theo duyệt PO): dùng demo **Exness Raw Spread** (không dùng tick OANDA
  cũ); commission lấy từ lịch sử một lệnh demo `0.01` lot đổi ra `$/oz` khứ
  hồi và đối chiếu biểu phí Exness; `spread_by_hour` = trung vị tick 2026 của
  chính demo này theo giờ UTC × `1.25` (chỉ lấy spread).
- Gắn tag mới **`rules-v2`**, giữ nguyên các tag cũ (`rules-frozen`, `engine-v2`).

## 10. Điền `configs/costs.yaml` (commission tạm thời & spread 2026 demo Exness)

- Ngày 2026-12-26 (thứ Bảy, market `XAUUSD` đóng cửa nên chưa đặt được lệnh
  demo `0.01` lot).
- Theo PO duyệt:
  - `commission_per_oz: 0.07` `$/oz` khứ hồi — **dùng tạm** theo biểu phí chính
    thức Exness Raw Spread (`$3.50/lot` mỗi chiều = `$7.00/lot` khứ hồi, chia
    `100 oz/lot`). **Chờ đối chiếu lại bằng 1 lệnh demo `0.01` lot khi market
    mở cửa**; nếu khác thì cập nhật lại `configs/costs.yaml` và chạy lại.
  - `spread_by_hour`: trung vị `ask - bid` từ **26.591.842 tick 2026** của
    chính demo `Exness-MT5Trial7` (lấy mẫu đều cả 12 tháng: `2026-01-05` đến
    `2026-12-17 UTC`, chỉ đọc spread, không đọc tín hiệu) × `1.25`. Mọi giờ đều
    `> 0` (`0.05625`–`0.13875 $/oz`). Không dùng tick OANDA cũ.
- Nguồn M1 `2020-10..2025-12`: PO chọn **xuất từ MT5 sau khi chỉnh
  `Max bars in chart = Unlimited`**.

## 11. Quy tắc chạy lại V0 (đồng bộ spread, custom symbol, kiểm `2022-11-03`)

- Ngày 2026-12-26: V0 lần đầu **CHƯA ĐẠT**, không chạy V1, không nới tiêu chí.
- Đồng bộ đầu vào cho V0 parity: cả Python và EA dùng cùng spread của quý kiểm
  `Q4 2022` (`--spread-file data/spread_q4_2022.json`, trung vị `0.062 $/oz`).
  Đây chỉ là đồng bộ đầu vào, **không đổi** quy tắc `max_price_diff <= 1 spread`.
- Độ phủ dữ liệu M1 thật thực tế bắt đầu từ **`2021-07-02 10:06 UTC`** (đã lọc bỏ
  `3.479` nến gộp D1/H1 trước đó).
- So sánh spread thật `2021–2023` (trung vị `0.0620 $/oz` cả 24 giờ) với mô
  hình `2026 × 1.25`: 23/24 giờ mô hình cao hơn (`0.1000–0.13875`); riêng giờ
  **`H21 UTC`** mô hình thấp hơn (`0.05625 < 0.0620`, ngoài phiên London/NY và
  sau giờ đóng lệnh `20:00 UTC`).
- Giải thích lệnh lệch `2022-11-03`: lệnh trước (`08:30`) chạm TP trong phút
  `09:45` (`09:45:03` trên EA). Python đặt `busy_until_ns = 09:45:00` và kiểm
  `t_ns < busy_until_ns` nên vào lệnh mới ngay `09:45:00`; EA chỉ mở lệnh mới ở
  tín hiệu kế tiếp `11:30:00`.
- `commission_per_oz = 0.07` vẫn là giá trị tạm; chờ đối chiếu bằng lệnh demo
  `0.01` lot khi market mở cửa.
