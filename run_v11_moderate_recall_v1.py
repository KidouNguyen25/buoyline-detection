# -*- coding: utf-8 -*-
"""Run a moderate-recall v11 diagnostic pass on both Quang Ninh rasters."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from qgis.core import (
    QgsApplication,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsRasterLayer,
    QgsVectorLayer,
)

from run_v11_samples_v1 import (
    ALGORITHM,
    PROJECT,
    STATUS,
    _load_algorithm,
    _sha256,
)


PARAMETERS = {
    "TOP_PERCENTILE": 97.5,
    "TILE_PERCENTILE": 97.0,
    "MIN_BRIGHTNESS": 70.0,
    "MIN_SCORE": 5.0,
    "CLUSTER_DILATE": 55,
    "ROW_TOLERANCE": 6.0,
    "MAX_RESIDUAL": 4.0,
    "MAX_GAP": 90.0,
    "MIN_POINTS": 4,
    "MIN_LENGTH": 60.0,
    "MIN_CONFIDENCE": 0.35,
    "WATER_MASK": True,
    "SNAP_POINTS": False,
}


def _count(path: Path) -> int:
    layer = QgsVectorLayer(str(path), path.stem, "ogr")
    if not layer.isValid():
        raise RuntimeError(f"Invalid output layer: {path}")
    return int(layer.featureCount())


def run_one(
    module,
    name: str,
    raster_path: Path,
    point_path: Path,
    line_path: Path,
):
    for output in (point_path, line_path):
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
    raster = QgsRasterLayer(str(raster_path), name)
    if not raster.isValid():
        raise RuntimeError(f"Invalid raster: {raster_path}")
    algorithm = module.BuoyLineDetectorV11()
    algorithm.initAlgorithm()
    parameters = PARAMETERS | {
        "INPUT": raster,
        "OUTPUT_POINTS": str(point_path),
        "OUTPUT_LINES": str(line_path),
    }
    context = QgsProcessingContext()
    feedback = QgsProcessingFeedback()
    started = time.perf_counter()
    result = algorithm.processAlgorithm(parameters, context, feedback)
    elapsed = time.perf_counter() - started
    return {
        "sample": name,
        "raster": str(raster_path),
        "points": str(point_path),
        "lines": str(line_path),
        "point_count": _count(point_path),
        "line_count": _count(line_path),
        "crossings_removed": int(result.get("CROSSINGS_REMOVED", 0)),
        "elapsed_seconds": round(elapsed, 3),
        "point_sha256": _sha256(point_path),
        "line_sha256": _sha256(line_path),
        "parameters": PARAMETERS
        | {
            "INPUT": str(raster_path),
            "OUTPUT_POINTS": str(point_path),
            "OUTPUT_LINES": str(line_path),
        },
    }


def main(args):
    output_json = Path(args.output_json).resolve()
    if output_json.exists():
        raise FileExistsError(f"Refusing to overwrite: {output_json}")
    output_json.parent.mkdir(parents=True, exist_ok=True)
    QgsApplication.setPrefixPath(
        r"C:\Program Files\QGIS 3.44.11\apps\qgis-ltr", True
    )
    application = QgsApplication([], False)
    application.initQgis()
    try:
        module = _load_algorithm()
        runs = [
            run_one(
                module,
                "QN_202102_2",
                PROJECT / "output/final/2026-07-26_QN_202102_2_GeorefXYZ_v2.tif",
                PROJECT
                / "output/point/2026-07-28_QN_202102_2_BuoyPoints_v22_v11_moderate_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_2_BuoyLines_v20_v11_moderate_coherent.gpkg",
            ),
            run_one(
                module,
                "QN_202102_3",
                PROJECT / "output/final/2026-07-27_QN_202102_3_GeorefXYZ_v2.tif",
                PROJECT
                / "output/point/2026-07-28_QN_202102_3_BuoyPoints_v10_v11_moderate_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_3_BuoyLines_v7_v11_moderate_coherent.gpkg",
            ),
        ]
        report = {
            "algorithm": str(ALGORITHM),
            "algorithm_sha256": _sha256(ALGORITHM),
            "status": STATUS,
            "purpose": (
                "Diagnostic lower-threshold pass. Do not publish directly; "
                "accept additions only through structural consensus."
            ),
            "runs": runs,
        }
        output_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
    finally:
        application.exitQgis()


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-json", required=True)
    return parser.parse_args()


if __name__ == "__main__":
    main(parse_args())
