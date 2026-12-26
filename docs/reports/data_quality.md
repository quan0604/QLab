# Báo cáo chất lượng dữ liệu M1 (XAUUSD)

**Trạng thái:** **Đã nạp dữ liệu thật** từ Exness MT5 (`C:\QLab\data\xauusd_m1_raw.csv` → `C:\QLab\data\m1.parquet`, không commit dữ liệu thô).

> **Nguồn:** `Exness-MT5Trial7` demo, `XAUUSD`, múi giờ `UTC`. Đã kiểm `time < 2026-01-01 UTC` (tuyệt đối không nạp dữ liệu 2026).

## Kết quả `ingest()` (`qlab.data.QualityReport`)

| Chỉ tiêu | Giá trị |
|---|---|
| Số dòng sạch đã nạp | **1.588.433** |
| Số dòng non-M1 đã loại trước `2021-07-02 10:06 UTC` | **3.479** *(nến gộp D1/H1 do server Exness không lưu M1 trước mốc này)* |
| Từ (UTC) | `2021-07-02 10:06:00+00:00` |
| Đến (UTC) | `2025-12-31 00:00:00+00:00` |
| Trùng timestamp (`duplicates`) | `0` |
| `daily_break_hour_utc` | `21` *(mùa hè đóng `20:56–20:58` mở `22:00–22:02`; mùa đông đóng `21:56–21:58` mở `23:00–23:02`)* |
| Số khoảng trống > 5 phút ngoài cuối tuần/nghỉ ngày | `124` |

## Độ phủ từng năm

| Năm | Vai trò | Số dòng | Từ (UTC) | Đến (UTC) | Số gap > 5 phút | Ghi chú |
|---|---|---|---|---|---|---|
| 2020 Q4 | Warmup | `0` | — | — | — | Exness MT5 không có M1 thật trước `2021-07-02 10:06 UTC` |
| 2021 | Discovery | `177.395` | `2021-07-02 10:06:00` | `2021-12-31 19:58:00` | `29` | Phủ nửa cuối năm (6 tháng) |
| 2022 | Discovery | `352.976` | `2022-01-02 00:00:00` | `2022-12-30 21:57:00` | `54` | Đủ năm |
| 2023 | Discovery | `351.899` | `2023-01-02 23:01:00` | `2023-12-29 21:57:00` | `12` | Đủ năm |
| 2024 | Validation | `354.351` | `2024-01-01 23:05:00` | `2024-12-31 21:57:00` | `15` | Đủ năm |
| 2025 | Validation | `351.812` | `2025-01-01 23:05:00` | `2025-12-31 00:00:00` | `14` | Đủ năm (dừng đúng trước 2026) |
| 2026 | Holdout | BỊ KHÓA | — | — | — | Cấm nạp |

## Lưu ý về dữ liệu thiếu `2020-10 .. 2021-07-02`

- Exness MT5 không lưu M1 thật trước `2021-07-02 10:06 UTC`. File gốc có `3.479` nến gộp (D1/H1/M15) nên đã lọc bỏ để tránh sai lệch chỉ báo/ATR/SL/TP.
- Kỳ Discovery `2021–2023` vẫn còn đủ nửa cuối 2021 + toàn bộ 2022 + toàn bộ 2023 (tổng **882.270** nến M1 thật).
- Đã sửa lỗi làm tròn `break_start_hour` trong `qlab/data.py` (`+30 phút` thay vì `+1 phút`) kèm test `test_ingest_handles_early_2057_summer_break_utc` vì Exness đóng nến cuối trước nghỉ ngày ở `:56–:58`.
