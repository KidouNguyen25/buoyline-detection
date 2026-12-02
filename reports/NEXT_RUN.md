# BuoyLine — Handoff

Phase 2; chỉ work/buoyline-phase2 tracking origin/work/buoyline-phase2, không main. HEAD trước commit 41289e2, ahead 2; xác minh trạng thái thực tế trước sửa. Đọc reports/2026-12-03-0142.md và reports/2026-12-02-1440.md.

PASS BL-P1-002 rollback checksum trên profile mới giả lập: focused 1 passed, 19 deselected; full 31 passed, 2 skipped; compileall và diff check exit 0. Hai file installer đã sửa từ lượt trước; kiểm tra commit/push thực tế, hoàn tất đơn vị này trước đầu việc mới nếu chưa commit. Không lặp lại fixture đã đạt trừ khi cần regression.

1. P1 BL-P1-003: kiểm tra Move-Item -Force khi đích phát sinh sau precheck; fixture độc lập tạo tệp ngoại lai, xác nhận không overwrite hoặc rollback xóa nhầm. Sửa tối thiểu, focused/full/compile/diff.
2. P1 BL-P1-004: bảo toàn marker cũ khi thay thế/checksum thất bại, fixture so sánh byte cũ. Không tuyên bố rollback hoàn chỉnh.
3. P2 audit version/output contract và ownership upgrade. ISCC/QGIS không thấy trên PATH (exit 1), QGIS Python skip; cần runtime đã được cấp phép để build/test thực. Accuracy chỉ khi có nhãn độc lập.
4. Báo cáo tiếng Việt, commit riêng, push chỉ nhánh làm việc khi được phép; dừng tại approval gate.
