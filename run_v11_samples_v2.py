# -*- coding: utf-8 -*-
"""Run the revised broad-coherence v11 build on both sample rasters."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qgis.core import QgsApplication

from run_v11_samples_v1 import (
    ALGORITHM,
    PROJECT,
    STATUS,
    _load_algorithm,
    _sha256,
    run_one,
)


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
                / "output/point/2026-07-28_QN_202102_2_BuoyPoints_v21_v11_broad_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_2_BuoyLines_v19_v11_broad_coherent.gpkg",
            ),
            run_one(
                module,
                "QN_202102_3",
                PROJECT / "output/final/2026-07-27_QN_202102_3_GeorefXYZ_v2.tif",
                PROJECT
                / "output/point/2026-07-28_QN_202102_3_BuoyPoints_v7_v11_broad_centered.gpkg",
                PROJECT
                / "output/line/2026-07-28_QN_202102_3_BuoyLines_v5_v11_broad_coherent.gpkg",
            ),
        ]
        report = {
            "algorithm": str(ALGORITHM),
            "algorithm_sha256": _sha256(ALGORITHM),
            "status": STATUS,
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
