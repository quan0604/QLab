# AGENTS.md — Quy tắc làm việc QLab

## Nhánh (bắt buộc)

- Chỉ có đúng 2 nhánh: `main` và `dev`. Mọi việc làm trực tiếp trên `dev`.
- Không tạo nhánh phụ, không merge/push vào `main` khi chưa được PO duyệt.
  Mốc merge `main` cho phép: trước `rules-frozen`, V0, V1, V3 (PO duyệt từng mốc).
- Tag `rules-frozen` gắn trên `dev` sau review Task 6, trước khi chạy dữ liệu thật.

## Phạm vi file

- Chỉ tạo/sửa file thuộc File Structure trong `PLAN.md`. Cần thêm file thì ghi
  lý do vào `docs/DECISIONS.md` trước, không tự ý tạo file thừa
  (không brief, backup, `_v2`, báo cáo tiến độ ngoài danh sách task).
- Mỗi lúc chỉ làm một task (Task 0 → Task 10 trong `PLAN.md`).

## Khóa dữ liệu và luật

- Không nạp Validation trước khi có file unlock hợp lệ (tối đa 20 tổ hợp);
  Holdout 2026 khóa hoàn toàn trong plan này, không nạp 2026 dưới bất kỳ unlock nào.
- Không đọc tín hiệu 2026; spread 2026 chỉ dùng để tính `spread_by_hour` × 1.25.
- Discovery 2018–2022, Validation 2023–2025. Nạp nến trước kỳ chỉ để warmup.
- Sau tag `rules-frozen`: không đổi luật/cổng/không gian quét. Chỉ sửa lỗi code
  lệch với luật, ghi vào `docs/DECISIONS.md` rồi chạy lại toàn bộ.

## Repo public — an toàn dữ liệu/secret

- Repo `quan0604/QLab` là public. Tuyệt đối không commit dữ liệu thị trường
  thật, CSV ngoài `tests/`, file `*.ex5`, thông tin tài khoản, API key, token.
- Trước mọi commit: chạy `git status` kiểm tra; tôn trọng `.gitignore`
  (`data/`, `tmp/`, `.env`, `*.key`, `*.token`, cache Python).
- Dự án cũ `C:\AI Trading Copilot` chỉ đọc: không sửa/xóa/checkout đổi nhánh
  trong đó (dùng `git -C "C:\AI Trading Copilot" show <commit>:<path>`).

## Quy trình mỗi task

Mỗi task qua đủ vòng: viết test → cài đặt → test PASS → review độc lập →
cập nhật `PLAN.md`/`STATUS.md`/`HANDOFF.md` (và `docs/DECISIONS.md` nếu có
quyết định mới) → commit trên `dev` với thông điệp rõ ràng. Không tiền thật,
không chi phí phát sinh.
