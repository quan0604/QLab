# HANDOFF — QLab

## Task hiện tại

Task 0 đã **Xong** (reviewed trên `dev`, commit `73d9ec420bad`). Chuyển sang
**Task 1** (khung dự án và khóa dữ liệu). Chưa merge `main`.

## Đã xong lần này

- Tech Lead review Task 0 đạt: đúng 2 nhánh `main`/`dev`, không file thừa,
  không lộ dữ liệu/secret, `tools/` byte-identical với `ac86e68` (`6ed12c86c6f3`,
  `383684a21c08`), `20891f4` ghi rõ "không tìm thấy" hàm chấm R.
- Sửa lỗi wording trong `docs/DECISIONS.md` (`commission_per_oz`: khứ hồi,
  bỏ chữ "(một chiều)" mâu thuẫn).

## Việc kế tiếp

1. Giao brief Task 1 cho agent triển khai trên nhánh `dev`: tạo
   `qlab/data.py`, `tests/test_data.py`, `docs/rules.md`, `configs/gates.yaml`.
2. Theo vòng: test FAIL → cài đặt → `pytest` PASS → review độc lập → commit.

## Đang chờ PO

- Xác nhận tài khoản Exness Raw Spread và mức commission XAUUSD thực tế
  trước Task 4 (Tech Lead đề xuất Raw Spread).
- Xác minh vị trí tick 2026 và nguồn M1 2017–2025 (Task 2/4).
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa nếu còn ảnh hưởng đánh giá.

## Rủi ro, câu hỏi mở

- `tools/tick_inventory.py` ở `ac86e68` import `parity_schema`
  (`InvalidData`, `parse_time_ms`) — file này chưa chép theo danh sách Task 0,
  nên tool chưa chạy độc lập; cần quyết định ở task dùng nó (Task 2/4).
- Chưa rõ H1/H2 cũ đã xem dữ liệu 2026 chưa; cần xác minh trước khi dùng
  spread tick 2026 cho `spread_by_hour`.
- Repo public: mọi commit phải qua kiểm `git status`/`.gitignore` trước.
