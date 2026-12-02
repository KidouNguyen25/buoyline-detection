#!/usr/bin/env python3
"""Score buoy points and row lines against independently prepared GIS labels."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from osgeo import ogr, osr
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from scipy.spatial import cKDTree


def _layer(
    path: Path, name: str | None
) -> tuple[list[ogr.Geometry], osr.SpatialReference]:
    dataset = ogr.Open(str(path), 0)
    if dataset is None:
        raise RuntimeError(f"Cannot open {path}")
    layer = dataset.GetLayerByName(name) if name else dataset.GetLayerByIndex(0)
    if layer is None:
        requested = repr(name) if name else "first layer"
        raise RuntimeError(f"Layer {requested} not found in {path}")
    srs = layer.GetSpatialRef()
    if srs is None:
        raise RuntimeError(f"Layer {layer.GetName()!r} has no CRS: {path}")
    srs = srs.Clone()
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    geometries = [
        feature.GetGeometryRef().Clone()
        for feature in layer
        if feature.GetGeometryRef() is not None
        and not feature.GetGeometryRef().IsEmpty()
    ]
    dataset = None
    return geometries, srs


def _utm_srs(source: osr.SpatialReference, geometries: list[ogr.Geometry]) -> osr.SpatialReference:
    if not geometries:
        raise RuntimeError("Cannot choose metric CRS from an empty reference layer")
    centroid = geometries[0].Centroid()
    wgs84 = osr.SpatialReference()
    wgs84.ImportFromEPSG(4326)
    wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(source, wgs84)
    centroid.Transform(transform)
    lon, lat = centroid.GetX(), centroid.GetY()
    zone = max(1, min(60, int(math.floor((lon + 180.0) / 6.0)) + 1))
    epsg = (32600 if lat >= 0 else 32700) + zone
    metric = osr.SpatialReference()
    metric.ImportFromEPSG(epsg)
    metric.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return metric


def _transform(
    geometries: list[ogr.Geometry],
    source: osr.SpatialReference,
    target: osr.SpatialReference,
) -> list[ogr.Geometry]:
    operation = osr.CoordinateTransformation(source, target)
    result: list[ogr.Geometry] = []
    for geometry in geometries:
        clone = geometry.Clone()
        if clone.Transform(operation) != ogr.OGRERR_NONE:
            raise RuntimeError("Coordinate transformation failed")
        result.append(clone)
    return result


def _safe_ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator else None


def _classification(tp: int, fp: int, fn: int) -> dict[str, float | int | None]:
    precision = _safe_ratio(tp, tp + fp)
    recall = _safe_ratio(tp, tp + fn)
    f1 = (
        2.0 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _maximum_match(neighbors: list[list[int]], n_columns: int) -> np.ndarray:
    rows: list[int] = []
    columns: list[int] = []
    for row, values in enumerate(neighbors):
        rows.extend([row] * len(values))
        columns.extend(values)
    graph = csr_matrix(
        (
            np.ones(len(rows), dtype=np.int8),
            (np.asarray(rows, dtype=np.int64), np.asarray(columns, dtype=np.int64)),
        ),
        shape=(len(neighbors), n_columns),
    )
    return maximum_bipartite_matching(graph, perm_type="column")


def _score_points(
    references: list[ogr.Geometry],
    predictions: list[ogr.Geometry],
    tolerance_m: float,
) -> dict[str, object]:
    ref_xy = np.asarray([(g.GetX(), g.GetY()) for g in references], dtype=float)
    pred_xy = np.asarray([(g.GetX(), g.GetY()) for g in predictions], dtype=float)
    if not len(references) or not len(predictions):
        result = _classification(0, len(predictions), len(references))
        result["match_distance_m"] = None
        return result
    neighbors = cKDTree(pred_xy).query_ball_point(ref_xy, tolerance_m)
    matching = _maximum_match(neighbors, len(predictions))
    pairs = [(row, int(column)) for row, column in enumerate(matching) if column >= 0]
    distances = [
        float(np.linalg.norm(ref_xy[row] - pred_xy[column]))
        for row, column in pairs
    ]
    result = _classification(
        len(pairs), len(predictions) - len(pairs), len(references) - len(pairs)
    )
    result["match_distance_m"] = {
        "mean": float(np.mean(distances)) if distances else None,
        "p95": float(np.quantile(distances, 0.95)) if distances else None,
        "max": max(distances) if distances else None,
    }
    return result


def _longest_line(geometry: ogr.Geometry) -> ogr.Geometry:
    flat = ogr.GT_Flatten(geometry.GetGeometryType())
    if flat == ogr.wkbLineString:
        return geometry
    if flat == ogr.wkbMultiLineString:
        parts = [geometry.GetGeometryRef(i) for i in range(geometry.GetGeometryCount())]
        return max(parts, key=lambda part: part.Length())
    raise RuntimeError(f"Expected line geometry, got OGR type {flat}")


def _line_record(geometry: ogr.Geometry) -> dict[str, object]:
    line = _longest_line(geometry)
    if line.GetPointCount() < 2:
        raise RuntimeError("Reference or prediction line has fewer than two vertices")
    start = np.asarray(line.GetPoint_2D(0), dtype=float)
    end = np.asarray(line.GetPoint_2D(line.GetPointCount() - 1), dtype=float)
    vector = end - start
    length = float(np.linalg.norm(vector))
    if length <= 0:
        raise RuntimeError("Reference or prediction contains a zero-length line")
    unit = vector / length
    angle = float(math.degrees(math.atan2(unit[1], unit[0])) % 180.0)
    return {
        "start": start,
        "end": end,
        "mid": (start + end) / 2.0,
        "unit": unit,
        "length": length,
        "angle": angle,
    }


def _angle_delta(first: float, second: float) -> float:
    delta = abs(first - second) % 180.0
    return min(delta, 180.0 - delta)


def _line_pair_ok(
    reference: dict[str, object],
    prediction: dict[str, object],
    tolerance_m: float,
    angle_tolerance_deg: float,
    minimum_overlap: float,
) -> tuple[bool, float]:
    angle_delta = _angle_delta(
        float(reference["angle"]), float(prediction["angle"])
    )
    if angle_delta > angle_tolerance_deg:
        return False, 0.0
    ref_unit = np.asarray(reference["unit"])
    normal = np.asarray([-ref_unit[1], ref_unit[0]])
    normal_distance = abs(
        float(
            np.dot(
                np.asarray(prediction["mid"]) - np.asarray(reference["mid"]),
                normal,
            )
        )
    )
    if normal_distance > tolerance_m:
        return False, 0.0
    origin = np.asarray(reference["start"])
    ref_projection = sorted(
        [
            float(np.dot(np.asarray(reference["start"]) - origin, ref_unit)),
            float(np.dot(np.asarray(reference["end"]) - origin, ref_unit)),
        ]
    )
    pred_projection = sorted(
        [
            float(np.dot(np.asarray(prediction["start"]) - origin, ref_unit)),
            float(np.dot(np.asarray(prediction["end"]) - origin, ref_unit)),
        ]
    )
    overlap = max(
        0.0,
        min(ref_projection[1], pred_projection[1])
        - max(ref_projection[0], pred_projection[0]),
    )
    overlap_ratio = overlap / min(
        float(reference["length"]), float(prediction["length"])
    )
    return overlap_ratio >= minimum_overlap, overlap


def _score_lines(
    references: list[ogr.Geometry],
    predictions: list[ogr.Geometry],
    tolerance_m: float,
    angle_tolerance_deg: float,
    minimum_overlap: float,
) -> dict[str, object]:
    ref_records = [_line_record(g) for g in references]
    pred_records = [_line_record(g) for g in predictions]
    neighbors: list[list[int]] = []
    overlap_lookup: dict[tuple[int, int], float] = {}
    for ref_index, reference in enumerate(ref_records):
        candidates: list[int] = []
        for pred_index, prediction in enumerate(pred_records):
            ok, overlap = _line_pair_ok(
                reference,
                prediction,
                tolerance_m,
                angle_tolerance_deg,
                minimum_overlap,
            )
            if ok:
                candidates.append(pred_index)
                overlap_lookup[(ref_index, pred_index)] = overlap
        neighbors.append(candidates)
    matching = (
        _maximum_match(neighbors, len(pred_records))
        if ref_records and pred_records
        else np.full(len(ref_records), -1, dtype=int)
    )
    pairs = [(row, int(column)) for row, column in enumerate(matching) if column >= 0]
    result = _classification(
        len(pairs),
        len(pred_records) - len(pairs),
        len(ref_records) - len(pairs),
    )
    covered_length = sum(overlap_lookup[pair] for pair in pairs)
    result["length_weighted_precision"] = _safe_ratio(
        covered_length, sum(float(record["length"]) for record in pred_records)
    )
    result["length_weighted_recall"] = _safe_ratio(
        covered_length, sum(float(record["length"]) for record in ref_records)
    )
    result["matched_overlap_m"] = covered_length
    return result


def _passes_95(point_metrics: dict, line_metrics: dict) -> bool:
    values = (
        point_metrics["precision"],
        point_metrics["recall"],
        line_metrics["precision"],
        line_metrics["recall"],
    )
    return all(value is not None and value >= 0.95 for value in values)


def _unverified_metrics(
    reference_count: int, prediction_count: int
) -> dict[str, int | None]:
    return {
        "reference_count": reference_count,
        "prediction_count": prediction_count,
        "true_positive": None,
        "false_positive": None,
        "false_negative": None,
        "precision": None,
        "recall": None,
        "f1": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--prediction-points", required=True, type=Path)
    parser.add_argument("--prediction-lines", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--labeler", required=True)
    parser.add_argument("--reference-provenance", required=True)
    parser.add_argument("--algorithm-sha256", required=True)
    parser.add_argument("--point-tolerance-m", type=float, default=0.75)
    parser.add_argument("--line-tolerance-m", type=float, default=1.50)
    parser.add_argument("--line-angle-tolerance-deg", type=float, default=5.0)
    parser.add_argument("--line-minimum-overlap", type=float, default=0.50)
    args = parser.parse_args()

    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite: {args.output}")

    ref_points, ref_point_srs = _layer(args.reference, "reference_points")
    ref_lines, ref_line_srs = _layer(args.reference, "reference_lines")
    pred_points, pred_point_srs = _layer(args.prediction_points, None)
    pred_lines, pred_line_srs = _layer(args.prediction_lines, None)

    if not ref_points or not ref_lines:
        status = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"
        metric_srs = None
        point_metrics = _unverified_metrics(len(ref_points), len(pred_points))
        line_metrics = _unverified_metrics(len(ref_lines), len(pred_lines))
    else:
        metric_srs = _utm_srs(ref_point_srs, ref_points)
        ref_points = _transform(ref_points, ref_point_srs, metric_srs)
        ref_lines = _transform(ref_lines, ref_line_srs, metric_srs)
        pred_points = _transform(pred_points, pred_point_srs, metric_srs)
        pred_lines = _transform(pred_lines, pred_line_srs, metric_srs)
        point_metrics = _score_points(
            ref_points, pred_points, args.point_tolerance_m
        )
        line_metrics = _score_lines(
            ref_lines,
            pred_lines,
            args.line_tolerance_m,
            args.line_angle_tolerance_deg,
            args.line_minimum_overlap,
        )
        status = (
            "VERIFIED_95_PASS"
            if _passes_95(point_metrics, line_metrics)
            else "VERIFIED_95_FAIL"
        )

    result = {
        "status": status,
        "gate_definition": (
            "PASS only when point precision, point recall, line precision, "
            "and line recall are all >= 0.95."
        ),
        "labeler": args.labeler,
        "reference_provenance": args.reference_provenance,
        "algorithm_sha256": args.algorithm_sha256.upper(),
        "metric_crs": metric_srs.GetAuthorityCode(None) if metric_srs else None,
        "thresholds": {
            "point_tolerance_m": args.point_tolerance_m,
            "line_tolerance_m": args.line_tolerance_m,
            "line_angle_tolerance_deg": args.line_angle_tolerance_deg,
            "line_minimum_overlap": args.line_minimum_overlap,
        },
        "points": point_metrics,
        "lines": line_metrics,
        "inputs": {
            "reference": str(args.reference),
            "prediction_points": str(args.prediction_points),
            "prediction_lines": str(args.prediction_lines),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
