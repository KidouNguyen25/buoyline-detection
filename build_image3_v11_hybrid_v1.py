#!/usr/bin/env python3
"""Build a conservative image-3 result from v11 plus one verified faint cluster.

The high-recall source contains many false positives, so this script imports only
cluster 9 (the isolated top-right raft) and remaps its IDs. Existing files are
never overwritten.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from osgeo import ogr


STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"
SUPPLEMENT_SOURCE_CLUSTER = 9
SUPPLEMENT_OUTPUT_CLUSTER = 109
SUPPLEMENT_FIT_RESID_LIMIT = 6.0


def open_layer(path: Path):
    dataset = ogr.Open(str(path), 0)
    if dataset is None:
        raise RuntimeError(f"Cannot open vector dataset: {path}")
    layer = dataset.GetLayer(0)
    if layer is None:
        raise RuntimeError(f"No layer found in: {path}")
    return dataset, layer


def create_output(path: Path, template_layer, geometry_type: int):
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    driver = ogr.GetDriverByName("GPKG")
    dataset = driver.CreateDataSource(str(path))
    if dataset is None:
        raise RuntimeError(f"Cannot create output: {path}")
    layer = dataset.CreateLayer(
        path.stem,
        template_layer.GetSpatialRef(),
        geometry_type,
    )
    template_definition = template_layer.GetLayerDefn()
    for index in range(template_definition.GetFieldCount()):
        field = template_definition.GetFieldDefn(index)
        if layer.CreateField(field) != ogr.OGRERR_NONE:
            raise RuntimeError(f"Cannot create field {field.GetName()} in {path}")
    return dataset, layer


def field_names(layer) -> list[str]:
    definition = layer.GetLayerDefn()
    return [
        definition.GetFieldDefn(index).GetName()
        for index in range(definition.GetFieldCount())
    ]


def write_feature(output_layer, source_feature, overrides: dict[str, object]):
    output_definition = output_layer.GetLayerDefn()
    output_feature = ogr.Feature(output_definition)
    source_index = {
        source_feature.GetFieldDefnRef(index).GetName(): index
        for index in range(source_feature.GetFieldCount())
    }
    for index in range(output_definition.GetFieldCount()):
        name = output_definition.GetFieldDefn(index).GetName()
        if name in overrides:
            value = overrides[name]
        elif name in source_index and source_feature.IsFieldSetAndNotNull(source_index[name]):
            value = source_feature.GetField(source_index[name])
        else:
            continue
        if value is not None:
            output_feature.SetField(name, value)
    geometry = source_feature.GetGeometryRef()
    if geometry is not None:
        output_feature.SetGeometry(geometry.Clone())
    if output_layer.CreateFeature(output_feature) != ogr.OGRERR_NONE:
        raise RuntimeError("Failed to create output feature")


def max_integer_field(layer, name: str) -> int:
    maximum = -1
    layer.ResetReading()
    for feature in layer:
        value = feature.GetField(name)
        if value is not None:
            maximum = max(maximum, int(value))
    layer.ResetReading()
    return maximum


def copy_base(source_layer, output_layer) -> int:
    count = 0
    source_layer.ResetReading()
    for feature in source_layer:
        write_feature(output_layer, feature, {})
        count += 1
    return count


def build_hybrid(args) -> dict[str, object]:
    paths = {
        "base_points": Path(args.base_points),
        "base_lines": Path(args.base_lines),
        "supplement_points": Path(args.supplement_points),
        "supplement_lines": Path(args.supplement_lines),
        "output_points": Path(args.output_points),
        "output_lines": Path(args.output_lines),
        "output_qc": Path(args.output_qc),
    }
    for key in ("base_points", "base_lines", "supplement_points", "supplement_lines"):
        if not paths[key].is_file():
            raise FileNotFoundError(f"Missing {key}: {paths[key]}")
    for key in ("output_points", "output_lines", "output_qc"):
        if paths[key].exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {paths[key]}")

    base_points_ds, base_points = open_layer(paths["base_points"])
    base_lines_ds, base_lines = open_layer(paths["base_lines"])
    supplement_points_ds, supplement_points = open_layer(paths["supplement_points"])
    supplement_lines_ds, supplement_lines = open_layer(paths["supplement_lines"])

    required_point_fields = {"point_id", "cluster_id", "line_id"}
    required_line_fields = {"line_id", "cluster_id"}
    if not required_point_fields.issubset(field_names(base_points)):
        raise RuntimeError("Base point schema is missing required ID fields")
    if not required_line_fields.issubset(field_names(base_lines)):
        raise RuntimeError("Base line schema is missing required ID fields")

    output_points_ds, output_points = create_output(
        paths["output_points"], base_points, ogr.wkbPoint
    )
    output_lines_ds, output_lines = create_output(
        paths["output_lines"], base_lines, ogr.wkbLineString
    )

    base_line_count = copy_base(base_lines, output_lines)
    base_point_count = copy_base(base_points, output_points)
    next_line_id = max_integer_field(base_lines, "line_id") + 1
    next_point_id = max_integer_field(base_points, "point_id") + 1

    supplement_line_map: dict[int, int] = {}
    supplement_angles: list[float] = []
    supplement_lines.SetAttributeFilter(
        f"cluster_id = {SUPPLEMENT_SOURCE_CLUSTER}"
    )
    for feature in supplement_lines:
        old_line_id = int(feature.GetField("line_id"))
        new_line_id = next_line_id
        next_line_id += 1
        supplement_line_map[old_line_id] = new_line_id
        angle = feature.GetField("angle_px")
        if angle is not None:
            supplement_angles.append(float(angle))
        write_feature(
            output_lines,
            feature,
            {
                "line_id": new_line_id,
                "cluster_id": SUPPLEMENT_OUTPUT_CLUSTER,
                "src_line": old_line_id,
                "fit_resid_limit": SUPPLEMENT_FIT_RESID_LIMIT,
                "topology": "NO_CROSSING",
            },
        )
    supplement_lines.SetAttributeFilter(None)

    supplement_point_count = 0
    supplement_points.SetAttributeFilter(
        f"cluster_id = {SUPPLEMENT_SOURCE_CLUSTER}"
    )
    for feature in supplement_points:
        old_line_id = int(feature.GetField("line_id"))
        new_line_id = supplement_line_map.get(old_line_id)
        if new_line_id is None:
            continue
        write_feature(
            output_points,
            feature,
            {
                "point_id": next_point_id,
                "cluster_id": SUPPLEMENT_OUTPUT_CLUSTER,
                "line_id": new_line_id,
                "source": "V7_RECALL_C9_CENTERED",
            },
        )
        next_point_id += 1
        supplement_point_count += 1
    supplement_points.SetAttributeFilter(None)

    output_points.SyncToDisk()
    output_lines.SyncToDisk()
    output_points_ds = None
    output_lines_ds = None

    supplement_line_count = len(supplement_line_map)
    if supplement_line_count != 40 or supplement_point_count != 397:
        raise RuntimeError(
            "Unexpected supplement size: "
            f"{supplement_point_count} points / {supplement_line_count} lines"
        )

    report = {
        "status": STATUS,
        "method": "V11_HIGH_PRECISION_PLUS_TARGETED_FAINT_CLUSTER",
        "base": {
            "points": str(paths["base_points"]),
            "lines": str(paths["base_lines"]),
            "point_count": base_point_count,
            "line_count": base_line_count,
        },
        "supplement": {
            "points": str(paths["supplement_points"]),
            "lines": str(paths["supplement_lines"]),
            "source_cluster_id": SUPPLEMENT_SOURCE_CLUSTER,
            "output_cluster_id": SUPPLEMENT_OUTPUT_CLUSTER,
            "point_count": supplement_point_count,
            "line_count": supplement_line_count,
            "angle_px_min": min(supplement_angles),
            "angle_px_max": max(supplement_angles),
            "fit_resid_limit_px": SUPPLEMENT_FIT_RESID_LIMIT,
            "selection_reason": (
                "Only the visually confirmed isolated top-right raft is imported; "
                "all other high-recall detections are excluded."
            ),
        },
        "output": {
            "points": str(paths["output_points"]),
            "lines": str(paths["output_lines"]),
            "point_count": base_point_count + supplement_point_count,
            "line_count": base_line_count + supplement_line_count,
        },
        "limitations": [
            "The supplement was selected by targeted visual/geometry QC.",
            "No independent point/line reference labels were supplied.",
            "Accuracy, Precision, Recall, F1 and Kappa remain unverified.",
        ],
    }
    paths["output_qc"].parent.mkdir(parents=True, exist_ok=True)
    paths["output_qc"].write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return report


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-points", required=True)
    parser.add_argument("--base-lines", required=True)
    parser.add_argument("--supplement-points", required=True)
    parser.add_argument("--supplement-lines", required=True)
    parser.add_argument("--output-points", required=True)
    parser.add_argument("--output-lines", required=True)
    parser.add_argument("--output-qc", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(build_hybrid(parse_args()), indent=2, ensure_ascii=False))
