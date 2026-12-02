# -*- coding: utf-8 -*-
"""Keep v11 high-precision candidates but retain shorter coherent rows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qgis.core import QgsApplication

from run_v11_moderate_recall_v1 import PROJECT, STATUS, _load_algorithm, _sha256, run_one
import run_v11_moderate_recall_v1 as runner


PARAMETERS = {
    "TOP_PERCENTILE": 98.2,
    "TILE_PERCENTILE": 97.8,
    "MIN_BRIGHTNESS": 82.0,
    "MIN_SCORE": 6.0,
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


def main(args):
    output_json = Path(args.output_json).resolve()
    if output_json.exists():
        raise FileExistsError(f"Refusing to overwrite: {output_json}")
    output_json.parent.mkdir(parents=True, exist_ok=True)
    runner.PARAMETERS = PARAMETERS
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
                / "output/point/2026-07-28_QN_202102_2_BuoyPoints_v23_v11_short_rows_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_2_BuoyLines_v21_v11_short_rows_coherent.gpkg",
            ),
            run_one(
                module,
                "QN_202102_3",
                PROJECT / "output/final/2026-07-27_QN_202102_3_GeorefXYZ_v2.tif",
                PROJECT
                / "output/point/2026-07-28_QN_202102_3_BuoyPoints_v11_v11_short_rows_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_3_BuoyLines_v8_v11_short_rows_coherent.gpkg",
            ),
        ]
        report = {
            "algorithm_sha256": _sha256(
                PROJECT / "scripts/processing/buoy_line_detector_v11.py"
            ),
            "status": STATUS,
            "purpose": (
                "Ablation: preserve v11 candidate thresholds and only retain "
                "shorter rows with at least four points and 60 px length."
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
