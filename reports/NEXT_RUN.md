# BuoyLine — Handoff

Đọc file này trước mỗi lượt, xác minh Git/runtime thực tế.

- Phase 2, nhánh bắt buộc work/buoyline-phase2, upstream origin/work/buoyline-phase2. Không push/merge main.
- HEAD đầu lượt 9343142, clean. HEAD mới cần xác minh qua git log; không suy diễn commit/push từ báo cáo.
- Báo cáo mới nhất: reports/2026-12-02-1240.md; báo cáo trước: reports/2026-12-02-1043.md.
- PASS: Source/include tồn tại với payload thực; toàn bộ file payload khớp SHA-256 manifest sau ánh xạ staging/installed path. Hai test mới trong installer/tests/test_installer.py. Full suite 29 passed, 2 skipped, compileall và diff check exit 0.
- Hash nội dung payload ổn định ở lượt trước; manifest provenance có timestamp/host nên không byte-identical.
- BLOCKED: ISCC và QGIS CLI không tìm thấy trên PATH, QGIS Python runtime skip. SPOT6 repo riêng skip.

## Việc tiếp theo
1. Xác minh commit/push và trạng thái checkout; nếu có thay đổi dở, bảo toàn và tiếp tục đúng phạm vi.
2. P1: audit output/version contract make_setup.ps1 và upgrade/rollback trong install_profiles.ps1, uninstall_profiles.ps1, DayPhaoQGIS.iss. Chọn một nhóm độc lập, ưu tiên fixture lỗi giữa cài đặt; thêm test hồi quy. Test hiện có đã kiểm tra cài lại cùng phiên bản, conflict và giữ file sửa khi gỡ.
3. Khi ISCC khả dụng, build EXE và ghi SHA-256. Khi QGIS 3/4 runtime khả dụng, kiểm tra provider, raster/CRS, output/topology, install/upgrade/uninstall thật. Không tự cài toolchain hoặc đụng profile thật.
4. Đánh giá precision/recall/F1 chỉ khi có nhãn độc lập; nếu thiếu ghi NOT TESTED.
5. Chạy focused + full pytest, compileall, diff check, ghi báo cáo và cập nhật handoff. Commit từng nhóm đã test; chỉ push nhánh làm việc khi được phép, dừng tại approval gate.
