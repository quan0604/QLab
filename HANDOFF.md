# HANDOFF — QLab

## Task hiện tại

Task 0 (khởi tạo dự án và kế thừa) — đã xong phần implement, đang chờ review
độc lập trên nhánh `dev`. Chưa merge `main`.

## Đã xong lần này

- Tạo `.gitignore`, `README.md`, `AGENTS.md`, `PLAN.md` (chép nguyên),
  `STATUS.md`, `HANDOFF.md`, `docs/DECISIONS.md`, `docs/INHERITED.md`.
- Chép nguyên vẹn (byte-identical với `ac86e68`): `tools/tick_inventory.py`,
  `tools/gd1_audit.py`. Không chép preset A/B/C, Pine, báo cáo cũ hay dữ liệu thô.
- Đối chiếu `20891f4`: `tools/gd1_spread_stats.py` không có hàm chấm R riêng
  (ghi "không tìm thấy" trong `docs/INHERITED.md`, không tự viết lại theo trí nhớ).

## Việc kế tiếp

1. Review Task 0; nếu đạt thì chuyển `STATUS.md` sang Done và bắt đầu Task 1.
2. Task 1: `qlab/data.py` (khóa Split), `tests/test_data.py`, `docs/rules.md`,
   `configs/gates.yaml` theo `PLAN.md`, theo vòng test → review → commit.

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
