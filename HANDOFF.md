# HANDOFF — QLab

## Task hiện tại

**Kết thúc plan nghiên cứu — KẾT LUẬN: DỪNG tại V1 (`0 / 1.008` qua cổng).**
Không chạy V2, không tạo `configs/unlock_validation.json`, không mở
Validation (`2024–2025`), không đụng Holdout (`2026`).

## Đã xong lần này

- Chạy thật **`python -m qlab.run v1 --root . --n-perm 100 --seed 0`** trên
  Discovery `2021-07-02..2023-12-31` (`882.270` nến M1 thật Exness, `24m19s`):
  - Ngưỡng may rủi (`p95_max_t`, 100 lượt): **`2.4499`**.
  - Qua `n >= 200`: `511` | `pf >= 1.15`: `67` | `e >= 0.08`: `44` |
    `years_positive >= 2`: `176` | **`t > luck_p95`: `0`**.
  - **Tổng qua V1: `0 / 1.008`**.
- Ghi bảng đầy đủ 1.008 dòng vào `docs/reports/V1.md`, tick `PLAN.md`, cập
  nhật `STATUS.md` và push `origin/dev`.

## Việc kế tiếp

1. PO quyết định duyệt merge **PR #3** (`rules-v2` + `costs.yaml` + `data_quality.md`
   + `V0 PASS` + `V1 = 0/1.008`).
2. Nếu muốn thử vòng nghiên cứu mới (giả thuyết khác / khung lớn hơn / thêm
   dữ liệu `2018–2021` từ Dukascopy): lập **plan mới** (tuyệt đối không sửa
   lại cổng để cứu lần chạy này).

## Đang chờ PO

- Duyệt merge **PR #3**: `https://github.com/quan0604/QLab/pull/3`.
- Quyết định đóng vòng nghiên cứu này (DỪNG) hay lập plan nghiên cứu mới.

## Rủi ro, câu hỏi mở

- Validation (`2024–2025`) và Holdout (`2026`) **chưa từng bị mở hay đọc tín
  hiệu** — hoàn toàn nguyên vẹn cho plan sau (nếu có).
- `commission_per_oz = 0.07` đã khớp Contract Spec MT5 (`3.5 USD/lô` mỗi chiều),
  vẫn nên kiểm lại 1 lệnh demo `0.01` lot khi market mở nếu chạy dự án mới.
