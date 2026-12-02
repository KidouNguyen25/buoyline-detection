#!/usr/bin/env python3
"""Merge four QC-approved residual rows into the selected image-2 v11 result.

The supplement is rebuilt from primary bright candidates recorded by the
diagnostic JSON.  Candidate centres are refined with the v11 local bright
centroid, and every supplemental line receives one shared cluster direction.
Existing files are never overwritten.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
from scipy.spatial import cKDTree


STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"
OUTPUT_CLUSTER_ID = 110
FIT_RESIDUAL_LIMIT_PX = 6.0
ENGINE = Path(
    r"D:\00_Inbox\2026-07-26_GoogleDrive_WorkData_Import"
    r"\ComputerBackup\MyLaptop_D\GIS\Project\Buoy_Line_Detection"
    r"\qgis\buoy_line_detector_algorithm_ver3.py"
)
V11 = Path(
    r"D:\01_Projects\GIS_QGIS\BuoyLineDetection"
    r"\scripts\processing\buoy_line_detector_v11.py"
)


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _open_layer(path: Path):
    dataset = ogr.Open(str(path), 0)
    if dataset is None:
        raise RuntimeError(f"Cannot open: {path}")
    layer = dataset.GetLayer(0)
    if layer is None:
        raise RuntimeError(f"No layer in: {path}")
    return dataset, layer


def _field_names(layer) -> list[str]:
    definition = layer.GetLayerDefn()
    return [
        definition.GetFieldDefn(index).GetName()
        for index in range(definition.GetFieldCount())
    ]


def _create_output(path: Path, template_layer, geometry_type: int):
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    dataset = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    if dataset is None:
        raise RuntimeError(f"Cannot create: {path}")
    layer = dataset.CreateLayer(
        path.stem,
        template_layer.GetSpatialRef(),
        geometry_type,
    )
    definition = template_layer.GetLayerDefn()
    for index in range(definition.GetFieldCount()):
        if layer.CreateField(definition.GetFieldDefn(index)) != ogr.OGRERR_NONE:
            raise RuntimeError("Cannot copy output schema")
    return dataset, layer


def _write_feature(output_layer, source_feature=None, values=None, geometry=None):
    values = values or {}
    definition = output_layer.GetLayerDefn()
    feature = ogr.Feature(definition)
    source_fields = {}
    if source_feature is not None:
        source_fields = {
            source_feature.GetFieldDefnRef(index).GetName(): index
            for index in range(source_feature.GetFieldCount())
        }
    for index in range(definition.GetFieldCount()):
        name = definition.GetFieldDefn(index).GetName()
        if name in values:
            value = values[name]
        elif (
            source_feature is not None
            and name in source_fields
            and source_feature.IsFieldSetAndNotNull(source_fields[name])
        ):
            value = source_feature.GetField(source_fields[name])
        else:
            continue
        if value is not None:
            feature.SetField(name, value)
    if geometry is None and source_feature is not None:
        source_geometry = source_feature.GetGeometryRef()
        geometry = source_geometry.Clone() if source_geometry is not None else None
    if geometry is not None:
        feature.SetGeometry(geometry)
    if output_layer.CreateFeature(feature) != ogr.OGRERR_NONE:
        raise RuntimeError("Cannot create output feature")


def _copy_layer(source, output) -> int:
    count = 0
    source.ResetReading()
    for feature in source:
        _write_feature(output, source_feature=feature)
        count += 1
    source.ResetReading()
    return count


def _max_integer(layer, field: str) -> int:
    maximum = -1
    layer.ResetReading()
    for feature in layer:
        value = feature.GetField(field)
        if value is not None:
            maximum = max(maximum, int(value))
    layer.ResetReading()
    return maximum


def _pixel_to_map(transform, x: float, y: float) -> tuple[float, float]:
    px = float(x) + 0.5
    py = float(y) + 0.5
    return (
        transform[0] + px * transform[1] + py * transform[2],
        transform[3] + px * transform[4] + py * transform[5],
    )


def _shared_angle(rows: list[np.ndarray]) -> float:
    angles = []
    weights = []
    for xy in rows:
        center = np.mean(xy, axis=0)
        _, _, right = np.linalg.svd(xy - center, full_matrices=False)
        direction = right[0]
        angle = math.atan2(direction[1], direction[0]) % math.pi
        angles.append(angle)
        weights.append(len(xy))
    sine = sum(weight * math.sin(2.0 * angle) for angle, weight in zip(angles, weights))
    cosine = sum(weight * math.cos(2.0 * angle) for angle, weight in zip(angles, weights))
    return math.degrees(0.5 * math.atan2(sine, cosine)) % 180.0


def _fit_fixed_angle(xy: np.ndarray, angle_deg: float) -> dict[str, object]:
    angle = math.radians(float(angle_deg))
    direction = np.asarray([math.cos(angle), math.sin(angle)], dtype=float)
    normal = np.asarray([-direction[1], direction[0]], dtype=float)
    along = xy @ direction
    across = xy @ normal
    intercept = float(np.median(across))
    order = np.argsort(along)
    along = along[order]
    xy = xy[order]
    residual = np.abs(across[order] - intercept)
    gaps = np.diff(along)
    snapped = np.outer(along, direction) + intercept * normal
    return {
        "xy": xy,
        "snapped": snapped,
        "start": direction * float(along[0]) + intercept * normal,
        "end": direction * float(along[-1]) + intercept * normal,
        "length_px": float(along[-1] - along[0]),
        "n_points": int(len(xy)),
        "residuals": residual,
        "residual_p95_px": float(np.quantile(residual, 0.95)),
        "residual_max_px": float(np.max(residual)),
        "avg_gap_px": float(np.mean(gaps)) if len(gaps) else 0.0,
        "gap_p90_px": float(np.quantile(gaps, 0.90)) if len(gaps) else 0.0,
    }


def _line_geometry(transform, start, end) -> ogr.Geometry:
    geometry = ogr.Geometry(ogr.wkbLineString)
    geometry.AddPoint_2D(*_pixel_to_map(transform, start[0], start[1]))
    geometry.AddPoint_2D(*_pixel_to_map(transform, end[0], end[1]))
    return geometry


def _point_geometry(transform, xy) -> ogr.Geometry:
    geometry = ogr.Geometry(ogr.wkbPoint)
    geometry.AddPoint_2D(*_pixel_to_map(transform, xy[0], xy[1]))
    return geometry


def _metric_transform(raster_srs: osr.SpatialReference):
    target = osr.SpatialReference()
    target.ImportFromEPSG(32648)
    target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    source = raster_srs.Clone()
    source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(source, target)


def _length_m(geometry: ogr.Geometry, operation) -> float:
    clone = geometry.Clone()
    if clone.Transform(operation) != ogr.OGRERR_NONE:
        raise RuntimeError("Cannot transform supplemental line to EPSG:32648")
    return float(clone.Length())


def _crosses_existing(new_geometry: ogr.Geometry, base_layer) -> bool:
    base_layer.SetSpatialFilter(new_geometry)
    try:
        for feature in base_layer:
            geometry = feature.GetGeometryRef()
            if geometry is not None and new_geometry.Crosses(geometry):
                return True
    finally:
        base_layer.SetSpatialFilter(None)
        base_layer.ResetReading()
    return False


def main(args) -> int:
    paths = {
        "raster": Path(args.raster).resolve(),
        "diagnostic": Path(args.diagnostic).resolve(),
        "base_points": Path(args.base_points).resolve(),
        "base_lines": Path(args.base_lines).resolve(),
        "output_points": Path(args.output_points).resolve(),
        "output_lines": Path(args.output_lines).resolve(),
        "output_qc": Path(args.output_qc).resolve(),
    }
    for key in ("raster", "diagnostic", "base_points", "base_lines"):
        if not paths[key].is_file():
            raise FileNotFoundError(f"Missing {key}: {paths[key]}")
    for key in ("output_points", "output_lines", "output_qc"):
        if paths[key].exists():
            raise FileExistsError(f"Refusing to overwrite: {paths[key]}")

    diagnostic = json.loads(paths["diagnostic"].read_text(encoding="utf-8"))
    roi = next(
        (item for item in diagnostic["rois"] if item["name"] == args.roi_name),
        None,
    )
    if roi is None:
        raise RuntimeError(f"ROI {args.roi_name!r} not found in diagnostic")
    selected = [
        item
        for item in roi["tracks"]
        if int(item["n_points"]) >= int(args.minimum_points)
        and float(args.angle_min) <= float(item["angle_deg"]) <= float(args.angle_max)
        and float(item["residual_p95_px"]) <= float(args.maximum_residual_p95_px)
    ]
    if len(selected) != int(args.expected_rows):
        raise RuntimeError(
            f"Expected {args.expected_rows} selected rows, found {len(selected)}"
        )

    engine = _load_module("v3_engine_image2_residual_hybrid", ENGINE)
    v11 = _load_module("v11_image2_residual_hybrid", V11)
    cv2, np_engine = engine._can_thu_vien()
    image_data = engine._doc_anh_bgr(str(paths["raster"]), cv2, np_engine)
    gray, _value, response = engine._score_anh(image_data.bgr, cv2, np_engine)

    config = engine.CauHinhNhanDien(
        input_path=str(paths["raster"]),
        top_percentile=98.2,
        tile_percentile=97.8,
        min_value=82.0,
        min_score=6.0,
        cluster_dilate_px=55,
        row_tolerance_px=6.0,
        max_link_gap_px=90.0,
        min_points_per_line=4,
        min_line_length_px=60.0,
        ignore_google_earth_marks=False,
        use_water_background_mask=True,
    )
    candidates, threshold = engine._loc_ung_vien_diem(
        image_data.bgr, config, cv2, np_engine
    )
    candidate_xy = np.asarray([(point.x, point.y) for point in candidates], dtype=float)
    candidate_scores = np.asarray([point.score for point in candidates], dtype=float)
    candidate_tree = cKDTree(candidate_xy)

    refined_rows = []
    center_shifts = []
    for item in selected:
        raw_xy = np.asarray(item["xy"], dtype=float)
        distances, indices = candidate_tree.query(raw_xy, k=1)
        if float(np.max(distances)) > 0.01:
            raise RuntimeError("Diagnostic point no longer matches primary candidates")
        refined = []
        scores = []
        for raw, candidate_index in zip(raw_xy, indices):
            x, y, shift, _confidence = v11._refine_bright_center(
                gray,
                response,
                float(raw[0]),
                float(raw[1]),
                np=np,
                cv2=cv2,
                radius=4,
                max_shift_px=3.0,
            )
            refined.append((x, y))
            scores.append(float(candidate_scores[int(candidate_index)]))
            center_shifts.append(float(shift))
        refined_rows.append(
            {
                "xy": np.asarray(refined, dtype=float),
                "scores": scores,
                "source_angle": float(item["angle_deg"]),
            }
        )

    common_angle = _shared_angle([row["xy"] for row in refined_rows])
    fitted_rows = []
    for row in refined_rows:
        fitted = _fit_fixed_angle(row["xy"], common_angle)
        fitted["scores"] = row["scores"]
        fitted["source_angle"] = row["source_angle"]
        if fitted["residual_p95_px"] > FIT_RESIDUAL_LIMIT_PX:
            raise RuntimeError(
                f"Supplement row exceeds residual cap: {fitted['residual_p95_px']}"
            )
        fitted_rows.append(fitted)

    raster = gdal.Open(str(paths["raster"]), gdal.GA_ReadOnly)
    if raster is None:
        raise RuntimeError(f"Cannot open raster: {paths['raster']}")
    transform = tuple(float(value) for value in raster.GetGeoTransform())
    raster_srs = osr.SpatialReference()
    raster_srs.ImportFromWkt(raster.GetProjectionRef())
    raster_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    raster = None
    metric_operation = _metric_transform(raster_srs)

    base_points_ds, base_points = _open_layer(paths["base_points"])
    base_lines_ds, base_lines = _open_layer(paths["base_lines"])
    if not {"point_id", "cluster_id", "line_id"}.issubset(_field_names(base_points)):
        raise RuntimeError("Base point schema is incompatible")
    if not {"line_id", "cluster_id"}.issubset(_field_names(base_lines)):
        raise RuntimeError("Base line schema is incompatible")

    supplement_geometries = [
        _line_geometry(transform, row["start"], row["end"])
        for row in fitted_rows
    ]
    if any(_crosses_existing(geometry, base_lines) for geometry in supplement_geometries):
        raise RuntimeError("A supplemental line crosses an existing base line")
    for first in range(len(supplement_geometries)):
        for second in range(first + 1, len(supplement_geometries)):
            if supplement_geometries[first].Crosses(supplement_geometries[second]):
                raise RuntimeError("Supplemental rows cross each other")

    output_points_ds, output_points = _create_output(
        paths["output_points"], base_points, ogr.wkbPoint
    )
    output_lines_ds, output_lines = _create_output(
        paths["output_lines"], base_lines, ogr.wkbLineString
    )
    base_point_count = _copy_layer(base_points, output_points)
    base_line_count = _copy_layer(base_lines, output_lines)
    next_point_id = _max_integer(base_points, "point_id") + 1
    next_line_id = _max_integer(base_lines, "line_id") + 1

    supplement_point_count = 0
    supplement_line_rows = []
    support_fraction = sum(row["n_points"] for row in fitted_rows) / max(
        int(roi["residual_candidate_count"]), 1
    )
    direction_confidence = min(1.0, 0.72 + 0.06 * len(fitted_rows))
    for row_index, (row, geometry) in enumerate(
        zip(fitted_rows, supplement_geometries),
        start=1,
    ):
        line_id = next_line_id
        next_line_id += 1
        length_m = _length_m(geometry, metric_operation)
        start_map = _pixel_to_map(transform, row["start"][0], row["start"][1])
        end_map = _pixel_to_map(transform, row["end"][0], row["end"][1])
        angle_map = (
            math.degrees(
                math.atan2(end_map[1] - start_map[1], end_map[0] - start_map[0])
            )
            % 180.0
        )
        structure_confidence = min(
            0.99,
            0.45
            + 0.18 * min(1.0, row["n_points"] / 15.0)
            + 0.16 * min(1.0, row["length_px"] / 450.0)
            + 0.12 * max(0.0, 1.0 - row["residual_p95_px"] / 6.0)
            + 0.09 * max(0.0, 1.0 - row["gap_p90_px"] / 95.0),
        )
        _write_feature(
            output_lines,
            values={
                "line_id": line_id,
                "cluster_id": OUTPUT_CLUSTER_ID,
                "src_line": -1000 - row_index,
                "n_points": row["n_points"],
                "angle_px": common_angle,
                "angle_map": angle_map,
                "length_px": row["length_px"],
                "length_m": length_m,
                "avg_gap_px": row["avg_gap_px"],
                "resid_p95": row["residual_p95_px"],
                "fit_resid_limit": FIT_RESIDUAL_LIMIT_PX,
                "confidence": structure_confidence,
                "direction_src": "TARGETED_RESIDUAL_HOUGH",
                "direction_conf": direction_confidence,
                "image_angle": common_angle,
                "image_raw_angle": row["source_angle"],
                "image_conf": direction_confidence,
                "image_support": support_fraction,
                "image_segments": len(fitted_rows),
                "image_components": 1,
                "obb_angle": common_angle,
                "obb_aspect": 2.0,
                "track_angle": row["source_angle"],
                "core_full_delta": 0.0,
                "guided": 0,
                "topology": "NO_CROSSING",
            },
            geometry=geometry,
        )
        for point_index, (xy, snapped, score, residual) in enumerate(
            zip(row["xy"], row["snapped"], row["scores"], row["residuals"]),
            start=1,
        ):
            _write_feature(
                output_points,
                values={
                    "point_id": next_point_id,
                    "cluster_id": OUTPUT_CLUSTER_ID,
                    "line_id": line_id,
                    "pt_idx": point_index,
                    "confidence": structure_confidence,
                    "img_score": score,
                    "snap_px": float(residual),
                    "raw_x_px": float(xy[0]),
                    "raw_y_px": float(xy[1]),
                    "snap_x_px": float(snapped[0]),
                    "snap_y_px": float(snapped[1]),
                    "source": "RESIDUAL_HOUGH_ROI_CENTERED",
                },
                geometry=_point_geometry(transform, xy),
            )
            next_point_id += 1
            supplement_point_count += 1
        supplement_line_rows.append(
            {
                "line_id": line_id,
                "n_points": row["n_points"],
                "source_angle_deg": row["source_angle"],
                "shared_angle_deg": common_angle,
                "length_px": row["length_px"],
                "length_m": length_m,
                "residual_p95_px": row["residual_p95_px"],
                "gap_p90_px": row["gap_p90_px"],
                "confidence_proxy": structure_confidence,
            }
        )

    output_points.SyncToDisk()
    output_lines.SyncToDisk()
    output_points_ds = None
    output_lines_ds = None

    report = {
        "status": STATUS,
        "method": "V11_SHORT_ROWS_PLUS_TARGETED_RESIDUAL_PARALLEL_FAMILY",
        "algorithm_sha256": args.algorithm_sha256.upper(),
        "base": {
            "points": str(paths["base_points"]),
            "lines": str(paths["base_lines"]),
            "point_count": base_point_count,
            "line_count": base_line_count,
        },
        "supplement": {
            "diagnostic": str(paths["diagnostic"]),
            "roi": args.roi_name,
            "cluster_id": OUTPUT_CLUSTER_ID,
            "shared_angle_deg": common_angle,
            "point_count": supplement_point_count,
            "line_count": len(fitted_rows),
            "center_shift_mean_px": float(np.mean(center_shifts)),
            "center_shift_max_px": float(np.max(center_shifts)),
            "lines": supplement_line_rows,
            "selection_rule": {
                "angle_min": args.angle_min,
                "angle_max": args.angle_max,
                "minimum_points": args.minimum_points,
                "maximum_residual_p95_px": args.maximum_residual_p95_px,
                "expected_rows": args.expected_rows,
            },
        },
        "output": {
            "points": str(paths["output_points"]),
            "lines": str(paths["output_lines"]),
            "point_count": base_point_count + supplement_point_count,
            "line_count": base_line_count + len(fitted_rows),
        },
        "rejected_target": {
            "name": "upper_single_curved_chain",
            "reason": (
                "Guide diagnostics split into approximately 50-57 degree and "
                "29-30 degree sections; one straight fit had residual P95 "
                "7.636 px, above the 5-6 px cap."
            ),
        },
        "limitations": [
            "The supplement was selected by targeted same-scene visual/geometry QC.",
            "Confidence is a review proxy, not measured accuracy.",
            "No independent point/line reference labels were supplied.",
        ],
        "candidate_threshold": float(threshold),
    }
    paths["output_qc"].parent.mkdir(parents=True, exist_ok=True)
    paths["output_qc"].write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--raster", required=True)
    parser.add_argument("--diagnostic", required=True)
    parser.add_argument("--roi-name", default="triangle")
    parser.add_argument("--base-points", required=True)
    parser.add_argument("--base-lines", required=True)
    parser.add_argument("--output-points", required=True)
    parser.add_argument("--output-lines", required=True)
    parser.add_argument("--output-qc", required=True)
    parser.add_argument("--angle-min", type=float, default=132.0)
    parser.add_argument("--angle-max", type=float, default=142.0)
    parser.add_argument("--minimum-points", type=int, default=10)
    parser.add_argument("--maximum-residual-p95-px", type=float, default=2.0)
    parser.add_argument("--expected-rows", type=int, default=4)
    parser.add_argument("--algorithm-sha256", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(main(parse_args()))
