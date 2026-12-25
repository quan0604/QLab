# STATUS — QLab

| Task | Trạng thái | Agent | Commit | Bằng chứng | Đang chờ |
|---|---|---|---|---|---|
| Task 0: Tạo folder dự án và kế thừa | Xong | Muse Ember (OpenCode) | `73d9ec420bad` | `git status` sạch file cấm; `tools/` byte-identical với `ac86e68` (SHA-256 khớp); review Tech Lead đạt (đã sửa wording `commission_per_oz` trong `DECISIONS.md`); nhánh `dev` | — |
| Task 1: Khung dự án và khóa dữ liệu | Xong | Gemini Helium (Antigravity) | `1d35ef4` | `python -m pytest tests/test_data.py -v`: 8 passed; review Tech Lead đạt; nhánh `dev` | — |
| Task 2: Nhập và kiểm dữ liệu M1 | Chờ PO | Gemini Helium (Antigravity) | `48f8ff6` | `ingest()`/`QualityReport` + `tests/test_ingest.py` PASS (review đạt); template `docs/reports/data_quality.md` sẵn | PO cung cấp/xác minh nguồn M1 2017–2025 để nạp thật |
| Task 3: Chỉ báo và phiên | Xong | Gemini Helium (Antigravity) | `6cbfae7` | `python -m pytest -v` PASS (không lookahead ở `donchian`, DST đúng); review Tech Lead đạt | — |
| Task 4: Chi phí và bảng kết cục | Xong | Gemini Helium (Antigravity) | `808e052` | `python -m pytest -v`: 35 passed (đã vá biên `entry_idx >= cand_cutoff` trong `engine.py`); `costs.yaml` đang là placeholder | PO xác nhận commission Raw Spread & tick 2026 trước chạy thật |
| Task 5: Tín hiệu và bộ lọc | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -q`: 145 passed (gồm 100/100 `test_no_lookahead` 50 cuts × M15/H1 × 8 triggers + filters); nhánh `dev` | Tech Lead review Task 5 |
| Task 6: Không gian quét, chỉ số, khóa luật | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -q`: 155 passed; đã tạo `configs/space.yaml`, `qlab/space.py`, `qlab/metrics.py`, `tests/test_space.py`, `tests/test_metrics.py`; chưa tag `rules-frozen` | Tech Lead review đối chiếu rồi gắn tag `rules-frozen` |
| Task 7: V0 — EA mẫu và đối chiếu | Chưa làm | — | — | — | Task 6 + tag `rules-frozen`; PO chạy Strategy Tester |
| Task 8: Thước đo may rủi | Chưa làm | — | — | — | Task 7 (V0 qua) |
| Task 9: Chạy V1 | Chưa làm | — | — | — | Task 8 |
| Task 10: V2 và V3 | Chưa làm | — | — | — | Task 9; PO duyệt unlock Validation |
