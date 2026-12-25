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
