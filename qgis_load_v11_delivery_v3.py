# -*- coding: utf-8 -*-
"""Load the selected residual-hybrid delivery into the open QGIS project.

This wrapper advances only the image-2 selected sources from the v2 loader.
It changes live QGIS state but never saves the project.
"""

from pathlib import Path


BASE_LOADER = Path(
    r"D:\01_Projects\GIS_QGIS\BuoyLineDetection"
    r"\scripts\qgis_load_v11_delivery_v2.py"
)

source = BASE_LOADER.read_text(encoding="utf-8")
replacements = {
    "Buoy Detection v11 short rows - 2026-07-28": (
        "Buoy Detection v11 residual hybrid - 2026-07-28"
    ),
    r"2026-07-28_QN_202102_2_BuoyPoints_v23_v11_short_rows_centered.gpkg": (
        r"2026-07-28_QN_202102_2_BuoyPoints_v24_v11_residual_hybrid_centered.gpkg"
    ),
    r"2026-07-28_QN_202102_2_BuoyLines_v21_v11_short_rows_coherent.gpkg": (
        r"2026-07-28_QN_202102_2_BuoyLines_v22_v11_residual_hybrid_coherent.gpkg"
    ),
    "V11_SHORT_ROWS_QGIS_LOAD_OK": "V11_RESIDUAL_HYBRID_QGIS_LOAD_OK",
}
for old, new in replacements.items():
    if old not in source:
        raise RuntimeError(f"Loader token not found: {old}")
    source = source.replace(old, new)

exec(compile(source, str(BASE_LOADER), "exec"), globals(), globals())
