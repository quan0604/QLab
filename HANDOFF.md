# HANDOFF — QLab

## Task hiện tại

Task 2 (code xong, `Chờ PO` dữ liệu M1 thật), **Task 3 Xong** (`6cbfae7`),
**Task 4 Xong** (`808e052` + fix biên `entry_idx >= cand_cutoff`). Chuyển sang
**Task 5** (tín hiệu và bộ lọc). Chưa merge `main`.

## Đã xong lần này

- Tech Lead review Task 2–4: đúng phạm vi, không file thừa, không lộ dữ liệu,
  đúng 2 nhánh `main`/`dev`.
- Phát hiện và vá 1 edge case trong `qlab/engine.py`: nếu nến vào mở lúc/sau
  `20:00 UTC` (`entry_idx >= cand_cutoff`) thì bỏ qua (`nan`/`NaT`), tránh trả
  về `exit_time < entry_time`. Thêm test hồi quy tương ứng.
- Chạy `python -m pytest -v`: **35 passed**; tick `PLAN.md`, cập nhật
  `STATUS.md` và push `origin/dev`.

## Việc kế tiếp

1. Giao brief **Task 5** (`qlab/signals.py`, `tests/test_signals.py`) trên `dev`.
2. Sau Task 5 là **Task 6** (`space.py`, `metrics.py`, `space.yaml`), review
   đối chiếu toàn bộ luật rồi gắn tag `rules-frozen`.

## Đang chờ PO

- Xác nhận commission XAUUSD (Exness Raw Spread) & vị trí tick 2026 cho `costs.yaml`.
- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
