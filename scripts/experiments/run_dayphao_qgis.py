from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from qgis.core import (
    QgsApplication,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsRasterLayer,
)


def main() -> int:
    script_path = Path(sys.argv[1]).resolve()
    raster_path = Path(sys.argv[2]).resolve()
    points_path = Path(sys.argv[3]).resolve()
    lines_path = Path(sys.argv[4]).resolve()

    app = QgsApplication([], False)
    app.initQgis()
    spec = importlib.util.spec_from_file_location("dayphao_release_algorithm", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    algorithm = module.classFactory()
    algorithm.initAlgorithm()

    p = algorithm
    parameters = {
        p.INPUT: str(raster_path),
        p.INPUT_CRS: "EPSG:4326",
        p.GUIDE: None,
        p.TOP_PERCENTILE: 98.2,
        p.TILE_PERCENTILE: 97.8,
        p.MIN_BRIGHTNESS: 82.0,
        p.MIN_SCORE: 6.0,
        p.CLUSTER_DILATE: 55,
        p.ROW_TOLERANCE: 6.0,
        p.MAX_RESIDUAL: 4.0,
        p.MAX_GAP: 90.0,
        p.MIN_POINTS: 6,
        p.MIN_LENGTH: 80.0,
        p.MIN_CONFIDENCE: 0.35,
        p.WATER_MASK: True,
        p.SNAP_POINTS: False,
        p.OUTPUT_POINTS: str(points_path),
        p.OUTPUT_LINES: str(lines_path),
    }
    result = algorithm.run(parameters, QgsProcessingContext(), QgsProcessingFeedback())
    print(json.dumps(result, ensure_ascii=False, default=str))
    succeeded = result[1] if isinstance(result, (tuple, list)) and len(result) == 2 else True
    return 0 if succeeded else 2


if __name__ == "__main__":
    raise SystemExit(main())
