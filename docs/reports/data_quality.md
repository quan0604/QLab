# Báo cáo chất lượng dữ liệu M1 (XAUUSD)

**Trạng thái:** Chưa nạp dữ liệu thật — chờ PO cung cấp/xác minh nguồn M1 2017-10-01..2025-12-31 (không có 2026).

> Không ghi số liệu khi chưa chạy `ingest()` trên dữ liệu thật. File dữ liệu
> thật đặt trong `data/` (đã được `.gitignore`), tuyệt đối không commit.

## Checklist chuẩn bị & xuất M1 cho PO

### Nguồn khuyến nghị
1. **Dukascopy (ưu tiên cho nghiên cứu 2017–2025):**
   - Tải XAUUSD M1 giá **Bid** từ `2017-10-01` đến `2025-12-31` (tuyệt đối **không** gồm ngày `>= 2026-01-01`).
   - Múi giờ nguồn: thường là `UTC`.
2. **Exness MT5 (nếu dùng broker):**
   - Mở `View → Symbols → XAUUSD → Bars`, chọn khung `M1`, khoảng `2017-10-01` đến `2025-12-31`, bấm `Request` rồi `Export Bars`.
   - Ghi lại chính xác múi giờ server broker (ví dụ: `UTC`, `Etc/GMT-2` mùa đông / `Etc/GMT-3` mùa hè — kiểm tra kỹ trước khi nạp; `ingest()` sẽ từ chối nếu `daily_break_hour_utc` không thuộc `{21, 22}`).

### Định dạng CSV đầu vào bắt buộc
Các cột bắt buộc (tên chính xác):

```text
time,open,high,low,close,tick_volume
```

- `time`: timestamp parse được bởi `pandas.to_datetime`, hiểu theo tham số `source_tz` rồi đổi sang UTC.
- Giá `open, high, low, close`: giá Bid, `high >= low`.
- Không được có timestamp trùng và không được có dòng `time >= 2026-01-01 UTC`.

### Lệnh nạp dữ liệu

```bash
python -c "from pathlib import Path; from qlab.data import ingest; r = ingest(Path('data/xauusd_m1_raw.csv'), 'UTC', Path('.')); print(r)"
```

*(Thay `'UTC'` bằng múi giờ nguồn thực tế nếu khác.)*

Sau khi chạy thành công, `ingest()` ghi `data/m1.parquet` và trả về
`QualityReport(rows, first, last, duplicates, gaps, daily_break_hour_utc)` để
cập nhật bảng độ phủ từng năm và danh sách khoảng trống vào báo cáo này.

## Độ phủ từng năm

| Năm | Số dòng | Từ (UTC) | Đến (UTC) | Số gap > 5 phút | Ghi chú |
|---|---|---|---|---|---|
| 2017 (warmup) | — | — | — | — | Chờ dữ liệu |
| 2018–2022 (Discovery) | — | — | — | — | Chờ dữ liệu |
| 2023–2025 (Validation) | — | — | — | — | Chờ dữ liệu |
| 2026 (Holdout) | BỊ KHÓA | — | — | — | Cấm nạp |
