#!/usr/bin/env python3
"""
scripts/verify_geospatial_alignment.py

Automated verification script for validating geospatial alignment, CRS matching,
affine coordinate transformations, and spatial overlap of buoy detection vector outputs
against input GeoTIFF rasters.

Follows the 5-phase modular architecture designed in:
.agents/teamwork_preview_explorer_m1_gen2_3/analysis.md
"""

import sys
import os
import argparse
import json
import math
from typing import Tuple, Dict, Any, List, Optional
import numpy as np

# Primary GIS Stack Imports
try:
    import rasterio
    from rasterio.transform import Affine
    import geopandas as gpd
    from shapely.geometry import Point, LineString
    from pyproj import CRS
    HAVE_PRIMARY_GIS = True
except ImportError:
    HAVE_PRIMARY_GIS = False

# Fallback OSGeo Imports
try:
    from osgeo import gdal, ogr, osr
    HAVE_OSGEO = True
except ImportError:
    HAVE_OSGEO = False

if not HAVE_PRIMARY_GIS and not HAVE_OSGEO:
    sys.stderr.write("ERROR: Neither primary GIS stack (rasterio, geopandas, pyproj) nor OSGeo (gdal, ogr, osr) is available.\n")
    sys.exit(1)


def verify_crs(
    raster_crs_input: Any,
    points_crs_input: Any,
    lines_crs_input: Any,
    expected_crs_str: Optional[str] = None
) -> Tuple[bool, Dict[str, Any]]:
    """
    Phase 1: Verify CRS Equivalence between input GeoTIFF and output GeoPackages.
    """
    if HAVE_PRIMARY_GIS:
        def _parse_crs(crs_in):
            if crs_in is None:
                return None
            try:
                return CRS.from_user_input(crs_in)
            except Exception:
                return None

        r_crs = _parse_crs(raster_crs_input)
        p_crs = _parse_crs(points_crs_input)
        l_crs = _parse_crs(lines_crs_input)

        r_str = r_crs.to_string() if r_crs else "Unknown"
        p_str = p_crs.to_string() if p_crs else "Unknown"
        l_str = l_crs.to_string() if l_crs else "Unknown"

        r_epsg = r_crs.to_epsg() if r_crs else None
        p_epsg = p_crs.to_epsg() if p_crs else None
        l_epsg = l_crs.to_epsg() if l_crs else None

        crs_pts_match = (r_crs is not None and p_crs is not None) and (
            (r_crs == p_crs) or (r_epsg is not None and r_epsg == p_epsg) or (r_crs.equals(p_crs))
        )
        crs_lines_match = (r_crs is not None and l_crs is not None) and (
            (r_crs == l_crs) or (r_epsg is not None and r_epsg == l_epsg) or (r_crs.equals(l_crs))
        )
        
        expected_match = True
        if expected_crs_str:
            exp_crs = _parse_crs(expected_crs_str)
            if exp_crs is None:
                expected_match = False
            else:
                exp_epsg = exp_crs.to_epsg()
                expected_match = (
                    (r_crs is not None and ((r_crs == exp_crs) or (r_epsg is not None and r_epsg == exp_epsg) or r_crs.equals(exp_crs))) and
                    (p_crs is not None and ((p_crs == exp_crs) or (p_epsg is not None and p_epsg == exp_epsg) or p_crs.equals(exp_crs))) and
                    (l_crs is not None and ((l_crs == exp_crs) or (l_epsg is not None and l_epsg == exp_epsg) or l_crs.equals(exp_crs)))
                )

        passed = crs_pts_match and crs_lines_match and expected_match
    else:
        # Fallback to string / OSGeo comparison
        def _get_srs_str(crs_in):
            if crs_in is None:
                return None
            s = str(crs_in).strip()
            return s if s and s != "Unknown" and s != "None" else None

        r_str = _get_srs_str(raster_crs_input)
        p_str = _get_srs_str(points_crs_input)
        l_str = _get_srs_str(lines_crs_input)

        if r_str is None or p_str is None or l_str is None:
            crs_pts_match = False
            crs_lines_match = False
        else:
            crs_pts_match = (r_str == p_str)
            crs_lines_match = (r_str == l_str)

        if expected_crs_str:
            exp_s = _get_srs_str(expected_crs_str)
            expected_match = (r_str is not None and exp_s is not None and r_str == exp_s and p_str == exp_s and l_str == exp_s)
        else:
            expected_match = True

        passed = crs_pts_match and crs_lines_match and expected_match
        r_str = r_str or "Unknown"
        p_str = p_str or "Unknown"
        l_str = l_str or "Unknown"

    details = {
        "raster_crs": r_str,
        "points_crs": p_str,
        "lines_crs": l_str,
        "points_crs_match": crs_pts_match,
        "lines_crs_match": crs_lines_match,
        "expected_crs": expected_crs_str,
        "expected_crs_match": expected_match,
        "passed": passed
    }
    return passed, details


def verify_bounding_box(
    ras_bounds: Tuple[float, float, float, float],
    pts_bounds: Tuple[float, float, float, float],
    lines_bounds: Tuple[float, float, float, float],
    tol_map: float = 1.0e-5,
    pts_gdf: Any = None,
    lines_gdf: Any = None
) -> Tuple[bool, Dict[str, Any]]:
    """
    Phase 2: Verify Bounding Box Containment (R1.2) and Non-Degeneracy (R1.3).
    Bounds format: (xmin, ymin, xmax, ymax)
    """
    r_xmin, r_ymin, r_xmax, r_ymax = ras_bounds
    p_xmin, p_ymin, p_xmax, p_ymax = pts_bounds
    l_xmin, l_ymin, l_xmax, l_ymax = lines_bounds

    pts_non_empty = (p_xmax >= p_xmin) and (p_ymax >= p_ymin) and (len(pts_gdf) > 0 if pts_gdf is not None else True)
    lines_non_empty = (l_xmax >= l_xmin) and (l_ymax >= l_ymin) and (len(lines_gdf) > 0 if lines_gdf is not None else True)

    pts_contained = (
        (p_xmin >= r_xmin - tol_map) and
        (p_ymin >= r_ymin - tol_map) and
        (p_xmax <= r_xmax + tol_map) and
        (p_ymax <= r_ymax + tol_map)
    )

    lines_contained = (
        (l_xmin >= r_xmin - tol_map) and
        (l_ymin >= r_ymin - tol_map) and
        (l_xmax <= r_xmax + tol_map) and
        (l_ymax <= r_ymax + tol_map)
    )

    passed = pts_non_empty and lines_non_empty and pts_contained and lines_contained

    details = {
        "raster_bounds": list(ras_bounds),
        "points_bounds": list(pts_bounds),
        "lines_bounds": list(lines_bounds),
        "points_non_empty": pts_non_empty,
        "lines_non_empty": lines_non_empty,
        "points_contained": pts_contained,
        "lines_contained": lines_contained,
        "tolerance_map": tol_map,
        "passed": passed
    }
    return passed, details


def verify_affine_transform(
    gdf_points: Any,
    geotransform: Tuple[float, ...],
    ras_shape: Tuple[int, int],
    tol_map: float = 1.0e-8,
    tol_px: float = 0.1,
    pixel_coordinate_source: str = "auto",
) -> Tuple[bool, Dict[str, Any]]:
    """
    Phase 3: Forward (R2.1) & Inverse (R2.2) Affine Transformation Verification.
    geotransform: (gt0, gt1, gt2, gt3, gt4, gt5)
    ras_shape: (width, height)
    """
    gt0, gt1, gt2, gt3, gt4, gt5 = geotransform
    ras_w, ras_h = ras_shape

    det = gt1 * gt5 - gt2 * gt4
    if abs(det) <= 1.0e-20:
        return False, {"error": "Degenerate GeoTransform matrix with zero determinant", "passed": False}

    has_snap = ('snap_x_px' in gdf_points.columns) if hasattr(gdf_points, 'columns') else False
    has_raw = ('raw_x_px' in gdf_points.columns) if hasattr(gdf_points, 'columns') else False
    if not has_snap and not has_raw:
        sys.stderr.write("WARNING: Neither 'snap_x_px' nor 'raw_x_px' pixel coordinate columns found in points dataset.\n")

    max_fwd_err = 0.0
    out_of_bounds_cnt = 0
    total_evaluated = 0

    for idx, row in gdf_points.iterrows():
        # Get pixel coordinates stored in attributes
        px = None
        py = None
        use_snap = pixel_coordinate_source in ("auto", "snap")
        use_raw = pixel_coordinate_source in ("auto", "raw")
        if use_snap and 'snap_x_px' in row and row['snap_x_px'] is not None and not math.isnan(row['snap_x_px']):
            px = float(row['snap_x_px'])
            py = float(row['snap_y_px'])
        elif use_raw and 'raw_x_px' in row and row['raw_x_px'] is not None and not math.isnan(row['raw_x_px']):
            px = float(row['raw_x_px'])
            py = float(row['raw_y_px'])

        if px is None or py is None:
            continue

        total_evaluated += 1

        # Forward GDAL affine transform with +0.5 pixel center offset
        calc_x = gt0 + (px + 0.5) * gt1 + (py + 0.5) * gt2
        calc_y = gt3 + (px + 0.5) * gt4 + (py + 0.5) * gt5

        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        geom_x, geom_y = geom.x, geom.y

        fwd_err = math.hypot(calc_x - geom_x, calc_y - geom_y)
        if fwd_err > max_fwd_err:
            max_fwd_err = fwd_err

        # Inverse affine transform: map coordinates -> pixel center coordinates
        dx = geom_x - gt0
        dy = geom_y - gt3
        inv_px_center = (gt5 * dx - gt2 * dy) / det
        inv_py_center = (-gt4 * dx + gt1 * dy) / det
        inv_px = inv_px_center - 0.5
        inv_py = inv_py_center - 0.5

        if not (0 - tol_px <= inv_px <= (ras_w - 1) + tol_px and 0 - tol_px <= inv_py <= (ras_h - 1) + tol_px):
            out_of_bounds_cnt += 1

    passed = (total_evaluated > 0) and (max_fwd_err <= tol_map) and (out_of_bounds_cnt == 0)

    details = {
        "evaluated_features": total_evaluated,
        "max_forward_error_map_units": max_fwd_err,
        "out_of_bounds_pixel_features": out_of_bounds_cnt,
        "tolerance_map": tol_map,
        "tolerance_px": tol_px,
        "pixel_coordinate_source": pixel_coordinate_source,
        "passed": passed
    }
    return passed, details


def verify_spatial_overlap(
    raster_path: str,
    gdf_points: Any,
    min_brightness: float = 50.0,
    min_pct: float = 95.0
) -> Tuple[bool, Dict[str, Any]]:
    """
    Phase 4: Raster Feature Sampling & Spatial Overlap Verification (R2.3).
    Evaluates whether point features overlap bright buoy pixels (brightness >= min_brightness).
    """
    if HAVE_PRIMARY_GIS:
        with rasterio.open(raster_path) as src:
            coords = []
            for geom in gdf_points.geometry:
                if geom is None or geom.is_empty:
                    continue
                coords.append((geom.x, geom.y))

            if not coords:
                return False, {
                    "sampled_points": 0,
                    "min_brightness_threshold": min_brightness,
                    "mean_sampled_brightness": 0.0,
                    "overlap_percentage": 0.0,
                    "required_percentage": min_pct,
                    "passed": False
                }

            samples = np.array(list(src.sample(coords)))
            
            if samples.shape[1] >= 3:
                # RGB weighting for luminance / brightness
                brightness = 0.299 * samples[:, 0] + 0.587 * samples[:, 1] + 0.114 * samples[:, 2]
            else:
                brightness = samples[:, 0].astype(float)
            
            overlap_count = int((brightness >= min_brightness).sum())
            total_count = len(brightness)
            overlap_pct = float((overlap_count / total_count * 100.0)) if total_count > 0 else 0.0
            mean_brightness = float(np.mean(brightness)) if total_count > 0 else 0.0
    else:
        # Fallback GDAL array indexing
        ds = gdal.Open(raster_path, gdal.GA_ReadOnly)
        gt = ds.GetGeoTransform()
        det = gt[1] * gt[5] - gt[2] * gt[4]
        band1 = ds.GetRasterBand(1).ReadAsArray()
        has_rgb = ds.RasterCount >= 3
        if has_rgb:
            band2 = ds.GetRasterBand(2).ReadAsArray()
            band3 = ds.GetRasterBand(3).ReadAsArray()

        brightness_list = []
        for geom in gdf_points.geometry:
            if geom is None or geom.is_empty:
                continue
            dx = geom.x - gt[0]
            dy = geom.y - gt[3]
            px_c = (gt[5] * dx - gt[2] * dy) / det
            py_c = (-gt[4] * dx + gt[1] * dy) / det
            col = int(math.floor(px_c))
            row = int(math.floor(py_c))
            
            row = max(0, min(band1.shape[0] - 1, row))
            col = max(0, min(band1.shape[1] - 1, col))
            
            if has_rgb:
                b = 0.299 * band1[row, col] + 0.587 * band2[row, col] + 0.114 * band3[row, col]
            else:
                b = float(band1[row, col])
            brightness_list.append(b)

        brightness = np.array(brightness_list) if brightness_list else np.array([])
        overlap_count = int((brightness >= min_brightness).sum()) if len(brightness) > 0 else 0
        total_count = len(brightness)
        overlap_pct = float((overlap_count / total_count * 100.0)) if total_count > 0 else 0.0
        mean_brightness = float(np.mean(brightness)) if total_count > 0 else 0.0

    passed = (total_count > 0) and (overlap_pct >= min_pct)

    details = {
        "sampled_points": total_count,
        "min_brightness_threshold": min_brightness,
        "mean_sampled_brightness": mean_brightness,
        "overlap_percentage": overlap_pct,
        "required_percentage": min_pct,
        "passed": passed
    }
    return passed, details


def main():
    parser = argparse.ArgumentParser(
        description="Automated Geospatial Alignment Verification for Buoy Line Detection"
    )
    parser.add_argument("--raster", required=True, help="Input GeoTIFF raster path")
    parser.add_argument("--points", required=True, help="Output points GeoPackage path")
    parser.add_argument("--lines", required=True, help="Output lines GeoPackage path")
    parser.add_argument("--expected-crs", default=None, help="Expected CRS authority string (e.g. EPSG:4326)")
    parser.add_argument("--tolerance-map", type=float, default=1.0e-5, help="Map coordinate tolerance")
    parser.add_argument("--tolerance-px", type=float, default=0.1, help="Pixel coordinate tolerance")
    parser.add_argument(
        "--pixel-coordinate-source",
        choices=("auto", "raw", "snap"),
        default="auto",
        help="Pixel attributes expected to match point geometry; use raw for v11 unsnapped centres.",
    )
    parser.add_argument("--min-overlap-pct", type=float, default=95.0, help="Minimum required bright pixel overlap %%")
    parser.add_argument("--min-brightness", type=float, default=50.0, help="Minimum pixel brightness score")
    parser.add_argument("--output-json", default=None, help="Path to write output JSON report")

    args = parser.parse_args()

    if not os.path.exists(args.raster):
        sys.stderr.write(f"ERROR: Raster file not found: {args.raster}\n")
        sys.exit(1)
    if not os.path.exists(args.points):
        sys.stderr.write(f"ERROR: Points file not found: {args.points}\n")
        sys.exit(1)
    if not os.path.exists(args.lines):
        sys.stderr.write(f"ERROR: Lines file not found: {args.lines}\n")
        sys.exit(1)

    print("==========================================================================")
    print("        GEOSPATIAL ALIGNMENT & PROJECTION VERIFICATION SUITE              ")
    print("==========================================================================")
    print(f"Raster File : {args.raster}")
    print(f"Points File : {args.points}")
    print(f"Lines File  : {args.lines}")
    print("--------------------------------------------------------------------------")

    # Read Datasets
    if HAVE_PRIMARY_GIS:
        with rasterio.open(args.raster) as src:
            raster_crs = src.crs
            ras_bounds = (src.bounds.left, src.bounds.bottom, src.bounds.right, src.bounds.top)
            geotransform = src.transform.to_gdal()
            ras_shape = (src.width, src.height)

        gdf_pts = gpd.read_file(args.points)
        gdf_lines = gpd.read_file(args.lines)

        pts_crs = gdf_pts.crs
        lines_crs = gdf_lines.crs

        p_b = gdf_pts.total_bounds
        l_b = gdf_lines.total_bounds
        pts_bounds = (float(p_b[0]), float(p_b[1]), float(p_b[2]), float(p_b[3]))
        lines_bounds = (float(l_b[0]), float(l_b[1]), float(l_b[2]), float(l_b[3]))
    else:
        ds = gdal.Open(args.raster, gdal.GA_ReadOnly)
        raster_crs = ds.GetProjection()
        gt = ds.GetGeoTransform()
        geotransform = tuple(gt)
        ras_shape = (ds.RasterXSize, ds.RasterYSize)
        
        # Calculate raster bounds from corners
        w, h = ds.RasterXSize, ds.RasterYSize
        c_ul = (gt[0], gt[3])
        c_ur = (gt[0] + w * gt[1], gt[3] + w * gt[4])
        c_ll = (gt[0] + h * gt[2], gt[3] + h * gt[5])
        c_lr = (gt[0] + w * gt[1] + h * gt[2], gt[3] + w * gt[4] + h * gt[5])
        xs = [c_ul[0], c_ur[0], c_ll[0], c_lr[0]]
        ys = [c_ul[1], c_ur[1], c_ll[1], c_lr[1]]
        ras_bounds = (min(xs), min(ys), max(xs), max(ys))

        # Use ogr for vectors
        pts_ds = ogr.Open(args.points)
        pts_layer = pts_ds.GetLayer(0)
        pts_crs = pts_layer.GetSpatialRef().ExportToWkt()
        pts_ext = pts_layer.GetExtent() # (xmin, xmax, ymin, ymax)
        pts_bounds = (pts_ext[0], pts_ext[2], pts_ext[1], pts_ext[3])

        lines_ds = ogr.Open(args.lines)
        lines_layer = lines_ds.GetLayer(0)
        lines_crs = lines_layer.GetSpatialRef().ExportToWkt()
        lines_ext = lines_layer.GetExtent()
        lines_bounds = (lines_ext[0], lines_ext[2], lines_ext[1], lines_ext[3])

        # Convert OGR to mock pandas/geopandas dataframe for phase 3/4
        import pandas as pd
        records = []
        for feat in pts_layer:
            geom = feat.GetGeometryRef()
            records.append({
                'snap_x_px': feat.GetField('snap_x_px') if feat.GetFieldIndex('snap_x_px') >= 0 else None,
                'snap_y_px': feat.GetField('snap_y_px') if feat.GetFieldIndex('snap_y_px') >= 0 else None,
                'raw_x_px': feat.GetField('raw_x_px') if feat.GetFieldIndex('raw_x_px') >= 0 else None,
                'raw_y_px': feat.GetField('raw_y_px') if feat.GetFieldIndex('raw_y_px') >= 0 else None,
                'geometry': Point(geom.GetX(), geom.GetY())
            })
        gdf_pts = pd.DataFrame(records)
        gdf_lines = None

    # Phase 1: CRS Equivalence Verification
    crs_passed, crs_details = verify_crs(raster_crs, pts_crs, lines_crs, args.expected_crs)
    print(f"Phase 1: CRS Verification             => {'[PASS]' if crs_passed else '[FAIL]'}")
    print(f"  Raster CRS : {crs_details['raster_crs']}")
    print(f"  Points CRS : {crs_details['points_crs']}")
    print(f"  Lines CRS  : {crs_details['lines_crs']}")

    # Phase 2: Bounding Box Containment Verification
    bbox_passed, bbox_details = verify_bounding_box(ras_bounds, pts_bounds, lines_bounds, args.tolerance_map, pts_gdf=gdf_pts, lines_gdf=gdf_lines)
    print(f"Phase 2: Bounding Box Containment     => {'[PASS]' if bbox_passed else '[FAIL]'}")
    print(f"  Raster Bounds : {bbox_details['raster_bounds']}")
    print(f"  Points Bounds : {bbox_details['points_bounds']}")
    print(f"  Lines Bounds  : {bbox_details['lines_bounds']}")

    # Phase 3: Forward & Inverse Affine Transformation Verification
    affine_passed, affine_details = verify_affine_transform(
        gdf_pts,
        geotransform,
        ras_shape,
        args.tolerance_map,
        args.tolerance_px,
        args.pixel_coordinate_source,
    )
    print(f"Phase 3: Affine Transform Accuracy    => {'[PASS]' if affine_passed else '[FAIL]'}")
    print(f"  Features Evaluated : {affine_details['evaluated_features']}")
    print(f"  Max Forward Error  : {affine_details['max_forward_error_map_units']:.4e} map units")
    print(f"  Out of Bounds Pts  : {affine_details['out_of_bounds_pixel_features']}")

    # Phase 4: Raster Feature Sampling & Spatial Overlap Verification
    overlap_passed, overlap_details = verify_spatial_overlap(
        args.raster, gdf_pts, args.min_brightness, args.min_overlap_pct
    )
    print(f"Phase 4: Raster Brightness Overlap    => {'[PASS]' if overlap_passed else '[FAIL]'}")
    print(f"  Sampled Points     : {overlap_details['sampled_points']}")
    print(f"  Mean Brightness    : {overlap_details['mean_sampled_brightness']:.2f}")
    print(f"  Overlap Percentage : {overlap_details['overlap_percentage']:.2f}% (Min required: {args.min_overlap_pct}%)")

    overall_passed = crs_passed and bbox_passed and affine_passed and overlap_passed

    print("--------------------------------------------------------------------------")
    print(f"OVERALL VERIFICATION RESULT: {'>>> PASS <<<' if overall_passed else '>>> FAIL <<<'}")
    print("==========================================================================")

    report_data = {
        "inputs": {
            "raster": args.raster,
            "points": args.points,
            "lines": args.lines,
            "expected_crs": args.expected_crs
        },
        "phase1_crs": crs_details,
        "phase2_bbox": bbox_details,
        "phase3_affine": affine_details,
        "phase4_overlap": overlap_details,
        "overall_passed": overall_passed
    }

    if args.output_json:
        with open(args.output_json, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2)
        print(f"Saved verification JSON report to: {args.output_json}")

    sys.exit(0 if overall_passed else 1)


if __name__ == "__main__":
    main()
