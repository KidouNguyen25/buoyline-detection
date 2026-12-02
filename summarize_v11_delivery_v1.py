#!/usr/bin/env python3
"""Create a reproducible delivery summary for the two Quang Ninh samples."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from osgeo import ogr
from pyproj import Geod


STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def raster_summary(metadata_path: Path) -> dict[str, object]:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    source = metadata["source"]
    control = metadata["control"]
    corners = metadata["georeferencing"]["corner_coordinates"]
    ring = [
        corners["upper_left"],
        corners["upper_right"],
        corners["lower_right"],
        corners["lower_left"],
    ]
    geod = Geod(ellps="WGS84")
    area_m2, _ = geod.polygon_area_perimeter(
        [point[0] for point in ring],
        [point[1] for point in ring],
    )
    return {
        "metadata": str(metadata_path),
        "artifact": metadata["artifact"]["path"],
        "source": source["path"],
        "acquisition_label": source["acquisition_label"],
        "width_px": int(source["width"]),
        "height_px": int(source["height"]),
        "crs": metadata["georeferencing"]["crs"],
        "gsd_m_per_pixel": float(control["source_ground_resolution_m_per_pixel"]),
        "gsd_cm_per_pixel": round(
            100.0 * float(control["source_ground_resolution_m_per_pixel"]), 3
        ),
        "footprint_area_m2": round(abs(float(area_m2)), 2),
        "footprint_area_km2": round(abs(float(area_m2)) / 1_000_000.0, 6),
        "registration_accuracy_note": control["accuracy_note"],
    }


def vector_summary(points_path: Path, lines_path: Path) -> dict[str, object]:
    point_ds = ogr.Open(str(points_path), 0)
    line_ds = ogr.Open(str(lines_path), 0)
    if point_ds is None or line_ds is None:
        raise RuntimeError("Cannot open point/line GeoPackages")
    point_layer = point_ds.GetLayer(0)
    line_layer = line_ds.GetLayer(0)
    clusters: set[int] = set()
    cluster_angles: dict[int, set[float]] = {}
    total_length_m = 0.0
    for feature in line_layer:
        cluster_id = int(feature.GetField("cluster_id"))
        clusters.add(cluster_id)
        angle = feature.GetField("angle_px")
        if angle is not None:
            cluster_angles.setdefault(cluster_id, set()).add(
                round(float(angle), 3)
            )
        length = feature.GetField("length_m")
        if length is not None:
            total_length_m += float(length)
    return {
        "points": str(points_path),
        "lines": str(lines_path),
        "point_count": int(point_layer.GetFeatureCount()),
        "line_count": int(line_layer.GetFeatureCount()),
        "cluster_count": len(clusters),
        "total_detected_line_length_m": round(total_length_m, 3),
        "cluster_angles_px_deg": {
            str(cluster_id): sorted(angles)
            for cluster_id, angles in sorted(cluster_angles.items())
        },
        "points_sha256": sha256(points_path),
        "lines_sha256": sha256(lines_path),
    }


def load_qc(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def main(args):
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)

    algorithm = Path(args.algorithm)
    image2_raster = raster_summary(Path(args.image2_metadata))
    image3_raster = raster_summary(Path(args.image3_metadata))
    image2_vectors = vector_summary(
        Path(args.image2_points), Path(args.image2_lines)
    )
    image3_vectors = vector_summary(
        Path(args.image3_points), Path(args.image3_lines)
    )
    image2_alignment = load_qc(Path(args.image2_alignment_qc))
    image3_alignment = load_qc(Path(args.image3_alignment_qc))
    image2_topology = load_qc(Path(args.image2_topology_qc))
    image3_topology = load_qc(Path(args.image3_topology_qc))

    report = {
        "status": STATUS,
        "study_area": "Quang Ninh, Viet Nam",
        "dataset": {
            "uav_image_count": 0,
            "satellite_image_count": 2,
            "acquisition": "Google Earth Pro, 2021-02",
            "image2": image2_raster,
            "image3": image3_raster,
            "summed_footprint_area_km2_not_deduplicated": round(
                image2_raster["footprint_area_km2"]
                + image3_raster["footprint_area_km2"],
                6,
            ),
        },
        "algorithm": {
            "path": str(algorithm),
            "sha256": sha256(algorithm),
            "version": "v11",
            "point_geometry": "LOCAL_BRIGHT_CENTER_UNSNAPPED",
            "row_direction": "BROAD_LONG_ROW_COHERENCE_WITH_FINE_REFINEMENT",
            "topology": "PARALLEL_WITHIN_CLUSTER_NO_PROPER_CROSSING",
        },
        "image2": {
            "vectors": image2_vectors,
            "brightness_overlap_pct": image2_alignment["phase4_overlap"][
                "overlap_percentage"
            ],
            "mean_point_brightness": image2_alignment["phase4_overlap"][
                "mean_sampled_brightness"
            ],
            "crs_alignment_passed": image2_alignment["overall_passed"],
            "topology_passed": image2_topology["passed"],
            "proper_crossings": image2_topology["proper_crossings"],
        },
        "image3": {
            "vectors": image3_vectors,
            "brightness_overlap_pct": image3_alignment["phase4_overlap"][
                "overlap_percentage"
            ],
            "mean_point_brightness": image3_alignment["phase4_overlap"][
                "mean_sampled_brightness"
            ],
            "crs_alignment_passed": image3_alignment["overall_passed"],
            "topology_passed": image3_topology["passed"],
            "proper_crossings": image3_topology["proper_crossings"],
            "targeted_faint_cluster": {
                "cluster_id": 109,
                "point_count": 397,
                "line_count": 40,
                "angle_px_deg": 138.0,
            },
        },
        "independent_accuracy_metrics": {
            "overall_accuracy": None,
            "kappa": None,
            "precision_buoy_point": None,
            "recall_buoy_point": None,
            "f1_buoy_point": None,
            "precision_buoy_line": None,
            "recall_buoy_line": None,
            "f1_buoy_line": None,
            "reason": (
                "No independently prepared point/line reference labels were "
                "provided. Proxy QA must not be reported as recognition accuracy."
            ),
        },
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--algorithm", required=True)
    parser.add_argument("--image2-metadata", required=True)
    parser.add_argument("--image2-points", required=True)
    parser.add_argument("--image2-lines", required=True)
    parser.add_argument("--image2-alignment-qc", required=True)
    parser.add_argument("--image2-topology-qc", required=True)
    parser.add_argument("--image3-metadata", required=True)
    parser.add_argument("--image3-points", required=True)
    parser.add_argument("--image3-lines", required=True)
    parser.add_argument("--image3-alignment-qc", required=True)
    parser.add_argument("--image3-topology-qc", required=True)
    parser.add_argument("--output", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    ogr.UseExceptions()
    main(parse_args())
