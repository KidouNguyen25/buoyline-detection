# BuoyLine Detection — QGIS

A QGIS Processing algorithm for detecting buoy points and buoy-row lines from georeferenced raster imagery.

## Project layout

- `scripts/processing/`: production detector and its bundled legacy helpers.
- `scripts/qa/`: geometry, topology, output and geospatial-alignment checks.
- `scripts/experiments/`: reproducible experiments and sample runners.
- `installer/`: payload builder, PowerShell install/uninstall scripts and Inno Setup definition.
- `installer/tests/`: installer and payload contract tests.
- `tests/`: algorithm geometry tests and integration contracts.
- `docs/`: Vietnamese installation and user guides.
- `archive/experiments/`: historical experiments retained for traceability.

## Runtime

- Windows 10/11 x64.
- QGIS 3.x or 4.x with its bundled Python, GDAL and `qgis.core`.
- NumPy and OpenCV (`cv2`) in the QGIS Python environment.
- The detector is CPU-based; it does not require an AI runtime.

The algorithm's confidence values are ranking proxies, not measured accuracy. Until independent reference labels are available, outputs must be treated as `UNVERIFIED_WITHOUT_REFERENCE_LABELS` and reviewed before operational use.

## Development checks

Run from the repository root:

```powershell
python -m pytest -q
python -m compileall -q scripts tests installer
git diff --check
```

The geometry test imports the production algorithm and its colocated legacy helper. The installer tests use temporary QGIS profile trees and Windows PowerShell; they do not modify the current user's QGIS profiles.

## Build the Windows installer

Install Inno Setup 6.7.3 or later and use Windows PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File installer/make_setup.ps1 -Python (Get-Command python).Source -InnoCompiler "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

The build first generates a payload and SHA-256 manifest, runs installer contract tests, compiles the Setup executable, and scans the result for known developer-only paths. OpenCV can be installed from PyPI by preflight when the QGIS Python environment is missing it; an offline wheelhouse is optional and is not included in this repository.

## Release status

The current algorithm has not been independently validated against a labelled reference dataset. Do not describe the detector as accuracy-certified until a documented evaluation set, metrics and acceptance thresholds are added.
