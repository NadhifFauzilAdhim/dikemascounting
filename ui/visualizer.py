from __future__ import annotations

import cv2
import numpy as np

from config import DisplayConfig, RoiConfig
from core.counter import CounterState, CounterStatus
from core.sensor import SensorReading


class Visualizer:
    def __init__(self, roi_config: RoiConfig, display_config: DisplayConfig) -> None:
        self._roi = roi_config
        self._display = display_config

    def draw(self, frame: np.ndarray, reading: SensorReading, counter_state: CounterState) -> np.ndarray:
        output = frame.copy()
        self._draw_roi(output, counter_state.status)
        self._draw_status_panel(output, reading, counter_state)
        return output

    def show(self, frame: np.ndarray, reading: SensorReading) -> None:
        cv2.imshow(self._display.window_name, frame)
        if self._display.show_debug_mask:
            cv2.imshow("ROI Motion Mask", reading.roi_mask)

    def should_quit(self, delay_ms: int = 1) -> bool:
        key = cv2.waitKey(delay_ms) & 0xFF
        return key == ord(self._display.quit_key.lower())

    @staticmethod
    def close_windows() -> None:
        cv2.destroyAllWindows()

    def _draw_roi(self, frame: np.ndarray, status: CounterStatus) -> None:
        x1, y1 = self._roi.x, self._roi.y
        x2, y2 = x1 + self._roi.width, y1 + self._roi.height
        color = (0, 255, 0) if status == CounterStatus.READY else (0, 165, 255)

        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.line(frame, (x1, y1 + self._roi.height // 2), (x2, y1 + self._roi.height // 2), color, 2)
        cv2.putText(frame, "ROI", (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

    @staticmethod
    def _draw_status_panel(
        frame: np.ndarray,
        reading: SensorReading,
        counter_state: CounterState,
    ) -> None:
        panel_color = (30, 30, 30)
        text_color = (255, 255, 255)
        status_color = (0, 255, 0) if counter_state.status == CounterStatus.READY else (0, 165, 255)

        cv2.rectangle(frame, (12, 12), (320, 112), panel_color, -1)
        cv2.putText(frame, f"COUNT: {counter_state.total}", (28, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.85, text_color, 2)
        cv2.putText(frame, f"STATUS: {counter_state.status.value}", (28, 76), cv2.FONT_HERSHEY_SIMPLEX, 0.65, status_color, 2)
        cv2.putText(frame, f"AREA: {reading.changed_area}", (28, 101), cv2.FONT_HERSHEY_SIMPLEX, 0.55, text_color, 1)
