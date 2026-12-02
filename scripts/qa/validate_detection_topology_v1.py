#!/usr/bin/env python3
"""Validate buoy point/line references, residuals, directions, and crossings."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from osgeo import ogr


STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"


def _open_layer(path: Path):
    dataset = ogr.Open(str(path), 0)
    if dataset is None:
        raise RuntimeError(f"Cannot open: {path}")
    layer = dataset.GetLayer(0)
    if layer is None:
        raise RuntimeError(f"No layer in: {path}")
    return dataset, layer


def _angle_delta(a: float, b: float) -> float:
    return abs((float(a) - float(b) + 90.0) % 180.0 - 90.0)


def _proper_cross(a0, a1, b0, b1, tolerance: float = 1.0e-14) -> bool:
    if (
        max(a0[0], a1[0]) < min(b0[0], b1[0])
        or max(b0[0], b1[0]) < min(a0[0], a1[0])
        or max(a0[1], a1[1]) < min(b0[1], b1[1])
        or max(b0[1], b1[1]) < min(a0[1], a1[1])
    ):
        return False

    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (
            q[1] - p[1]
        ) * (r[0] - p[0])

    values = (
        orient(a0, a1, b0),
        orient(a0, a1, b1),
        orient(b0, b1, a0),
        orient(b0, b1, a1),
    )
    if any(abs(value) <= tolerance for value in values):
        return False
    return (values[0] > 0) != (values[1] > 0) and (
        values[2] > 0
    ) != (values[3] > 0)


def validate(points_path: Path, lines_path: Path) -> dict[str, object]:
    points_ds, points = _open_layer(points_path)
    lines_ds, lines = _open_layer(lines_path)

    line_rows = []
    line_ids = set()
    duplicate_line_ids = 0
    two_vertex_failures = 0
    cluster_angles = defaultdict(list)
    fit_limits = {}
    declared_counts = {}

    for feature in lines:
        line_id = int(feature.GetField("line_id"))
        if line_id in line_ids:
            duplicate_line_ids += 1
        line_ids.add(line_id)
        cluster_id = int(feature.GetField("cluster_id"))
        angle = float(feature.GetField("angle_px"))
        cluster_angles[cluster_id].append(angle)
        fit_limits[line_id] = float(feature.GetField("fit_resid_limit"))
        declared_counts[line_id] = int(feature.GetField("n_points"))
        geometry = feature.GetGeometryRef()
        point_count = geometry.GetPointCount() if geometry is not None else 0
        if point_count != 2:
            two_vertex_failures += 1
        if point_count >= 2:
            start = geometry.GetPoint(0)[:2]
            end = geometry.GetPoint(point_count - 1)[:2]
            line_rows.append((line_id, start, end))

    referenced_counts = Counter()
    point_ids = set()
    duplicate_point_ids = 0
    missing_line_references = 0
    residual_limit_failures = 0
    max_residual_over_limit = 0.0
    point_cluster_mismatches = 0
    line_cluster_lookup = {}
    lines.ResetReading()
    for feature in lines:
        line_cluster_lookup[int(feature.GetField("line_id"))] = int(
            feature.GetField("cluster_id")
        )

    for feature in points:
        point_id = int(feature.GetField("point_id"))
        if point_id in point_ids:
            duplicate_point_ids += 1
        point_ids.add(point_id)
        line_id = int(feature.GetField("line_id"))
        referenced_counts[line_id] += 1
        if line_id not in line_ids:
            missing_line_references += 1
            continue
        if int(feature.GetField("cluster_id")) != line_cluster_lookup[line_id]:
            point_cluster_mismatches += 1
        residual = float(feature.GetField("snap_px"))
        excess = residual - fit_limits[line_id]
        if excess > 1.0e-6:
            residual_limit_failures += 1
            max_residual_over_limit = max(max_residual_over_limit, excess)

    line_count_mismatches = sum(
        referenced_counts[line_id] != declared_counts[line_id]
        for line_id in line_ids
    )
    unreferenced_lines = sum(
        referenced_counts[line_id] == 0 for line_id in line_ids
    )

    proper_crossings = 0
    for index, (_, a0, a1) in enumerate(line_rows):
        for _, b0, b1 in line_rows[index + 1 :]:
            if _proper_cross(a0, a1, b0, b1):
                proper_crossings += 1

    max_angle_spread = 0.0
    for angles in cluster_angles.values():
        for index, first in enumerate(angles):
            for second in angles[index + 1 :]:
                max_angle_spread = max(
                    max_angle_spread, _angle_delta(first, second)
                )

    passed = (
        duplicate_line_ids == 0
        and duplicate_point_ids == 0
        and two_vertex_failures == 0
        and missing_line_references == 0
        and point_cluster_mismatches == 0
        and residual_limit_failures == 0
        and line_count_mismatches == 0
        and unreferenced_lines == 0
        and proper_crossings == 0
        and max_angle_spread <= 0.01
    )
    points_ds = None
    lines_ds = None
    return {
        "status": STATUS,
        "inputs": {
            "points": str(points_path),
            "lines": str(lines_path),
        },
        "counts": {
            "points": len(point_ids),
            "lines": len(line_ids),
            "clusters": len(cluster_angles),
        },
        "topology": {
            "proper_crossings": proper_crossings,
            "two_vertex_failures": two_vertex_failures,
            "max_within_cluster_angle_spread_deg": round(
                max_angle_spread, 6
            ),
        },
        "references": {
            "duplicate_point_ids": duplicate_point_ids,
            "duplicate_line_ids": duplicate_line_ids,
            "missing_line_references": missing_line_references,
            "point_cluster_mismatches": point_cluster_mismatches,
            "line_count_mismatches": line_count_mismatches,
            "unreferenced_lines": unreferenced_lines,
        },
        "residuals": {
            "failures_over_declared_fit_limit": residual_limit_failures,
            "max_excess_px": round(max_residual_over_limit, 6),
        },
        "passed": passed,
        "metric_scope": (
            "Technical topology QC only; this is not Accuracy, Precision, "
            "Recall, F1, or Kappa."
        ),
    }


def main(args):
    output = Path(args.output_json).resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite: {output}")
    report = validate(
        Path(args.points).resolve(),
        Path(args.lines).resolve(),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["passed"]:
        raise SystemExit(1)


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--points", required=True)
    parser.add_argument("--lines", required=True)
    parser.add_argument("--output-json", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    ogr.UseExceptions()
    main(parse_args())
