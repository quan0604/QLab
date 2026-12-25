# HANDOFF — QLab

## Task hiện tại

Task 5 (`fe09fe5`) và Task 6 (`686840c`) đã **Xong**, đã gắn tag
**`rules-frozen`** trên `dev` trước khi chạy bất kỳ dữ liệu thị trường thật nào.
Chuyển sang **Task 7** (V0 — EA mẫu và đối chiếu). Chưa merge `main`.

## Đã xong lần này

- Tech Lead review Task 5–6 đối chiếu `docs/rules.md`, `configs/gates.yaml`,
  `configs/space.yaml`: khớp luật, zero lookahead (H1 đóng trước/tại bar đóng,
  Asia `[00:00 UTC, 08:00 London)`, NY ORB `[09:30, 10:00) NY`, squeeze dùng
  `shift(1)`, vol H1 dùng `shift(1)`).
- Chạy `python -m pytest -v`: **155 passed in 18.16s**.
- Tick `PLAN.md`, cập nhật `STATUS.md`, gắn tag **`rules-frozen`** và push
  `origin/dev` + tag.

## Việc kế tiếp

1. (Mốc PO) Hỏi PO duyệt PR/merge `dev` → `main` tại mốc `rules-frozen` (nếu
   muốn đồng bộ `main`).
2. Giao brief **Task 7** (`mql5/QLab_RefEA.mq5`, `tests/test_parity.py`,
   `qlab/run.py`, `docs/reports/V0.md`) và **Task 8** (`qlab/luck.py`).

## Đang chờ PO

- Duyệt merge `dev` → `main` mốc `rules-frozen` (tùy chọn trước V0).
- Xác nhận commission XAUUSD (Exness Raw Spread) & vị trí tick 2026 cho `costs.yaml`.
- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Sau tag `rules-frozen`: không đổi luật/cổng/không gian quét; chỉ sửa lỗi code
  lệch luật, ghi vào `docs/DECISIONS.md` rồi chạy lại toàn bộ.
- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
