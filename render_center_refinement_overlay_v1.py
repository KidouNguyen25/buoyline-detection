# -*- coding: utf-8 -*-
"""Render engine and refined buoy centres on a raster crop."""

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


def main(args):
    output_path = Path(args.output).resolve()
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    raster = gdal.Open(str(Path(args.raster).resolve()), gdal.GA_ReadOnly)
    if raster is None:
        raise RuntimeError("Cannot open raster")
    x0, y0, x1, y1 = (int(value) for value in args.crop.split(","))
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(int(raster.RasterXSize), x1)
    y1 = min(int(raster.RasterYSize), y1)
    bands = []
    for index in range(1, min(int(raster.RasterCount), 3) + 1):
        bands.append(
            _to_uint8(
                raster.GetRasterBand(index).ReadAsArray(
                    x0, y0, x1 - x0, y1 - y0
                )
            )
        )
    while len(bands) < 3:
        bands.append(bands[-1])
    image = cv2.cvtColor(np.dstack(bands[:3]), cv2.COLOR_RGB2BGR)

    source = ogr.Open(str(Path(args.points).resolve()), 0)
    if source is None:
        raise RuntimeError("Cannot open refined points")
    layer = source.GetLayer(0)
    shown = 0
    for feature in layer:
        engine_x = float(feature.GetField("engine_x"))
        engine_y = float(feature.GetField("engine_y"))
        refined_x = engine_x + float(feature.GetField("center_dx"))
        refined_y = engine_y + float(feature.GetField("center_dy"))
        if not (x0 <= engine_x < x1 and y0 <= engine_y < y1):
            continue
        before_x = engine_x
        before_y = engine_y
        if args.before == "snap":
            snap_x_index = feature.GetFieldIndex("snap_x_px")
            snap_y_index = feature.GetFieldIndex("snap_y_px")
            if snap_x_index >= 0 and snap_y_index >= 0:
                before_x = float(feature.GetField(snap_x_index))
                before_y = float(feature.GetField(snap_y_index))
        before = (int(round(before_x - x0)), int(round(before_y - y0)))
        after = (int(round(refined_x - x0)), int(round(refined_y - y0)))
        cv2.circle(image, before, 3, (40, 40, 255), 1, cv2.LINE_AA)
        cv2.line(image, before, after, (255, 100, 0), 1, cv2.LINE_AA)
        cv2.drawMarker(
            image,
            after,
            (30, 255, 30),
            markerType=cv2.MARKER_CROSS,
            markerSize=5,
            thickness=1,
            line_type=cv2.LINE_AA,
        )
        shown += 1
    header = (
        f"red circle={args.before} point | green cross=bright centroid | "
        f"n={shown} | crop={x0},{y0},{x1},{y1}"
    )
    cv2.rectangle(image, (0, 0), (min(image.shape[1], 1160), 32), (0, 0, 0), -1)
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
        raise RuntimeError(f"Cannot write: {output_path}")
    print(str(output_path))


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raster", required=True)
    parser.add_argument("--points", required=True)
    parser.add_argument("--crop", required=True, help="xmin,ymin,xmax,ymax pixels")
    parser.add_argument("--output", required=True)
    parser.add_argument("--before", choices=("engine", "snap"), default="engine")
    return parser.parse_args()


if __name__ == "__main__":
    gdal.UseExceptions()
    main(parse_args())
