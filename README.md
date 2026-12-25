# QLab

QLab là research engine quét 1.008 tổ hợp chiến lược trong ngày trên XAUUSD,
lọc qua các cổng V0–V3 và trả về tối đa 3 ứng viên (có thể là 0). Mọi chỉ số
tính sau chi phí, đơn vị R; thời gian lưu và tính bằng UTC. Chi tiết luật,
cổng và không gian quét nằm trong `PLAN.md` (Task 0–10) và được khóa bằng tag
`rules-frozen` trước lần chạy đầu tiên trên dữ liệu thị trường thật.

## Cách chạy dự kiến

Chưa có code chạy ở Task 0. Khi các task tiếp theo hoàn tất:

```powershell
python -m pytest tests/          # toàn bộ test (dữ liệu giả, không commit CSV thật)
python -m qlab.run v1            # V1 trên Discovery (Task 9)
# V2/V3 theo Task 10; Validation chỉ mở bằng file unlock (xem configs/)
```

Yêu cầu dự kiến: Python 3.11+, numpy, pandas, pytest (numba nếu cần tốc độ).

## Thứ tự đọc tài liệu

1. `HANDOFF.md` — đang ở task nào, việc kế tiếp, đang chờ PO.
2. `STATUS.md` — bảng trạng thái Task 0 → Task 10.
3. `PLAN.md` — kế hoạch gốc Task 0–10, luật tín hiệu, cổng V0–V3.
4. `AGENTS.md` — quy tắc làm việc bắt buộc trên repo này.
5. `docs/DECISIONS.md` — quyết định đã chốt và quy ước hiểu plan.
6. `docs/INHERITED.md` — nguồn gốc file kế thừa từ dự án cũ (chỉ đọc).

Repo GitHub `quan0604/QLab` là **public**: tuyệt đối không commit dữ liệu thị
trường thật, CSV ngoài `tests/`, file `.ex5`, thông tin tài khoản, API key hay
token. Xem `.gitignore` và `AGENTS.md`.
