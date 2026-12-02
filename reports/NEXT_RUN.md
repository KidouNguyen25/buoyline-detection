# BuoyLine — Handoff

- Phase 2; bắt buộc work/buoyline-phase2 tracking origin/work/buoyline-phase2; không push/merge main.
- HEAD đầu lượt 281b41c, ahead 1, clean. Xác minh HEAD/status/push thực tế trước khi sửa.
- Đọc reports/2026-12-02-1440.md và reports/2026-12-02-1240.md.
- PASS: payload/manifest và compiler inputs; fixture mới bảo toàn tệp .dpqtmp có sẵn và rollback tệp ghi trước lỗi. Full suite 30 passed, 2 skipped; compileall và diff check exit 0.
- BLOCKED: ISCC/QGIS không tìm thấy trên PATH; QGIS Python test skip; SPOT6 repo riêng skip.

## Tiếp theo
1. P1: kiểm tra rollback khi checksum sau move thất bại (ghi nhận $written quá muộn), bảo toàn marker cũ và tránh overwrite đích phát sinh sau precheck. Chọn một fixture độc lập, tái hiện trước sửa. Không tuyên bố rollback hoàn chỉnh.
2. P1/P2: audit upgrade ownership/manifest và version/output contract make_setup.ps1. Không ghi đè tệp người dùng.
3. Khi ISCC/QGIS có sẵn, build EXE và kiểm QGIS3/4 thực; không cài toolchain hoặc sửa profile thật. Đánh giá độ chính xác chỉ khi có nhãn độc lập.
4. Chạy focused/full pytest, compileall, diff check; báo cáo, commit từng nhóm. Chỉ push nhánh làm việc khi được phép, dừng tại approval gate.
