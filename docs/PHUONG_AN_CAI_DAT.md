# 20 phương án cài đặt và khắc phục — Dây phao QGIS 1.0.4

Bộ cài chọn phương án an toàn đầu tiên phù hợp và ghi kết quả vào
`%LOCALAPPDATA%\Programs\DayPhaoQGIS\installer\logs\preflight.log`. Không có
phương án nào bỏ qua kiểm tra `qgis.core`, `numpy` và `cv2`.

1. QGIS đã đủ thư viện: xác nhận và cài thuật toán ngay.
2. Thiếu `cv2`: cài gói nhị phân từ PyPI nếu không có wheelhouse cục bộ.
3. Pip QGIS cũ không nhận `--find-links`: thử cài trực tiếp từ PyPI.
4. Pip QGIS bị thiếu: chạy `ensurepip --upgrade` rồi kiểm tra lại.
5. Có wheelhouse được cung cấp riêng: ưu tiên dùng wheel tương thích từ wheelhouse.
6. Chạy lại script đã cài: dùng thư mục `installer\wheelhouse` cạnh script nếu tồn tại.
7. Chạy script bảo trì thủ công: dùng wheel cạnh `preflight.ps1` nếu được cung cấp.
8. QGIS 3 LTR trong `C:\Program Files`: tự dò launcher `python-qgis-ltr.bat`.
9. QGIS 3 thường trong `C:\Program Files`: tự dò launcher `python-qgis.bat`.
10. QGIS 4 trong `C:\Program Files`: tự dò launcher tương ứng.
11. QGIS cài ở `Program Files (x86)`: tự dò launcher tương ứng.
12. OSGeo4W 32-bit: tự dò trong `C:\OSGeo4W`.
13. OSGeo4W 64-bit: tự dò trong `C:\OSGeo4W64`.
14. QGIS cài theo người dùng: tự dò trong `%LOCALAPPDATA%\Programs`.
15. QGIS thiếu NumPy nhưng có Internet: cài wheel nhị phân từ PyPI.
16. Pip cache hỏng: cài lại từ PyPI với `--no-cache-dir`.
17. Nhiều QGIS cùng máy: kiểm tra và hoàn thiện từng Python QGIS được tìm thấy.
18. QGIS đang mở: dừng cài đặt, yêu cầu đóng QGIS rồi chạy lại để tránh mất cấu hình.
19. Profile QGIS chưa có: mở QGIS một lần, đóng lại, rồi chạy lại EXE để tạo profile.
20. QGIS hỏng `qgis.core` hoặc launcher: dừng an toàn, ghi log rõ ràng; sửa/cài lại QGIS
    rồi chạy lại EXE. Không tự ghi đè thành phần lõi QGIS.

## Cách chạy khuyến nghị

Đóng toàn bộ QGIS, nhấp phải `DayPhao_QGIS_Setup_v1.0.4.exe`, chọn **Run as
administrator**. Nếu máy dùng QGIS profile ở vị trí khác, dùng tham số
`/QGISROOT="<thu_muc_QGIS_profile>"`. Không dùng `/NOPREFLIGHT` trừ khi đội kỹ
thuật đã xác minh đầy đủ môi trường QGIS.
