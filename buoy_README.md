# Buoy Line Detection for QGIS

QGIS Processing Algorithm phát hiện tâm phao từ GeoTIFF và dựng một lớp điểm cùng
một lớp dây phao. Bản v4 khắc phục các lỗi topology của thuật toán legacy: mọi dây
là đoạn thẳng hai đỉnh, các dây trong cùng cụm dùng chung chính xác một hướng,
điểm được snap vuông góc lên dây và mọi giao cắt thực được loại trước khi xuất.

## Chạy trong QGIS

1. Cài script:

   ```powershell
   & "C:\Program Files\QGIS 3.44.11\bin\python-qgis-ltr.bat" `
     "D:\01_Projects\GIS_QGIS\BuoyLineDetection\scripts\install_qgis_algorithm.py"
   ```

2. Refresh Processing Toolbox hoặc mở lại QGIS.
3. Tìm `Nhận diện điểm phao và dây phao thẳng (v4)`.
4. Chọn GeoTIFF. Nếu TIFF không nhúng CRS, chọn đúng `CRS dùng khi GeoTIFF chưa
   nhúng CRS`.
5. Tùy chọn: số hóa/chọn một line dọc cạnh dễ thấy của cụm phao. Khi có guide,
   thuật toán dùng hướng đó và chỉ xử lý cụm gần guide nhất.
6. Chọn hai output: `Điểm phao` và `Dây phao`.

Profile mặc định đã được tối ưu trên ảnh hiện tại bằng tìm hướng robust trong
phạm vi ±8° quanh hướng sơ bộ. `Khoảng nối điểm thành cụm` mặc định là 55 px;
giảm tham số này chỉ khi hai cụm có hướng khác nhau bị dính thành một vùng.

## Đầu vào và đầu ra

- Input chính: raster `.tif/.tiff`, không bị sửa.
- Input tùy chọn: một vector line làm hướng dẫn.
- Points: geometry đã snap; giữ `raw_x_px`, `raw_y_px`, `snap_x_px`, `snap_y_px`,
  `snap_px`, image score và confidence.
- Lines: đoạn thẳng hai đỉnh; giữ cluster, hướng, số phao, chiều dài, sai số fit
  P95, confidence và trạng thái topology.
- CRS output luôn bằng CRS của layer raster hoặc CRS dự phòng người dùng chọn.
- Chuyển pixel–map dùng toàn bộ affine GeoTransform, kể cả rotation/skew.

## Dữ liệu đang áp dụng

- Source: `C:\Users\admin\Documents\GE_tool\QN_202102_2.tif`
- Acquisition context: Google Earth Pro, tháng 02/2021.
- Kích thước raster: 8292 × 5070 px, 4 band.
- Ground resolution từ metadata nguồn: khoảng 0,19 m/px.
- CRS trong project QGIS: EPSG:4326.
- Profile: [config/qn_202102_high_precision.json](config/qn_202102_high_precision.json).
- Kết quả được chọn sau sweep: 15.100 points, 1.033 lines, 21 cluster.
- So với baseline: giữ 99,92% điểm cũ và bổ sung 1.461 điểm có cấu trúc hàng.
- QA hình học: mọi line có đúng hai đỉnh, góc trong cụm đồng nhất và không có
  giao cắt thực.

Kết quả được ghi trong:

- `output/point`
- `output/line`
- Báo cáo máy đọc được:
  `output/2026-07-26_QN_202102_2_QC_v1.json`

## Kiểm thử

Unit test:

```powershell
& "C:\Program Files\QGIS 3.44.11\bin\python-qgis-ltr.bat" `
  -m unittest -v tests\test_geometry.py
```

Kiểm tra GIS/topology:

```powershell
& "C:\Program Files\QGIS 3.44.11\bin\python-qgis-ltr.bat" `
  tests\validate_outputs.py --points <points.gpkg> --lines <lines.gpkg> `
  --expected-crs EPSG:4326
```

## Giới hạn và tuyên bố độ chính xác

Các lớp points/lines cũ trong `Data_LongBe` đều là output của thuật toán, không
phải ground truth do người giải đoán độc lập. Vì vậy kết quả hiện tại bắt buộc
mang trạng thái `UNVERIFIED_WITHOUT_REFERENCE_LABELS`.

`confidence` chỉ dùng xếp hàng kiểm tra; không phải precision, recall hay accuracy.
Muốn xác nhận yêu cầu 95%, cần gán nhãn point và line trên spatial holdout, đóng
băng code/tham số rồi đo riêng Precision và Recall cho cả point lẫn line.

## Phụ thuộc

- QGIS 3.44 LTR Python
- GDAL/osgeo
- OpenCV
- NumPy
- Engine phát hiện điểm v3, tìm theo thứ tự:
  - biến môi trường `BUOY_LINE_V3_ENGINE`;
  - file `buoy_line_detector_algorithm_ver3.py` cạnh script Processing;
  - bản legacy được bảo tồn trong workspace nhập dữ liệu.

Không lưu model weights, môi trường ảo, raster lớn hoặc generated outputs vào Git.

