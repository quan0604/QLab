# STATUS — QLab

| Task | Trạng thái | Agent | Commit | Bằng chứng | Đang chờ |
|---|---|---|---|---|---|
| Task 0: Tạo folder dự án và kế thừa | Xong | Muse Ember (OpenCode) | `73d9ec420bad` | `git status` sạch file cấm; `tools/` byte-identical với `ac86e68` (SHA-256 khớp); review Tech Lead đạt (đã sửa wording `commission_per_oz` trong `DECISIONS.md`); nhánh `dev` | — |
| Task 1: Khung dự án và khóa dữ liệu | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest tests/test_data.py -v`: 8 passed; đã tạo `qlab/data.py`, `tests/test_data.py`, `docs/rules.md`, `configs/gates.yaml`; nhánh `dev` | Tech Lead review Task 1 |
| Task 2: Nhập và kiểm dữ liệu M1 | Chưa làm | — | — | — | Task 1; PO xác minh nguồn M1 2017–2025 |
| Task 3: Chỉ báo và phiên | Chưa làm | — | — | — | Task 2 |
| Task 4: Chi phí và bảng kết cục | Chưa làm | — | — | — | Task 3; PO xác nhận mức commission XAUUSD (Raw Spread) |
| Task 5: Tín hiệu và bộ lọc | Chưa làm | — | — | — | Task 4 |
| Task 6: Không gian quét, chỉ số, khóa luật | Chưa làm | — | — | — | Task 5; review đối chiếu rồi tag `rules-frozen` |
| Task 7: V0 — EA mẫu và đối chiếu | Chưa làm | — | — | — | Task 6 + tag `rules-frozen`; PO chạy Strategy Tester |
| Task 8: Thước đo may rủi | Chưa làm | — | — | — | Task 7 (V0 qua) |
| Task 9: Chạy V1 | Chưa làm | — | — | — | Task 8 |
| Task 10: V2 và V3 | Chưa làm | — | — | — | Task 9; PO duyệt unlock Validation |
