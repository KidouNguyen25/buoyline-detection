# Dây phao QGIS v1.0.4 — hướng dẫn cài đặt và sử dụng

Bộ cài thêm một thuật toán nhận diện điểm phao và dây phao vào **Processing Toolbox**
của QGIS. Toàn bộ xử lý chạy bằng CPU, không dùng mô hình AI và không cần kết nối mạng.

## 1. Yêu cầu

- Windows 10 hoặc 11, 64 bit.
- Đã cài QGIS (bản 3.x hoặc 4.x). Bộ cài **không** tự cài QGIS.
- Python đi kèm QGIS phải có thành phần gốc của QGIS: `qgis.core`, GDAL/osgeo và
  `numpy`. Nếu thiếu, hãy sửa hoặc cài lại QGIS.
- OpenCV (`cv2`) được đóng gói sẵn trong bộ cài và được cài vào Python của từng
  QGIS khi còn thiếu; không cần Internet cho trường hợp thông thường. Nếu QGIS
  còn thiếu cả `numpy`, bộ cài mới dùng PyPI làm phương án dự phòng. Vì QGIS
  thường nằm trong `C:\Program Files\QGIS ...`, bộ cài sẽ yêu cầu quyền quản trị.
- Ảnh đầu vào là GeoTIFF. Nếu tệp không có hệ quy chiếu, hãy khai báo CRS trong
  hộp thoại thuật toán.

## 2. Cài đặt

1. **Đóng QGIS.** Bộ cài sẽ dừng nếu QGIS còn mở, vì QGIS ghi lại cấu hình khi đóng.
2. Chạy `DayPhao_QGIS_Setup_v1.0.4.exe` bằng tài khoản có quyền quản trị. Thuật
   toán vẫn được chép vào profile QGIS của người dùng, còn OpenCV được cài vào Python
   của QGIS để mọi profile dùng được.
3. Windows SmartScreen có thể cảnh báo *"Windows đã bảo vệ PC của bạn"* vì tệp EXE
   **chưa được ký số**. Bấm **More info → Run anyway** để tiếp tục. Hãy đối chiếu
   SHA-256 trong tệp `DayPhao_QGIS_Setup_v1.0.4.exe.sha256` trước khi chạy.
4. Bộ cài thêm thuật toán vào **mọi profile QGIS** đang có (cả QGIS3 lẫn QGIS4).
   Nếu máy chưa từng mở QGIS lần nào thì chưa có profile: hãy mở QGIS một lần,
   đóng lại, rồi chạy lại bộ cài.
5. Mở QGIS sau khi cài xong.

## 3. Sử dụng

1. Mở **Processing ▸ Toolbox** (hoặc bấm `Ctrl+Alt+T`).
2. Trong nhóm **Scripts**, mở thuật toán
   **`buoy_line_detector_v11` — "Nhận diện điểm và dây phao - tâm sáng, hàng kết dính (v11)"**.
3. Chọn ảnh GeoTIFF ở ô đầu vào, giữ nguyên các ngưỡng mặc định cho lần chạy đầu.
4. Chỉ định hai đầu ra:
   - `OUTPUT_POINTS` → lưu thành `<tên_ảnh>_points.shp`
   - `OUTPUT_LINES` → lưu thành `<tên_ảnh>_lines.shp`
   Trong hộp thoại lưu, chọn kiểu tệp **ESRI Shapefile (\*.shp)**.
5. Bấm **Run**. Kết quả được nạp thẳng thành lớp bản đồ.

Mỗi Shapefile gồm bốn tệp `.shp`, `.shx`, `.dbf`, `.prj` — khi sao chép phải chép đủ
cả bốn. Lớp điểm có kiểu `Point`, lớp dây có kiểu `LineString`, cùng hệ quy chiếu với
ảnh đầu vào.

## 4. Ý nghĩa kết quả

Trường `confidence` là chỉ số xếp hạng nội bộ, **không phải độ chính xác đã kiểm định**.
Trạng thái đánh giá của thuật toán là `UNVERIFIED_WITHOUT_REFERENCE_LABELS`: kết quả cần
người giải đoán rà soát trước khi dùng làm dữ liệu quản lý.

## 5. Gỡ cài đặt

Đóng QGIS, rồi vào **Settings ▸ Apps ▸ Installed apps**, tìm **Dây phao QGIS 1.0.4**
và bấm Uninstall. Bộ gỡ chỉ xóa những tệp còn đúng checksum của bộ cài; tệp bạn đã
tự sửa được giữ nguyên và báo lại trong nhật ký.

## 6. Khắc phục sự cố

Thông báo lỗi và nội dung log của bộ cài được ghi bằng tiếng Anh để tránh lỗi mã hóa.

| Hiện tượng | Cách xử lý |
|---|---|
| Bộ cài báo "Hãy đóng QGIS" | Đóng hết cửa sổ QGIS rồi chạy lại. |
| Bộ cài báo thiếu `numpy` hoặc `qgis.core` | Đây là thành phần của QGIS, không phải của Dây phao. Sửa hoặc cài lại QGIS rồi chạy lại EXE. |
| Bộ cài không cài được thư viện | `cv2` phải được cài từ wheel đóng gói mà không cần Internet. Nếu QGIS còn thiếu `numpy`, kiểm tra Internet, proxy/firewall và chạy EXE bằng quyền quản trị. |
| Bộ cài báo không tìm thấy profile QGIS | Mở QGIS một lần, đóng lại, chạy lại bộ cài. |
| Không thấy thuật toán trong Toolbox | Khởi động lại QGIS. Kiểm tra `Processing ▸ Toolbox ▸ Scripts`. |
| Bộ cài bỏ qua một profile | Profile đó có tệp trùng tên nhưng khác nội dung; bộ cài không ghi đè. Xóa hoặc đổi tên tệp đó rồi chạy lại. |

Khi bộ cài dừng vì lỗi, hộp thoại sẽ nêu loại lỗi và đường dẫn log. Log preflight nằm ở
`%LOCALAPPDATA%\Programs\DayPhaoQGIS\installer\logs\preflight.log`; log cài profile có
`install_profiles.log` trong cùng thư mục.

Thư mục cài đặt: `%LOCALAPPDATA%\Programs\DayPhaoQGIS`
(gồm `payload\` chứa mã nguồn thuật toán và `installer\` chứa script cài/gỡ).
