# BuoyLine — Handoff cho lần chạy kế tiếp

> Bắt buộc đọc file này trước khi làm việc. Sau mỗi lượt, cập nhật file này bằng kết quả đã xác minh và việc tiếp theo. Không coi ghi chú cũ là sự thật nếu Git/runtime hiện tại khác.

## Trạng thái hiện tại

- Giai đoạn: **Phase 2 — Integration & Windows installer validation**.
- Repository: https://github.com/KidouNguyen25/buoyline-detection
- CodeLocal workspace key: `d2b20f98fd855dd7f0c2c2b6173f03bb::DESKTOP-HND1TIN::buoyline-detection-0c20b769df`
- Branch/HEAD đã xác minh ở đầu lượt 2026-12-02 10:43: `main` / `3a24608`.
- Git status đầu lượt: clean, `main...origin/main`.
- Báo cáo gần nhất: `reports/2026-12-02-1043.md`.
- Lịch tự động: task `Tiếp tục BuoyLine`, chạy mỗi giờ; mỗi lượt phải đọc handoff này và cập nhật handoff cho lượt sau.

## Việc đã hoàn thành / đã xác minh

- Refactor cấu trúc repository đã commit/push: `3a24608 refactor(buoyline): organize detector, installer, tests, and docs`.
- Full suite: `python -m pytest -q -rs` → **27 passed, 2 skipped**, exit 0.
- `python -m compileall -q scripts installer tests` → PASS.
- `git diff --check` → PASS.
- Payload build chạy hai lần, đều exit 0 và ba SHA-256 trong báo cáo gần nhất giống nhau.
- Bộ cài EXE chưa build được: `installer/make_setup.ps1` báo không tìm thấy `ISCC.exe`.
- QGIS runtime chưa có: pytest skip geometry vì QGIS Python runtime không cài trong môi trường này; `where.exe qgis.exe` cũng không tìm thấy CLI.
- SPOT6 installer là repository riêng nên integration test liên quan được skip.

## Backlog còn lại (ưu tiên)

### P1 — Làm ngay trong checkout hiện tại
1. Audit static các file `installer/DayPhaoQGIS.iss`, `installer/qgis_guard.issinc`, `installer/make_setup.ps1`, `installer/preflight.ps1`, `installer/install_profiles.ps1`, `installer/uninstall_profiles.ps1`.
2. Bổ sung integration tests xác nhận tất cả `Source:` và `#include` trong Inno Setup trỏ tới file tồn tại sau refactor; kiểm tra output path, version, payload root và file docs.
3. Kiểm tra manifest builder: manifest khớp chính xác file payload, không thiếu helper, không đưa artefact build/log vào Git.
4. Kiểm tra an toàn uninstall/upgrade và file người dùng sửa bằng test fixture; không đụng QGIS profile thật khi không có runtime.

### P1 — Chờ dependency/runtime
5. Build Windows Setup bằng Inno Setup 6.7.3+ khi `ISCC.exe` có sẵn hoặc người dùng cung cấp đường dẫn trong workspace được phép. Không tự download/cài toolchain hoặc xin admin.
6. Test cài/gỡ/upgrade trên QGIS 3 và QGIS 4 khi Python runtime của chúng khả dụng. Không tuyên bố đã kiểm thử QGIS nếu chỉ chạy pytest skip.

### P2
7. Kiểm tra rollback khi preflight/profile install thất bại.
8. Đánh giá precision/recall/F1 chỉ khi có bộ nhãn tham chiếu đủ tin cậy; confidence hiện tại là proxy, không phải accuracy.
9. Đồng bộ docs/release notes sau khi xác minh build thực tế.

## Hướng dẫn cho lượt kế tiếp

1. Đọc file này và `reports/2026-12-02-1043.md`.
2. Xác minh workspace key, branch, HEAD, Git status và recent origin/main; không reset/clean/đổi branch.
3. Kiểm tra lại ISCC/QGIS. Nếu ISCC đã có, build installer trước; nếu chưa, thực hiện P1 static contract tests (mục 1–3) thay vì chờ.
4. Mỗi lượt chỉ xử lý một nhóm thay đổi độc lập, thêm regression tests, chạy focused + full tests, compileall và diff check.
5. Ghi báo cáo mới `reports/YYYY-MM-DD-HHMM.md` và cập nhật file này cho lần sau.
6. Chỉ commit/push thay đổi đã kiểm thử, không stage artefact, logs, dữ liệu GIS, credentials hoặc file máy cá nhân. Không force-push; dừng ở approval gate nếu cần duyệt.

## Điều kiện nghiệm thu Phase 2

- [ ] Installer source/include path contracts pass.
- [ ] Payload/manifest deterministic and complete.
- [ ] Windows Setup.exe built successfully and SHA-256 recorded.
- [ ] Install, upgrade, rollback and uninstall validated.
- [ ] QGIS 3 runtime test pass.
- [ ] QGIS 4 runtime test pass.
- [ ] Provider/algorithm discovery and GIS output validated.
- [ ] Detection quality evaluated on labelled reference data, or explicitly marked NOT TESTED if no dataset exists.
