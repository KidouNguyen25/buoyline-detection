# -*- coding: utf-8 -*-
"""Refine buoy point geometry to the centre of the local bright response.

This is a conservative postprocessor for an existing buoy-point GeoPackage.
It preserves every input attribute, keeps the source file byte-for-byte, and
writes a new GeoPackage plus a JSON QC report.  The input ``raw_x_px`` and
``raw_y_px`` fields are treated as the engine candidate location; the output
geometry is moved by at most ``--max-shift`` pixels.

The QC values are localisation proxies, not reference-label accuracy.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, Iterable, Sequence, Tuple

import cv2
import numpy as np
from osgeo import gdal, ogr, osr


STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"


def _quantile(values: Sequence[float], fraction: float) -> float:
    if not values:
        return 0.0
    return float(np.quantile(np.asarray(values, dtype=np.float64), fraction))


def _summary(values: Sequence[float]) -> Dict[str, float]:
    if not values:
        return {"count": 0}
    array = np.asarray(values, dtype=np.float64)
    return {
        "count": int(array.size),
        "mean": round(float(np.mean(array)), 6),
        "p50": round(_quantile(values, 0.50), 6),
        "p90": round(_quantile(values, 0.90), 6),
        "p95": round(_quantile(values, 0.95), 6),
        "max": round(float(np.max(array)), 6),
    }


def _to_uint8(array: np.ndarray) -> np.ndarray:
    source = np.asarray(array)
    if source.dtype == np.uint8:
        return source
    finite = source[np.isfinite(source)]
    if finite.size == 0:
        return np.zeros(source.shape, dtype=np.uint8)
    low, high = np.percentile(finite, [1.0, 99.0])
    high = max(float(high), float(low) + 1.0)
    return np.clip(
        (source.astype(np.float32) - float(low)) * 255.0 / (high - float(low)),
        0.0,
        255.0,
    ).astype(np.uint8)


def _read_gray_and_response(raster_path: Path) -> Tuple[object, np.ndarray, np.ndarray]:
    dataset = gdal.Open(str(raster_path), gdal.GA_ReadOnly)
    if dataset is None:
        raise RuntimeError(f"Cannot open raster: {raster_path}")
    bands = []
    for index in range(1, min(int(dataset.RasterCount), 3) + 1):
        band = dataset.GetRasterBand(index).ReadAsArray()
        if band is not None:
            bands.append(_to_uint8(band))
    if not bands:
        raise RuntimeError(f"Raster has no readable band: {raster_path}")
    while len(bands) < 3:
        bands.append(bands[-1])
    rgb = np.dstack(bands[:3])
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    local_2 = cv2.subtract(gray, cv2.GaussianBlur(gray, (0, 0), 2.0))
    local_5 = cv2.subtract(gray, cv2.GaussianBlur(gray, (0, 0), 5.0))
    top_hat = cv2.morphologyEx(
        gray,
        cv2.MORPH_TOPHAT,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)),
    )
    response = cv2.max(cv2.max(local_2, local_5), top_hat)
    return dataset, gray, response


def _pixel_to_map(
    geotransform: Sequence[float], x_pixel: float, y_pixel: float
) -> Tuple[float, float]:
    px = float(x_pixel) + 0.5
    py = float(y_pixel) + 0.5
    return (
        float(geotransform[0])
        + px * float(geotransform[1])
        + py * float(geotransform[2]),
        float(geotransform[3])
        + px * float(geotransform[4])
        + py * float(geotransform[5]),
    )


def _local_value(image: np.ndarray, x: float, y: float) -> float:
    xi = int(np.clip(round(float(x)), 0, image.shape[1] - 1))
    yi = int(np.clip(round(float(y)), 0, image.shape[0] - 1))
    return float(image[yi, xi])


def _refine_one(
    gray: np.ndarray,
    response: np.ndarray,
    x: float,
    y: float,
    radius: int,
    max_shift: float,
) -> Dict[str, float]:
    height, width = gray.shape
    xi = int(np.clip(round(float(x)), 0, width - 1))
    yi = int(np.clip(round(float(y)), 0, height - 1))
    x0 = max(0, xi - radius)
    x1 = min(width, xi + radius + 1)
    y0 = max(0, yi - radius)
    y1 = min(height, yi + radius + 1)
    gray_patch = gray[y0:y1, x0:x1].astype(np.float32)
    response_patch = response[y0:y1, x0:x1].astype(np.float32)
    if gray_patch.size == 0:
        return {
            "x": float(x),
            "y": float(y),
            "dx": 0.0,
            "dy": 0.0,
            "shift": 0.0,
            "confidence": 0.0,
            "component_area": 0,
        }

    background_gray = float(np.percentile(gray_patch, 25.0))
    background_response = float(np.percentile(response_patch, 25.0))
    gray_signal = np.maximum(gray_patch - background_gray, 0.0)
    response_signal = np.maximum(response_patch - background_response, 0.0)
    gray_norm = gray_signal / max(float(np.max(gray_signal)), 1.0)
    response_norm = response_signal / max(float(np.max(response_signal)), 1.0)

    yy, xx = np.mgrid[y0:y1, x0:x1]
    distance2 = (xx.astype(np.float32) - float(x)) ** 2 + (
        yy.astype(np.float32) - float(y)
    ) ** 2
    gaussian = np.exp(-distance2 / max(2.0 * (radius * 0.72) ** 2, 1.0))
    combined = (0.68 * response_norm + 0.32 * gray_norm) * gaussian
    peak_local = np.unravel_index(int(np.argmax(combined)), combined.shape)
    peak_value = float(combined[peak_local])
    if peak_value <= 1.0e-6:
        return {
            "x": float(x),
            "y": float(y),
            "dx": 0.0,
            "dy": 0.0,
            "shift": 0.0,
            "confidence": 0.0,
            "component_area": 0,
        }

    component_mask = (
        (combined >= peak_value * 0.38)
        & (gray_signal >= max(2.0, float(np.max(gray_signal)) * 0.16))
    ).astype(np.uint8)
    count, labels = cv2.connectedComponents(component_mask, 8)
    peak_label = int(labels[peak_local])
    if count <= 1 or peak_label <= 0:
        selected = np.zeros(component_mask.shape, dtype=bool)
        selected[peak_local] = True
    else:
        selected = labels == peak_label

    component_area = int(np.count_nonzero(selected))
    if component_area > max(36, (2 * radius + 1) ** 2 // 2):
        selected = combined >= peak_value * 0.62
        component_area = int(np.count_nonzero(selected))

    weights = (
        combined
        * (0.35 + 0.65 * gray_norm)
        * selected.astype(np.float32)
    )
    weight_sum = float(np.sum(weights))
    if weight_sum <= 1.0e-9:
        refined_x = float(xx[peak_local])
        refined_y = float(yy[peak_local])
    else:
        refined_x = float(np.sum(xx * weights) / weight_sum)
        refined_y = float(np.sum(yy * weights) / weight_sum)

    dx = refined_x - float(x)
    dy = refined_y - float(y)
    shift = math.hypot(dx, dy)
    if shift > float(max_shift) and shift > 0.0:
        scale = float(max_shift) / shift
        dx *= scale
        dy *= scale
        refined_x = float(x) + dx
        refined_y = float(y) + dy
        shift = float(max_shift)

    refined_x = float(np.clip(refined_x, 0.0, width - 1.0))
    refined_y = float(np.clip(refined_y, 0.0, height - 1.0))
    contrast = max(
        float(np.max(response_signal)) / 64.0,
        float(np.max(gray_signal)) / 96.0,
    )
    confidence = min(1.0, contrast) * min(1.0, component_area / 3.0)
    return {
        "x": refined_x,
        "y": refined_y,
        "dx": float(refined_x - float(x)),
        "dy": float(refined_y - float(y)),
        "shift": float(math.hypot(refined_x - float(x), refined_y - float(y))),
        "confidence": float(confidence),
        "component_area": int(component_area),
    }


def _copy_fields(source_layer, output_layer) -> Iterable[str]:
    names = []
    source_definition = source_layer.GetLayerDefn()
    for index in range(source_definition.GetFieldCount()):
        field = source_definition.GetFieldDefn(index)
        output_layer.CreateField(field)
        names.append(field.GetName())
    for name, field_type, width, precision in (
        ("engine_x", ogr.OFTReal, 0, 4),
        ("engine_y", ogr.OFTReal, 0, 4),
        ("center_dx", ogr.OFTReal, 0, 4),
        ("center_dy", ogr.OFTReal, 0, 4),
        ("center_shift", ogr.OFTReal, 0, 4),
        ("center_conf", ogr.OFTReal, 0, 4),
        ("center_area", ogr.OFTInteger, 0, 0),
        ("center_method", ogr.OFTString, 24, 0),
    ):
        definition = ogr.FieldDefn(name, field_type)
        if width:
            definition.SetWidth(width)
        if precision:
            definition.SetPrecision(precision)
        output_layer.CreateField(definition)
    return names


def run(args) -> Dict[str, object]:
    raster_path = Path(args.raster).resolve()
    input_path = Path(args.input_points).resolve()
    output_path = Path(args.output_points).resolve()
    qc_path = Path(args.output_qc).resolve()
    for path in (output_path, qc_path):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    qc_path.parent.mkdir(parents=True, exist_ok=True)

    raster, gray, response = _read_gray_and_response(raster_path)
    geotransform = raster.GetGeoTransform()
    source = ogr.Open(str(input_path), 0)
    if source is None:
        raise RuntimeError(f"Cannot open points: {input_path}")
    source_layer = source.GetLayer(0)
    source_definition = source_layer.GetLayerDefn()
    field_names = [
        source_definition.GetFieldDefn(index).GetName()
        for index in range(source_definition.GetFieldCount())
    ]
    if "raw_x_px" not in field_names or "raw_y_px" not in field_names:
        raise RuntimeError("Input must contain raw_x_px and raw_y_px fields")

    driver = ogr.GetDriverByName("GPKG")
    output = driver.CreateDataSource(str(output_path))
    spatial_ref = source_layer.GetSpatialRef()
    layer_name = output_path.stem[:60]
    output_layer = output.CreateLayer(layer_name, spatial_ref, ogr.wkbPoint)
    copied_names = list(_copy_fields(source_layer, output_layer))
    output_definition = output_layer.GetLayerDefn()

    shifts = []
    brightness_before = []
    brightness_after = []
    response_before = []
    response_after = []
    snap_to_refined = []
    brightness_snap = []
    response_snap = []
    has_snap_fields = "snap_x_px" in field_names and "snap_y_px" in field_names
    moved = 0
    output_layer.StartTransaction()
    for source_feature in source_layer:
        x = float(source_feature.GetField("raw_x_px"))
        y = float(source_feature.GetField("raw_y_px"))
        refined = _refine_one(
            gray,
            response,
            x,
            y,
            radius=int(args.radius),
            max_shift=float(args.max_shift),
        )
        feature = ogr.Feature(output_definition)
        for name in copied_names:
            feature.SetField(name, source_feature.GetField(name))
        feature.SetField("engine_x", x)
        feature.SetField("engine_y", y)
        feature.SetField("center_dx", refined["dx"])
        feature.SetField("center_dy", refined["dy"])
        feature.SetField("center_shift", refined["shift"])
        feature.SetField("center_conf", refined["confidence"])
        feature.SetField("center_area", refined["component_area"])
        feature.SetField("center_method", "LOCAL_BRIGHT_CENTROID")
        map_x, map_y = _pixel_to_map(
            geotransform, refined["x"], refined["y"]
        )
        geometry = ogr.Geometry(ogr.wkbPoint)
        geometry.AddPoint_2D(map_x, map_y)
        feature.SetGeometry(geometry)
        if output_layer.CreateFeature(feature) != 0:
            raise RuntimeError("Failed to write a refined point feature")

        shifts.append(float(refined["shift"]))
        if float(refined["shift"]) >= 0.05:
            moved += 1
        brightness_before.append(_local_value(gray, x, y))
        brightness_after.append(
            _local_value(gray, refined["x"], refined["y"])
        )
        response_before.append(_local_value(response, x, y))
        response_after.append(
            _local_value(response, refined["x"], refined["y"])
        )
        if has_snap_fields:
            snap_x = float(source_feature.GetField("snap_x_px"))
            snap_y = float(source_feature.GetField("snap_y_px"))
            snap_to_refined.append(
                math.hypot(
                    float(refined["x"]) - snap_x,
                    float(refined["y"]) - snap_y,
                )
            )
            brightness_snap.append(_local_value(gray, snap_x, snap_y))
            response_snap.append(_local_value(response, snap_x, snap_y))
    output_layer.CommitTransaction()
    feature_count = int(output_layer.GetFeatureCount())

    output = None
    source = None
    raster = None
    qc = {
        "status": STATUS,
        "method": "LOCAL_BRIGHT_CENTROID",
        "input_raster": str(raster_path),
        "input_points": str(input_path),
        "output_points": str(output_path),
        "feature_count": feature_count,
        "parameters": {
            "radius_px": int(args.radius),
            "max_shift_px": float(args.max_shift),
        },
        "center_shift_px": _summary(shifts),
        "moved_ge_0_05_px": int(moved),
        "moved_fraction": round(moved / max(feature_count, 1), 6),
        "brightness_before": _summary(brightness_before),
        "brightness_after": _summary(brightness_after),
        "response_before": _summary(response_before),
        "response_after": _summary(response_after),
        "snap_to_refined_center_px": _summary(snap_to_refined),
        "brightness_at_snapped_geometry": _summary(brightness_snap),
        "response_at_snapped_geometry": _summary(response_snap),
        "mean_brightness_gain": round(
            float(np.mean(brightness_after) - np.mean(brightness_before)), 6
        ),
        "mean_response_gain": round(
            float(np.mean(response_after) - np.mean(response_before)), 6
        ),
        "limitations": [
            "Local brightness/response improvement is a localisation proxy.",
            "No independent point-centre reference labels were supplied.",
            "Point geometry is intentionally not snapped to the fitted line.",
        ],
    }
    qc_path.write_text(
        json.dumps(qc, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return qc


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raster", required=True)
    parser.add_argument("--input-points", required=True)
    parser.add_argument("--output-points", required=True)
    parser.add_argument("--output-qc", required=True)
    parser.add_argument("--radius", type=int, default=4)
    parser.add_argument("--max-shift", type=float, default=3.0)
    return parser.parse_args()


if __name__ == "__main__":
    gdal.UseExceptions()
    result = run(parse_args())
    print(json.dumps(result, indent=2, ensure_ascii=False))
