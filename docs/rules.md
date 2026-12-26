## Global Constraints

- Chỉ XAUUSD, trong ngày. Thời gian lưu và tính bằng UTC.
- Discovery 2021-01-01..2023-12-31; Validation 2024-01-01..2025-12-31; Holdout 2026 **khóa hoàn toàn** trong plan này. Được nạp nến trước kỳ (warmup từ 2020-10-01), không được giao dịch trên đó.
- Luật, cổng và không gian quét được commit và gắn tag `rules-frozen` **trước** lần chạy đầu tiên trên dữ liệu thị trường. Sau tag này chỉ sửa lỗi code lệch với luật; ghi vào `docs/DECISIONS.md` rồi chạy lại toàn bộ.
- Mọi chỉ số tính sau chi phí, đơn vị R. Winrate không phải tiêu chí.
- Mỗi lần một vị thế, tối đa 2 lệnh mỗi ngày UTC, đóng hết lúc 20:00 UTC (03:00 VN). Không chốt từng phần, không dời BE, không trailing.
- Rủi ro 0.25% mỗi lệnh khi tính drawdown.
- Dữ liệu thật, thông tin tài khoản và token không commit. Không tiền thật, không chi phí phát sinh, merge `main` cần PO duyệt.

## Luật tín hiệu (mô tả Long; Short đối xứng)

Tín hiệu xét trên nến đã đóng của khung (M15 hoặc H1); vào ở giá mở nến kế tiếp. ATR, RSI dùng cách làm mượt Wilder, chu kỳ 14. EMA khởi tạo bằng SMA.

| Mã | Điều kiện Long |
|---|---|
| `asia` | Biên Á = High/Low M1 từ 00:00 UTC đến 08:00 Europe/London. Close > đỉnh biên và close nến trước ≤ đỉnh biên. Mỗi hướng 1 lần mỗi ngày |
| `nyorb` | Biên = M1 09:30–10:00 America/New_York. Sau 10:00, close đầu tiên vượt đỉnh biên. Mỗi hướng 1 lần mỗi ngày |
| `sweep` | Đáy hôm trước (ngày cắt 17:00 New York): low < đáy − 0.1×ATR và close > đáy |
| `donchian` | Close > High cao nhất của 20 nến trước |
| `squeeze` | Bề rộng Bollinger(20, 2) nến trước ≤ phân vị 20 của 100 bề rộng gần nhất, và close > dải trên |
| `rsi` | RSI nến trước < 30 và RSI nến này ≥ 30 |
| `vwap` | VWAP từ 00:00 UTC (typical price × tick volume). Close < VWAP − 2×ATR, nến trước chưa thỏa |
| `pullback` | Close > EMA200, EMA50 > EMA200, low ≤ EMA50 và close > EMA50 |

| Khối | Giá trị |
|---|---|
| Lọc xu hướng | `none`; `ema_h1` (close nến H1 đã đóng gần nhất > EMA50 H1); `vwap` (close > VWAP ngày) |
| Lọc biến động | `none`; `atr` (ATR14 H1 đã đóng > trung vị ATR14 H1 của 20 ngày giao dịch trước) |
| Phiên (theo giờ vào) | `london` = [08:00 London, 09:30 New York); `newyork` = [09:30, 13:00) New York; `both` = hợp hai phiên |
| Khung / SL / TP | M15, H1 / 1.5 hoặc 2.5 ×ATR / 1.5 hoặc 2.5 ×khoảng SL |

Bỏ: `nyorb` với phiên `london` và `both` (`both` trùng hệt `newyork`); `vwap` trigger với lọc `vwap` (luôn rỗng). Còn **1.008** tổ hợp. Mã tổ hợp: `trigger|trend|vol|session|tf|sl|tp`.

## Chi phí và khớp lệnh

- Dữ liệu M1 là giá Bid. Spread theo giờ UTC = trung vị spread tick thật 2026 từng giờ × 1.25 (chỉ dùng spread, không đọc tín hiệu 2026).
- Long vào ở Bid + spread, SL/TP xét theo Bid. Short vào ở Bid, SL/TP xét theo Bid + spread.
- Slippage trừ 0.02R cho mỗi lần khớp market hoặc stop; TP là lệnh limit, không trừ. Commission lấy theo tài khoản PO.
- SL và TP cùng một nến M1: tính SL. Nến mở đã vượt SL: khớp ở giá mở.
- Ngày đóng cửa sớm: thoát ở nến M1 cuối của ngày.
