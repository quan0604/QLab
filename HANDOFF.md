# HANDOFF — QLab

## Task hiện tại

Task 4 (chi phí và bảng kết cục) đã triển khai trên `dev` (sau commit Task 3
`6cbfae7`), trạng thái **Chờ review**. Chưa merge `main`.

## Đã xong lần này

- Tạo `qlab/costs.py`: `Costs` (24 giờ `spread_by_hour`, `commission_per_oz`,
  `slip_r=0.02`, `mult=1.0`, kiểm không âm) và `load_costs(path)`.
- Tạo `configs/costs.yaml`: **PLACEHOLDER** chờ PO xác nhận commission Exness
  Raw Spread và tick 2026 (`spread_by_hour × 1.25`).
- Tạo `qlab/engine.py`: `Outcomes` và `build_outcomes(m1, tf, k_sl, m_tp, costs)`
  khớp đúng luật Bid/Ask, SL+TP cùng phút = SL, gap qua SL khớp `open`,
  TP limit = 0 slip thoát, đóng cửa 20:00 UTC / sớm cuối ngày, giá thật khi gap.
- Tạo `tests/test_engine.py` (9 test cases, gồm đúng số mẫu `-1.04 / 1.48 / -1.54`,
  Short đối xứng, commission + `mult=1.5`). TDD: FAIL (`ModuleNotFoundError`) →
  `python -m pytest -v`: **34 passed**.

## Việc kế tiếp

1. Tech Lead review Task 2–4 trên nhánh `dev`.
2. Sau khi đạt, chuyển sang **Task 5** (tín hiệu và bộ lọc).

## Đang chờ PO

- Xác nhận commission XAUUSD (Exness Raw Spread) & vị trí tick 2026 cho `costs.yaml`.
- Xác minh nguồn M1 2017–2025 (Dukascopy/Exness MT5) cho `data_quality.md`.
- Xác minh H1/H2 cũ đã xem dữ liệu 2026 chưa.

## Rủi ro, câu hỏi mở

- Bare `pytest` chưa tự add `C:\QLab` vào `sys.path`; chạy bằng `python -m pytest`.
- `tools/tick_inventory.py` import `parity_schema` chưa chép (xử lý khi cần).
- Repo public: luôn kiểm `git status`/`.gitignore` trước mỗi commit.
