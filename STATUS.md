# STATUS — QLab

| Task | Trạng thái | Agent | Commit | Bằng chứng | Đang chờ |
|---|---|---|---|---|---|
| Task 0: Tạo folder dự án và kế thừa | Xong | Muse Ember (OpenCode) | `73d9ec420bad` | `git status` sạch file cấm; `tools/` byte-identical với `ac86e68` (SHA-256 khớp); review Tech Lead đạt (đã sửa wording `commission_per_oz` trong `DECISIONS.md`); nhánh `dev` | — |
| Task 1: Khung dự án và khóa dữ liệu | Xong | Gemini Helium (Antigravity) | `1d35ef4` | `python -m pytest tests/test_data.py -v`: 8 passed; review Tech Lead đạt; nhánh `dev` | — |
| Task 2: Nhập và kiểm dữ liệu M1 | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -v`: 14 passed; đã bổ sung `QualityReport`/`ingest()` trong `qlab/data.py`, `tests/test_ingest.py`, `docs/reports/data_quality.md`; nhánh `dev` | Tech Lead review Task 2; chờ PO dữ liệu M1 thật cho `data_quality.md` |
| Task 3: Chỉ báo và phiên | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -v`: 25 passed; đã tạo `qlab/indicators.py`, `qlab/sessions.py`, `tests/test_indicators.py`, `tests/test_sessions.py`; nhánh `dev` | Tech Lead review Task 3 |
| Task 4: Chi phí và bảng kết cục | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -v`: 34 passed; đã tạo `qlab/costs.py`, `qlab/engine.py`, `configs/costs.yaml` (placeholder), `tests/test_engine.py`; nhánh `dev` | Tech Lead review Task 4; PO xác nhận commission Raw Spread & tick 2026 |
| Task 5: Tín hiệu và bộ lọc | Chưa làm | — | — | — | Task 4 |
| Task 6: Không gian quét, chỉ số, khóa luật | Chưa làm | — | — | — | Task 5; review đối chiếu rồi tag `rules-frozen` |
| Task 7: V0 — EA mẫu và đối chiếu | Chưa làm | — | — | — | Task 6 + tag `rules-frozen`; PO chạy Strategy Tester |
| Task 8: Thước đo may rủi | Chưa làm | — | — | — | Task 7 (V0 qua) |
| Task 9: Chạy V1 | Chưa làm | — | — | — | Task 8 |
| Task 10: V2 và V3 | Chưa làm | — | — | — | Task 9; PO duyệt unlock Validation |
