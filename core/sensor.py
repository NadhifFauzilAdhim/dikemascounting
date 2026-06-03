from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from config import RoiConfig, SensorConfig


@dataclass(frozen=True)
class SensorReading:
    object_present: bool
    changed_area: int
    roi_mask: np.ndarray


class RoiPresenceSensor:
    def __init__(self, roi_config: RoiConfig, sensor_config: SensorConfig) -> None:
        self._roi = roi_config
        self._config = sensor_config
        self._previous_gray_roi: Optional[np.ndarray] = None
        self._background_subtractor = cv2.createBackgroundSubtractorMOG2(
            history=80,
            varThreshold=32,
            detectShadows=False,
        )

    @property
    def roi_bounds(self) -> tuple[int, int, int, int]:
        return (
            self._roi.x,
            self._roi.y,
            self._roi.x + self._roi.width,
            self._roi.y + self._roi.height,
        )

    def detect(self, frame: np.ndarray) -> SensorReading:
        x1, y1, x2, y2 = self.roi_bounds
        roi_frame = frame[y1:y2, x1:x2]

        if roi_frame.size == 0:
            raise ValueError("ROI berada di luar frame. Periksa konfigurasi x, y, width, dan height.")

        gray_roi = cv2.cvtColor(roi_frame, cv2.COLOR_BGR2GRAY)
        gray_roi = self._blur(gray_roi)

        mask = self._build_motion_mask(gray_roi)
        cleaned_mask = self._clean_mask(mask)
        changed_area = self._calculate_changed_area(cleaned_mask)

        self._previous_gray_roi = gray_roi
        return SensorReading(
            object_present=changed_area >= self._config.min_changed_area,
            changed_area=changed_area,
            roi_mask=cleaned_mask,
        )

    def _build_motion_mask(self, gray_roi: np.ndarray) -> np.ndarray:
        if self._config.use_background_subtractor:
            return self._background_subtractor.apply(gray_roi, learningRate=self._config.learning_rate)

        if self._previous_gray_roi is None:
            return np.zeros_like(gray_roi)

        difference = cv2.absdiff(self._previous_gray_roi, gray_roi)
        _, mask = cv2.threshold(
            difference,
            self._config.threshold_value,
            255,
            cv2.THRESH_BINARY,
        )
        return mask

    def _blur(self, gray_roi: np.ndarray) -> np.ndarray:
        kernel_size = self._config.blur_kernel_size
        if kernel_size <= 1:
            return gray_roi

        if kernel_size % 2 == 0:
            kernel_size += 1

        return cv2.GaussianBlur(gray_roi, (kernel_size, kernel_size), 0)

    @staticmethod
    def _clean_mask(mask: np.ndarray) -> np.ndarray:
        kernel = np.ones((3, 3), dtype=np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        return mask

    @staticmethod
    def _calculate_changed_area(mask: np.ndarray) -> int:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return int(sum(cv2.contourArea(contour) for contour in contours))
