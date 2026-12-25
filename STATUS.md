# STATUS — QLab

| Task | Trạng thái | Agent | Commit | Bằng chứng | Đang chờ |
|---|---|---|---|---|---|
| Task 0: Tạo folder dự án và kế thừa | Xong | Muse Ember (OpenCode) | `73d9ec420bad` | `git status` sạch file cấm; `tools/` byte-identical với `ac86e68` (SHA-256 khớp); review Tech Lead đạt (đã sửa wording `commission_per_oz` trong `DECISIONS.md`); nhánh `dev` | — |
| Task 1: Khung dự án và khóa dữ liệu | Xong | Gemini Helium (Antigravity) | `1d35ef4` | `python -m pytest tests/test_data.py -v`: 8 passed; review Tech Lead đạt; nhánh `dev` | — |
| Task 2: Nhập và kiểm dữ liệu M1 | Chờ PO | Gemini Helium (Antigravity) | `48f8ff6` | `ingest()`/`QualityReport` + `tests/test_ingest.py` PASS (review đạt); template `docs/reports/data_quality.md` sẵn | PO cung cấp/xác minh nguồn M1 2017–2025 để nạp thật |
| Task 3: Chỉ báo và phiên | Xong | Gemini Helium (Antigravity) | `6cbfae7` | `python -m pytest -v` PASS (không lookahead ở `donchian`, DST đúng); review Tech Lead đạt | — |
| Task 4: Chi phí và bảng kết cục | Xong | Gemini Helium (Antigravity) | `808e052` | `python -m pytest -v`: 35 passed (đã vá biên `entry_idx >= cand_cutoff` trong `engine.py`); `costs.yaml` đang là placeholder | PO xác nhận commission Raw Spread & tick 2026 trước chạy thật |
| Task 5: Tín hiệu và bộ lọc | Xong | Gemini Helium (Antigravity) | `fe09fe5` | `python -m pytest -v`: 155 passed (100/100 `test_no_lookahead` PASS); review Tech Lead đạt | — |
| Task 6: Không gian quét, chỉ số, khóa luật | Xong | Gemini Helium (Antigravity) | `686840c` | `python -m pytest -v`: 155 passed; đối chiếu `rules.md`/`gates.yaml`/`space.yaml` đạt; gắn tag `rules-frozen` trên `dev` | — |
| Task 7: V0 — EA mẫu và đối chiếu | Chờ PO | Gemini Helium (Antigravity) | `80f7968` | `compare()`, `random_entry_check()`, `QLab_RefEA.mq5` (Tester-only), `test_parity.py` PASS (review đạt); template `V0.md` sẵn | PO chạy Strategy Tester 2022 Q4 + xuất M1/CSV |
| Task 8: Thước đo may rủi | Xong | Gemini Helium (Antigravity) | `fdbdfa9` | `python -m pytest -q`: 164 passed; không lệch luật sau `rules-frozen`; review Tech Lead đạt | — |
| Task 9: Chạy V1 | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -q`: 168 passed; đã tạo `qlab/gates.py`, `tests/test_gates.py`, `docs/reports/V1.md`, thêm `run_v1` & CLI `python -m qlab.run v1`; nhánh `dev` | Tech Lead review Task 9; chờ dữ liệu M1 thật, `costs.yaml` thật & qua V0 |
| Task 10: V2 và V3 | Chờ review | Gemini Helium (Antigravity) | — | `python -m pytest -q`: 172 passed; đã bổ sung `neighbors`/`daily_r_series`/`dedup_by_correlation`/`gate_v2`, siết `commit` trong `_validate_unlock`, CLI `v2`/`v3`, template `V2.md`/`V3.md`; nhánh `dev` | Tech Lead review Task 10; chờ dữ liệu thật, V0/V1 & PO duyệt unlock Validation |
