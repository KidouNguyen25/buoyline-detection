# -*- coding: utf-8 -*-
"""Render a full-resolution raster crop with point and line detections."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
from osgeo import gdal, ogr


def _to_uint8(array):
    source = np.asarray(array)
    if source.dtype == np.uint8:
        return source
    finite = source[np.isfinite(source)]
    if finite.size == 0:
        return np.zeros(source.shape, dtype=np.uint8)
    low, high = np.percentile(finite, [1.0, 99.0])
    high = max(float(high), float(low) + 1.0)
    return np.clip(
        (source.astype(np.float32) - float(low)) * 255.0 / (high - low),
        0.0,
        255.0,
    ).astype(np.uint8)


def _map_to_pixel(gt, x, y):
    det = gt[1] * gt[5] - gt[2] * gt[4]
    dx = float(x) - gt[0]
    dy = float(y) - gt[3]
    px_center = (gt[5] * dx - gt[2] * dy) / det
    py_center = (-gt[4] * dx + gt[1] * dy) / det
    return px_center - 0.5, py_center - 0.5


def main(args):
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raster = gdal.Open(str(Path(args.raster).resolve()), gdal.GA_ReadOnly)
    x0, y0, x1, y1 = (int(value) for value in args.crop.split(","))
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(int(raster.RasterXSize), x1)
    y1 = min(int(raster.RasterYSize), y1)
    bands = [
        _to_uint8(
            raster.GetRasterBand(index).ReadAsArray(
                x0, y0, x1 - x0, y1 - y0
            )
        )
        for index in range(1, min(int(raster.RasterCount), 3) + 1)
    ]
    while len(bands) < 3:
        bands.append(bands[-1])
    image = cv2.cvtColor(np.dstack(bands[:3]), cv2.COLOR_RGB2BGR)
    geotransform = raster.GetGeoTransform()

    line_source = ogr.Open(str(Path(args.lines).resolve()), 0)
    line_layer = line_source.GetLayer(0)
    line_count = 0
    for feature in line_layer:
        geometry = feature.GetGeometryRef()
        if geometry is None or geometry.GetPointCount() < 2:
            continue
        first = _map_to_pixel(geotransform, *geometry.GetPoint(0)[:2])
        last = _map_to_pixel(
            geotransform,
            *geometry.GetPoint(geometry.GetPointCount() - 1)[:2],
        )
        if not (
            max(first[0], last[0]) >= x0
            and min(first[0], last[0]) < x1
            and max(first[1], last[1]) >= y0
            and min(first[1], last[1]) < y1
        ):
            continue
        p0 = (int(round(first[0] - x0)), int(round(first[1] - y0)))
        p1 = (int(round(last[0] - x0)), int(round(last[1] - y0)))
        cv2.line(image, p0, p1, (0, 225, 255), 1, cv2.LINE_AA)
        line_count += 1

    point_source = ogr.Open(str(Path(args.points).resolve()), 0)
    point_layer = point_source.GetLayer(0)
    point_count = 0
    for feature in point_layer:
        field_x = feature.GetFieldIndex("raw_x_px")
        field_y = feature.GetFieldIndex("raw_y_px")
        if field_x >= 0 and field_y >= 0:
            px = float(feature.GetField(field_x))
            py = float(feature.GetField(field_y))
        else:
            geometry = feature.GetGeometryRef()
            px, py = _map_to_pixel(geotransform, *geometry.GetPoint(0)[:2])
        if not (x0 <= px < x1 and y0 <= py < y1):
            continue
        center = (int(round(px - x0)), int(round(py - y0)))
        cv2.circle(image, center, 2, (30, 255, 30), -1, cv2.LINE_AA)
        point_count += 1

    header = (
        f"green=bright-centre points n={point_count} | "
        f"yellow=straight lines n={line_count} | crop={x0},{y0},{x1},{y1}"
    )
    cv2.rectangle(image, (0, 0), (min(image.shape[1], 1100), 32), (0, 0, 0), -1)
    cv2.putText(
        image,
        header,
        (10, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    if not cv2.imwrite(str(output_path), image):
        raise RuntimeError(f"Cannot write {output_path}")
    print(str(output_path))


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raster", required=True)
    parser.add_argument("--points", required=True)
    parser.add_argument("--lines", required=True)
    parser.add_argument("--crop", required=True)
    parser.add_argument("--output", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    gdal.UseExceptions()
    ogr.UseExceptions()
    main(parse_args())
