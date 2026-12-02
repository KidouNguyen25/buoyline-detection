# -*- coding: utf-8 -*-
"""QGIS buoy/line detector v11.

V11 deliberately builds on the high-precision v8 branch:

* point geometry defaults to the local bright-object centre, not the fitted
  straight line;
* engine candidate centres receive a conservative <=3 px local centroid
  refinement before row fitting;
* local angle refinement uses a 97% support plateau and row coherence, which
  avoids the maximum-support lattice alias seen in image 2 cluster 1.

Line geometry remains straight, parallel per cluster, and crossing-filtered.
Confidence values are ranking proxies.  Without independent reference labels
the output status remains UNVERIFIED_WITHOUT_REFERENCE_LABELS.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import math
import sys
from pathlib import Path
from typing import Sequence, Tuple


VALIDATION_STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"
_BASE_CACHE = None


def _base_path() -> Path:
    """Nap helper v8 di kem goi; khong bao gio do tim tren may phat trien."""
    local = Path(__file__).resolve().parent / "_dayphao_v11_private" / "buoy_line_detector_v8.py.txt"
    if local.is_file():
        return local
    raise ImportError(
        "Thiếu helper nội bộ buoy_line_detector_v8.py.txt. "
        "Hãy cài lại bằng bộ cài Dây phao QGIS."
    )


def _load_base():
    global _BASE_CACHE
    if _BASE_CACHE is not None:
        return _BASE_CACHE
    module_name = "buoy_line_detector_v8_base_for_v11"
    loader = importlib.machinery.SourceFileLoader(module_name, str(_base_path()))
    spec = importlib.util.spec_from_loader(module_name, loader)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load v8 base: {_base_path()}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    _BASE_CACHE = module
    return module


v8 = _load_base()


def _refine_bright_center(
    gray,
    response,
    x: float,
    y: float,
    np,
    cv2,
    radius: int = 4,
    max_shift_px: float = 3.0,
) -> Tuple[float, float, float, float]:
    """Return conservative local bright-centroid x/y, shift, confidence."""
    height, width = gray.shape
    xi = int(np.clip(round(float(x)), 0, width - 1))
    yi = int(np.clip(round(float(y)), 0, height - 1))
    x0 = max(0, xi - int(radius))
    x1 = min(width, xi + int(radius) + 1)
    y0 = max(0, yi - int(radius))
    y1 = min(height, yi + int(radius) + 1)
    gray_patch = gray[y0:y1, x0:x1].astype(np.float32)
    response_patch = response[y0:y1, x0:x1].astype(np.float32)
    if gray_patch.size == 0:
        return float(x), float(y), 0.0, 0.0

    gray_background = float(np.percentile(gray_patch, 25.0))
    response_background = float(np.percentile(response_patch, 25.0))
    gray_signal = np.maximum(gray_patch - gray_background, 0.0)
    response_signal = np.maximum(response_patch - response_background, 0.0)
    gray_norm = gray_signal / max(float(np.max(gray_signal)), 1.0)
    response_norm = response_signal / max(float(np.max(response_signal)), 1.0)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    distance2 = (xx.astype(np.float32) - float(x)) ** 2 + (
        yy.astype(np.float32) - float(y)
    ) ** 2
    gaussian = np.exp(
        -distance2 / max(2.0 * (float(radius) * 0.72) ** 2, 1.0)
    )
    combined = (0.68 * response_norm + 0.32 * gray_norm) * gaussian
    peak_index = np.unravel_index(int(np.argmax(combined)), combined.shape)
    peak_value = float(combined[peak_index])
    if peak_value <= 1.0e-6:
        return float(x), float(y), 0.0, 0.0

    component_mask = (
        (combined >= peak_value * 0.38)
        & (gray_signal >= max(2.0, float(np.max(gray_signal)) * 0.16))
    ).astype(np.uint8)
    count, labels = cv2.connectedComponents(component_mask, 8)
    peak_label = int(labels[peak_index])
    if count <= 1 or peak_label <= 0:
        selected = np.zeros(component_mask.shape, dtype=bool)
        selected[peak_index] = True
    else:
        selected = labels == peak_label
    area = int(np.count_nonzero(selected))
    if area > max(36, (2 * int(radius) + 1) ** 2 // 2):
        selected = combined >= peak_value * 0.62
        area = int(np.count_nonzero(selected))

    weights = (
        combined
        * (0.35 + 0.65 * gray_norm)
        * selected.astype(np.float32)
    )
    weight_sum = float(np.sum(weights))
    if weight_sum <= 1.0e-9:
        refined_x = float(xx[peak_index])
        refined_y = float(yy[peak_index])
    else:
        refined_x = float(np.sum(xx * weights) / weight_sum)
        refined_y = float(np.sum(yy * weights) / weight_sum)

    dx = refined_x - float(x)
    dy = refined_y - float(y)
    shift = math.hypot(dx, dy)
    if shift > float(max_shift_px) and shift > 0.0:
        scale = float(max_shift_px) / shift
        refined_x = float(x) + dx * scale
        refined_y = float(y) + dy * scale
        shift = float(max_shift_px)
    refined_x = float(np.clip(refined_x, 0.0, width - 1.0))
    refined_y = float(np.clip(refined_y, 0.0, height - 1.0))
    contrast = max(
        float(np.max(response_signal)) / 64.0,
        float(np.max(gray_signal)) / 96.0,
    )
    confidence = min(1.0, contrast) * min(1.0, area / 3.0)
    return refined_x, refined_y, float(shift), float(confidence)


def _refine_result_centers(result, engine):
    """Mutate linked engine points to their conservative bright centroids."""
    cv2, np = engine._can_thu_vien()
    image_data = engine._doc_anh_bgr(result.input_path, cv2, np)
    bgr = image_data.bgr
    gray, _value, response = engine._score_anh(bgr, cv2, np)
    x_offset = float(getattr(image_data, "x_offset", 0))
    y_offset = float(getattr(image_data, "y_offset", 0))
    shifts = []
    for point in result.points:
        local_x = float(point.x) - x_offset
        local_y = float(point.y) - y_offset
        refined_x, refined_y, shift, confidence = _refine_bright_center(
            gray,
            response,
            local_x,
            local_y,
            np=np,
            cv2=cv2,
            radius=4,
            max_shift_px=3.0,
        )
        point.engine_x = float(point.x)
        point.engine_y = float(point.y)
        point.x = float(refined_x + x_offset)
        point.y = float(refined_y + y_offset)
        point.center_shift_px = float(shift)
        point.center_confidence = float(confidence)
        shifts.append(float(shift))
    result.center_refine_count = len(shifts)
    result.center_refine_mean_shift_px = (
        sum(shifts) / max(len(shifts), 1)
    )
    return result


class _CenterRefiningEngine:
    def __init__(self, engine):
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._engine, name)

    def nhan_dien_day_phao(self, config, progress=None):
        result = self._engine.nhan_dien_day_phao(config, progress)
        if progress is not None:
            progress(100, "Refining buoy candidates to local bright centres (v11)")
        return _refine_result_centers(result, self._engine)


def _coherence_refine_image_angle(
    points: Sequence[object],
    image_angle_deg: float,
    row_tolerance_px: float,
    max_gap_px: float,
    min_points: int,
    min_length_px: float,
    search_degrees: float = 2.5,
    step_degrees: float = 0.05,
):
    """Refine angle using row coherence inside a 97% support plateau."""
    candidates = []
    steps = max(1, int(round(2.0 * search_degrees / step_degrees)))
    for index in range(steps + 1):
        delta = -float(search_degrees) + index * float(step_degrees)
        angle = (float(image_angle_deg) + delta) % 180.0
        tracks = v8._build_parallel_tracks(
            points,
            angle_deg=angle,
            row_tolerance_px=row_tolerance_px,
            max_gap_px=max_gap_px,
            min_points=min_points,
        )
        qualified = []
        for track in tracks:
            along = [
                v8._project_xy(point.x, point.y, angle)[0]
                for point in track
            ]
            length = max(along, default=0.0) - min(along, default=0.0)
            if len(track) >= int(min_points) and length >= float(min_length_px):
                qualified.append((len(track), float(length)))
        supported = sum(item[0] for item in qualified)
        counts = [item[0] for item in qualified]
        lengths = [item[1] for item in qualified]
        candidates.append(
            {
                "angle": float(angle),
                "delta": float(delta),
                "supported": int(supported),
                "tracks": len(qualified),
                "points_p50": v8._quantile(counts, 0.50),
                "points_mean": supported / max(len(qualified), 1),
                "length_p50": v8._quantile(lengths, 0.50),
                "length_p75": v8._quantile(lengths, 0.75),
            }
        )
    maximum_support = max(
        (candidate["supported"] for candidate in candidates), default=0
    )
    eligible = [
        candidate
        for candidate in candidates
        if candidate["supported"] >= maximum_support * 0.97
    ]
    if not eligible:
        eligible = candidates
    best = max(
        eligible,
        key=lambda candidate: (
            candidate["points_p50"],
            candidate["length_p50"],
            candidate["points_mean"],
            candidate["length_p75"],
            candidate["supported"],
            -abs(candidate["delta"]),
        ),
    )
    return (
        float(best["angle"]),
        float(best["supported"] / max(len(points), 1)),
        int(best["tracks"]),
    )


def _broad_coherence_angle(
    points: Sequence[object],
    anchor_angle_deg: float,
    row_tolerance_px: float,
    max_gap_px: float,
    min_points: int,
    min_length_px: float,
):
    """Resolve a large raster/footprint disagreement without support aliasing."""

    def evaluate(angle):
        tracks = v8._build_parallel_tracks(
            points,
            angle_deg=angle,
            row_tolerance_px=row_tolerance_px,
            max_gap_px=max_gap_px,
            min_points=min_points,
        )
        qualified = []
        for track in tracks:
            along = [
                v8._project_xy(point.x, point.y, angle)[0]
                for point in track
            ]
            length = max(along, default=0.0) - min(along, default=0.0)
            if len(track) >= int(min_points) and length >= float(min_length_px):
                qualified.append((len(track), float(length)))
        supported = sum(item[0] for item in qualified)
        counts = [item[0] for item in qualified]
        lengths = [item[1] for item in qualified]
        return {
            "angle": float(angle) % 180.0,
            "supported": int(supported),
            "tracks": len(qualified),
            "points_p50": v8._quantile(counts, 0.50),
            "points_mean": supported / max(len(qualified), 1),
            "length_p50": v8._quantile(lengths, 0.50),
            "length_p75": v8._quantile(lengths, 0.75),
        }

    coarse = []
    for index in range(401):
        angle = (
            float(anchor_angle_deg) - 20.0 + index * 0.10
        ) % 180.0
        coarse.append(evaluate(angle))
    maximum_support = max(
        (candidate["supported"] for candidate in coarse), default=0
    )
    eligible = [
        candidate
        for candidate in coarse
        if candidate["supported"] >= maximum_support * 0.95
    ]
    best_coarse = max(
        eligible or coarse,
        key=lambda candidate: (
            candidate["points_p50"],
            candidate["length_p50"],
            candidate["points_mean"],
            candidate["length_p75"],
            candidate["supported"],
            -v8._angle_delta(candidate["angle"], anchor_angle_deg),
        ),
    )
    fine = [
        evaluate((best_coarse["angle"] - 0.30 + index * 0.025) % 180.0)
        for index in range(25)
    ]
    fine_maximum_support = max(
        (candidate["supported"] for candidate in fine), default=0
    )
    fine_eligible = [
        candidate
        for candidate in fine
        if candidate["supported"] >= fine_maximum_support * 0.995
    ]
    best = max(
        fine_eligible or fine,
        key=lambda candidate: (
            candidate["points_p50"],
            candidate["length_p50"],
            candidate["points_mean"],
            candidate["length_p75"],
            candidate["supported"],
            -v8._angle_delta(candidate["angle"], best_coarse["angle"]),
        ),
    )
    return (
        float(best["angle"]),
        float(best["supported"] / max(len(points), 1)),
        int(best["tracks"]),
    )


def _build_straight_lines_v11(
    result,
    guide,
    guide_cluster_id,
    raster_estimates,
    row_tolerance_px,
    max_residual_px,
    max_gap_px,
    min_points,
    min_length_px,
    min_confidence,
):
    """Apply broad coherence only to large, clearly contradictory clusters."""
    adjusted = {
        int(cluster_id): dict(estimate)
        for cluster_id, estimate in (raster_estimates or {}).items()
    }
    points_by_cluster = {}
    for point in result.points:
        cluster_id = int(getattr(point, "cluster_id", 0))
        if cluster_id > 0:
            points_by_cluster.setdefault(cluster_id, []).append(point)
    for cluster_id, points in points_by_cluster.items():
        estimate = adjusted.get(cluster_id)
        if estimate is None or len(points) < 1000:
            continue
        footprint = v8._robust_long_edge_angle(points, trim_fraction=0.02)
        raster_angle = float(
            estimate.get("angle", estimate.get("raw_angle", 0.0))
        )
        if (
            float(footprint.get("aspect_ratio", 0.0)) < 1.50
            or v8._angle_delta(raster_angle, float(footprint["angle"])) < 8.0
        ):
            continue
        broad_angle, point_support, track_count = _broad_coherence_angle(
            points,
            anchor_angle_deg=float(footprint["angle"]),
            row_tolerance_px=row_tolerance_px,
            max_gap_px=max_gap_px,
            min_points=min_points,
            min_length_px=min_length_px,
        )
        estimate["angle"] = float(broad_angle)
        estimate["point_support"] = float(point_support)
        estimate["qualified_tracks"] = int(track_count)
        estimate["refine_mode"] = "BROAD_COHERENCE_95"
    return _ORIGINAL_BUILD_STRAIGHT_LINES(
        result=result,
        guide=guide,
        guide_cluster_id=guide_cluster_id,
        raster_estimates=adjusted,
        row_tolerance_px=row_tolerance_px,
        max_residual_px=max_residual_px,
        max_gap_px=max_gap_px,
        min_points=min_points,
        min_length_px=min_length_px,
        min_confidence=min_confidence,
    )


_ORIGINAL_BUILD_STRAIGHT_LINES = v8._build_straight_lines


class BuoyLineDetectorV11(v8.BuoyLineDetectorV8):
    def name(self):
        return "buoy_line_detector_v11"

    def displayName(self):
        return "Nhận diện điểm và dây phao - tâm sáng, hàng kết dính (v11)"

    def shortHelpString(self):
        return (
            "Nhánh v11 kế thừa precision của v8. Điểm output mặc định nằm ở "
            "trọng tâm đốm sáng cục bộ (không snap lên đường); lớp line vẫn "
            "thẳng, song song theo cụm và được lọc giao cắt. Tinh chỉnh hướng "
            "dùng độ kết dính hàng trong miền giữ ít nhất 97% support để tránh "
            "hướng alias. Confidence chỉ là proxy; trạng thái đánh giá: "
            + VALIDATION_STATUS
            + "."
        )

    def createInstance(self):
        return BuoyLineDetectorV11()

    def initAlgorithm(self, config=None):
        super().initAlgorithm(config)
        snap_definition = self.parameterDefinition(self.SNAP_POINTS)
        if snap_definition is not None:
            snap_definition.setDefaultValue(False)

    def processAlgorithm(self, parameters, context, feedback):
        original_loader = v8._load_engine
        original_refiner = v8._refine_image_angle_with_points
        original_builder = v8._build_straight_lines
        engine = original_loader()
        wrapped = _CenterRefiningEngine(engine)
        v8._load_engine = lambda: wrapped
        v8._refine_image_angle_with_points = _coherence_refine_image_angle
        v8._build_straight_lines = _build_straight_lines_v11
        try:
            return super().processAlgorithm(parameters, context, feedback)
        finally:
            v8._load_engine = original_loader
            v8._refine_image_angle_with_points = original_refiner
            v8._build_straight_lines = original_builder


def classFactory():
    return BuoyLineDetectorV11()

