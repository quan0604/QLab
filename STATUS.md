# STATUS — QLab

| Task | Trạng thái | Agent | Commit | Bằng chứng | Đang chờ |
|---|---|---|---|---|---|
| Task 0: Tạo folder dự án và kế thừa | Xong | Muse Ember (OpenCode) | `73d9ec420bad` | `git status` sạch file cấm; `tools/` byte-identical với `ac86e68` (SHA-256 khớp); review Tech Lead đạt (đã sửa wording `commission_per_oz` trong `DECISIONS.md`); nhánh `dev` | — |
| Task 1: Khung dự án và khóa dữ liệu | Xong | Gemini Helium (Antigravity) | `1d35ef4` | `python -m pytest tests/test_data.py -v`: 8 passed; review Tech Lead đạt; nhánh `dev` | — |
| Task 2: Nhập và kiểm dữ liệu M1 | Xong | Tech Lead + PO | `48f8ff6` | Đã nạp **1.588.433** nến M1 thật Exness (`2021-07-02..2025-12-31`, 0 duplicate, break=21 UTC, vá `+30m`); `docs/reports/data_quality.md` đủ số liệu | — |
| Task 3: Chỉ báo và phiên | Xong | Gemini Helium (Antigravity) | `6cbfae7` | `python -m pytest -v` PASS (không lookahead ở `donchian`, DST đúng); review Tech Lead đạt | — |
| Task 4: Chi phí và bảng kết cục | Xong | Gemini Helium (Antigravity) | `808e052` | `python -m pytest -v`: 35 passed (đã vá biên `entry_idx >= cand_cutoff` trong `engine.py`); `costs.yaml` đang là placeholder | PO xác nhận commission Raw Spread & tick 2026 trước chạy thật |
| Task 5: Tín hiệu và bộ lọc | Xong | Gemini Helium (Antigravity) | `fe09fe5` | `python -m pytest -v`: 155 passed (100/100 `test_no_lookahead` PASS); review Tech Lead đạt | — |
| Task 6: Không gian quét, chỉ số, khóa luật | Xong | Gemini Helium (Antigravity) | `686840c` | `python -m pytest -v`: 155 passed; đối chiếu `rules.md`/`gates.yaml`/`space.yaml` đạt; gắn tag `rules-frozen` trên `dev` | — |
| Task 7: V0 — EA mẫu và đối chiếu | Xong | Tech Lead + PO | `80f7968` | **V0 PASS** trên `XAUUSD_V0` (`2022-10-01..2022-12-31`, `spread_q4_2022=0.062`): `match_rate=0.9746` (`115/118`), `max_price_diff=0.00050` (`entry=0.00000`), `random_entry_check PASS`; xem `docs/reports/V0.md` | — |
| Task 8: Thước đo may rủi | Xong | Gemini Helium (Antigravity) | `fdbdfa9` | `python -m pytest -q`: 164 passed; không lệch luật sau `rules-frozen`; review Tech Lead đạt | — |
| Task 9: Chạy V1 | Đang làm | Tech Lead | `fb121e1` | Đang chạy `python -m qlab.run v1 --root . --n-perm 100 --seed 0` trên Discovery `2021-07-02..2023-12-31` | Hoàn tất V1 và ghi `docs/reports/V1.md` |
| Task 10: V2 và V3 | Chờ PO | Gemini Helium (Antigravity) | `2e6ca6c` | `neighbors`/`dedup_by_correlation`/`gate_v2`, siết `commit` unlock, CLI `v2`/`v3`, template `V2.md`/`V3.md` PASS (`172 passed`, review đạt) | Dữ liệu thật, V0/V1 & PO duyệt unlock Validation để chạy thật V2/V3 |
