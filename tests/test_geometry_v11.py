# -*- coding: utf-8 -*-

import importlib.util
import math
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest


try:
    import qgis  # noqa: F401
except ImportError:
    pytest.skip("QGIS Python runtime is not installed in this environment.", allow_module_level=True)


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "processing"
    / "buoy_line_detector_v11.py"
)
SPEC = importlib.util.spec_from_file_location("buoy_line_detector_v11_test", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class TestV11Geometry(unittest.TestCase):
    def test_bright_centroid_moves_toward_object_centre(self):
        gray = np.full((31, 31), 35, dtype=np.uint8)
        cv2.circle(gray, (17, 14), 2, 190, -1)
        response = cv2.subtract(gray, cv2.GaussianBlur(gray, (0, 0), 2.0))
        x, y, shift, confidence = MODULE._refine_bright_center(
            gray,
            response,
            x=15.0,
            y=15.0,
            np=np,
            cv2=cv2,
            radius=4,
            max_shift_px=3.0,
        )
        before = math.hypot(15.0 - 17.0, 15.0 - 14.0)
        after = math.hypot(x - 17.0, y - 14.0)
        self.assertLess(after, before)
        self.assertLessEqual(shift, 3.0)
        self.assertGreater(confidence, 0.0)

    def test_angle_refinement_prefers_coherent_true_rows(self):
        angle = math.radians(146.1)
        ux, uy = math.cos(angle), math.sin(angle)
        nx, ny = -uy, ux
        points = []
        line_id = 1
        for row in range(7):
            across = row * 18.0
            for index in range(55):
                along = index * 11.0
                jitter = ((index * 7 + row * 3) % 5 - 2) * 0.08
                points.append(
                    SimpleNamespace(
                        x=300.0 + along * ux + (across + jitter) * nx,
                        y=400.0 + along * uy + (across + jitter) * ny,
                        line_id=line_id,
                    )
                )
            line_id += 1
        refined, support, tracks = MODULE._coherence_refine_image_angle(
            points,
            image_angle_deg=147.75,
            row_tolerance_px=6.0,
            max_gap_px=90.0,
            min_points=6,
            min_length_px=80.0,
            search_degrees=2.5,
            step_degrees=0.05,
        )
        delta = abs(((refined - 146.1 + 90.0) % 180.0) - 90.0)
        self.assertLessEqual(delta, 0.25)
        self.assertGreaterEqual(support, 0.97)
        self.assertEqual(tracks, 7)

    def test_default_points_are_not_snapped(self):
        algorithm = MODULE.BuoyLineDetectorV11()
        algorithm.initAlgorithm()
        definition = algorithm.parameterDefinition(algorithm.SNAP_POINTS)
        self.assertIsNotNone(definition)
        self.assertFalse(bool(definition.defaultValue()))

    def test_broad_coherence_recovers_long_row_family(self):
        true_angle = 146.1
        angle = math.radians(true_angle)
        ux, uy = math.cos(angle), math.sin(angle)
        nx, ny = -uy, ux
        points = []
        for row in range(10):
            for index in range(48):
                points.append(
                    SimpleNamespace(
                        x=500.0 + index * 12.0 * ux + row * 17.0 * nx,
                        y=500.0 + index * 12.0 * uy + row * 17.0 * ny,
                        line_id=row + 1,
                    )
                )
        refined, support, tracks = MODULE._broad_coherence_angle(
            points,
            anchor_angle_deg=150.0,
            row_tolerance_px=6.0,
            max_gap_px=90.0,
            min_points=6,
            min_length_px=80.0,
        )
        delta = abs(((refined - true_angle + 90.0) % 180.0) - 90.0)
        self.assertLessEqual(delta, 0.20)
        self.assertGreaterEqual(support, 0.95)
        self.assertEqual(tracks, 10)


if __name__ == "__main__":
    unittest.main()
