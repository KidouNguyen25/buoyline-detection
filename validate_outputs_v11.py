"""Read-only validation for v11 bright-centre points and fitted line layers."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from osgeo import ogr


def angle_delta(first: float, second: float) -> float:
    return abs(((float(first) - float(second) + 90.0) % 180.0) - 90.0)


def crs_authid(layer) -> str:
    spatial_ref = layer.GetSpatialRef()
    if spatial_ref is None:
        return ""
    spatial_ref.AutoIdentifyEPSG()
    authority = spatial_ref.GetAuthorityName(None)
    code = spatial_ref.GetAuthorityCode(None)
    return f"{authority}:{code}" if authority and code else ""


def envelopes_overlap(first, second) -> bool:
    return not (
        first[1] < second[0]
        or second[1] < first[0]
        or first[3] < second[2]
        or second[3] < first[2]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--points", required=True)
    parser.add_argument("--lines", required=True)
    parser.add_argument("--expected-crs", default="")
    parser.add_argument("--output-json", default="")
    args = parser.parse_args()

    point_dataset = ogr.Open(args.points, 0)
    line_dataset = ogr.Open(args.lines, 0)
    if point_dataset is None or line_dataset is None:
        raise RuntimeError("One or both output datasets are invalid.")
    point_layer = point_dataset.GetLayer(0)
    line_layer = line_dataset.GetLayer(0)

    line_records = []
    line_geometries = {}
    line_limits = {}
    cluster_angles = {}
    vertex_failures = 0
    topology_attribute_failures = 0
    for feature in line_layer:
        line_id = int(feature.GetField("line_id"))
        cluster_id = int(feature.GetField("cluster_id"))
        angle = float(feature.GetField("angle_px"))
        geometry = feature.GetGeometryRef().Clone()
        if geometry.GetGeometryName().upper() != "LINESTRING":
            vertex_failures += 1
        elif geometry.GetPointCount() != 2:
            vertex_failures += 1
        if str(feature.GetField("topology")) not in {
            "NO_CROSSING",
            "PARALLEL_NON_CROSSING",
        }:
            topology_attribute_failures += 1
        line_records.append((line_id, geometry.GetEnvelope(), geometry))
        line_geometries[line_id] = geometry
        limit_index = feature.GetFieldIndex("fit_resid_limit")
        line_limits[line_id] = (
            float(feature.GetField(limit_index)) if limit_index >= 0 else 4.0
        )
        cluster_angles.setdefault(cluster_id, []).append(angle)

    crossings = []
    active = []
    for line_id, envelope, geometry in sorted(
        line_records, key=lambda item: item[1][0]
    ):
        active = [item for item in active if item[1][1] >= envelope[0]]
        for other_id, other_envelope, other_geometry in active:
            if envelopes_overlap(envelope, other_envelope) and geometry.Crosses(
                other_geometry
            ):
                crossings.append((other_id, line_id))
        active.append((line_id, envelope, geometry))

    missing_refs = 0
    residual_limit_failures = 0
    max_snap_px = 0.0
    max_point_line_distance = 0.0
    for feature in point_layer:
        line_id = int(feature.GetField("line_id"))
        line_geometry = line_geometries.get(line_id)
        if line_geometry is None:
            missing_refs += 1
            continue
        snap_px = float(feature.GetField("snap_px"))
        max_snap_px = max(max_snap_px, snap_px)
        if snap_px > line_limits.get(line_id, 4.0) + 0.05:
            residual_limit_failures += 1
        max_point_line_distance = max(
            max_point_line_distance,
            float(feature.GetGeometryRef().Distance(line_geometry)),
        )

    max_angle_spread = 0.0
    for angles in cluster_angles.values():
        reference = angles[0]
        max_angle_spread = max(
            max_angle_spread,
            max(angle_delta(value, reference) for value in angles),
        )

    point_crs = crs_authid(point_layer)
    line_crs = crs_authid(line_layer)
    failures = (
        vertex_failures
        + topology_attribute_failures
        + len(crossings)
        + missing_refs
        + residual_limit_failures
        + int(max_angle_spread > 1.0e-9)
    )
    if args.expected_crs:
        failures += int(point_crs != args.expected_crs)
        failures += int(line_crs != args.expected_crs)

    report = {
        "point_geometry_mode": "LOCAL_BRIGHT_CENTER_UNSNAPPED",
        "points": int(point_layer.GetFeatureCount()),
        "lines": int(line_layer.GetFeatureCount()),
        "point_crs": point_crs,
        "line_crs": line_crs,
        "two_vertex_line_failures": vertex_failures,
        "topology_attribute_failures": topology_attribute_failures,
        "proper_crossings": len(crossings),
        "crossing_pairs": crossings[:20],
        "missing_point_line_references": missing_refs,
        "residual_limit_failures": residual_limit_failures,
        "max_snap_px_audit": max_snap_px,
        "max_point_to_assigned_line_map_units_expected_nonzero": (
            max_point_line_distance
        ),
        "max_within_cluster_angle_spread_deg": max_angle_spread,
        "failures": failures,
        "passed": failures == 0,
        "status": "UNVERIFIED_WITHOUT_REFERENCE_LABELS",
    }
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    print(serialized, flush=True)
    if args.output_json:
        output = Path(args.output_json).resolve()
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(serialized, encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    ogr.UseExceptions()
    raise SystemExit(main())
