# HANDOFF — QLab

## Task hiện tại

Task 6 (không gian quét, chỉ số, khóa luật) đã triển khai trên `dev` (từ
`fe09fe5`), trạng thái **Chờ review**. **Chưa merge `main`, chưa gắn tag
`rules-frozen`.**

## Đã xong lần này

- Tạo `configs/space.yaml`: 8 trigger × 3 trend × 2 vol × 3 session × 2 tf ×
  2 sl × 2 tp (1.152), loại `(nyorb, london|both)` (-96) và `(vwap, vwap)`
  (-48) → đúng **1.008** tổ hợp.
- Tạo `qlab/space.py`: `Config` (property `id`), `all_configs(path=None)`.
- Tạo `qlab/metrics.py`: `Trades`, `Stats`, `select_trades()` (1 vị thế tại 1
  thời điểm, tối đa 2 lệnh/ngày UTC, tôn trọng `session_mask` và bỏ `nan`),
  `summarize()` (`pf`, `e`, `t = e/(std/√n)`, `years_positive`, `max_dd` ghép
  `risk_per_trade=0.0025`, `total_r_without_best_year`).
- Tạo `tests/test_space.py` & `tests/test_metrics.py` (10 test mới).
  TDD: FAIL (`ModuleNotFoundError`) → `python -m pytest -q`: **155 passed**.

## Việc kế tiếp

1. Tech Lead review Task 5 & Task 6 đối chiếu `docs/rules.md`, `gates.yaml`,
   `space.yaml` với code → gắn tag `rules-frozen` trên `dev`.
2. Sau `rules-frozen`, chuyển sang **Task 7** (V0 — EA mẫu và đối chiếu).

## Đang chờ PO

- Xác nhận commission XAUUSD (Exness Raw Spread) & vị trí tick 2026 cho `costs.yaml`.
- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- `configs/costs.yaml` đang là placeholder (`0.0`); phải điền số thật trước V0/V1.
- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
