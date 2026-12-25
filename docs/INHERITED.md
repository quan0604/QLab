# INHERITED — Nguồn gốc file kế thừa

Dự án cũ `C:\AI Trading Copilot` chỉ đọc qua
`git -C "C:\AI Trading Copilot" show <commit>:<path>` (không sửa/checkout).
Chỉ chép file thật sự dùng lại; không mang preset A/B/C, Pine, báo cáo/prompt
cũ hay dữ liệu thô. Bản chép byte-identical với blob nguồn (đối chiếu SHA-256
nội dung; QLab dùng object-format SHA-256 còn repo cũ SHA-1 nên tên blob khác
nhau nhưng nội dung từng byte giống hệt).

| File nguồn | Commit | File đích | Dùng cho task nào |
|---|---|---|---|
| `tools/tick_inventory.py` | `ac86e68bad66289a5abaf9565f55f8db27900d92` | `tools/tick_inventory.py` (chép nguyên vẹn, SHA-256 `6ed12c8…`) | Task 2 (kiểm/nạp M1), Task 4 (inventory tick 2026 để tính `spread_by_hour`; chỉ dùng đường dẫn đếm, không chép dữ liệu tick) |
| `tools/parity_schema.py` | `ac86e68bad66289a5abaf9565f55f8db27900d92` | `tools/parity_schema.py` (chép nguyên vẹn, SHA-256 `3b552d803c4e`) | Phụ thuộc trực tiếp của `tools/tick_inventory.py` (`InvalidData`, `parse_time_ms`; chỉ dùng stdlib) |
| `tools/gd1_audit.py` | `ac86e68bad66289a5abaf9565f55f8db27900d92` | `tools/gd1_audit.py` (chép nguyên vẹn, SHA-256 `383684a…`) | Task 7 (V0: audit/đối chiếu EA mẫu với Tester) |
| `src/mql5/EMA920_Pro_v31_Bot_v1.1.mq5` — chỉ tham chiếu, không chép: rule `FLOOR_STEP_V1`, `Gd1SizeLeg` (dòng ~1152–1180: `requested = MathFloor(raw/step) * step`, snap sai số ULP, trạng thái `BELOW_MIN`/`ABOVE_MAX`) và `Gd1ComputeLotPerTv` (dòng ~2108–2130: tỉ lệ lot từ tick value/size). `gd1_audit.py` cũng mang `LOT_RULE = "FLOOR_STEP_V1"` | `ac86e68bad66289a5abaf9565f55f8db27900d92` | — (tham chiếu tại nguồn cũ) | Task 4/7 (đối chiếu cách làm tròn lot/audit khi làm EA mẫu) |
| `tools/gd1_spread_stats.py` — cách chấm R ở `20891f4`: **không tìm thấy** hàm chấm R riêng. File chỉ thống kê spread theo lượt (CONFIG_ID + RUN_ID), gồm `nearest_rank_p90`, `spread_summary`; kiểm toàn bộ `tools/*.py` tại commit này không có `r_multiple`/`payoff_r`/hàm tính R. Không tự viết lại theo trí nhớ | `20891f4ea1d005263ce0ccc85fb5d1a1032b0c1b` | — (không chép) | — |
| `2026-12-25-qlab-research-engine.md` (ngoài git: `C:\Users\Thanh Thuy Tran\Downloads\`) | — | `PLAN.md` (chép nguyên) | Task 0–10 |

Lưu ý phụ thuộc: `tools/parity_schema.py` đã được chép nguyên vẹn từ `ac86e68`,
nên `tools/tick_inventory.py` import và chạy độc lập sạch sẽ.
