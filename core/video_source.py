from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from config import FrameConfig, VideoSourceType


class VideoSourceError(RuntimeError):
    """Raised when a webcam or video file cannot be opened."""


class VideoSource:
    def __init__(self, source: VideoSourceType, frame_config: FrameConfig) -> None:
        self._source = int(source) if str(source).isdigit() else str(source)
        self._frame_config = frame_config
        self._capture: Optional[cv2.VideoCapture] = None

    def open(self) -> None:
        if isinstance(self._source, str) and not self._source.isdigit():
            path = Path(self._source)
            if not path.exists():
                raise VideoSourceError(f"Video file tidak ditemukan: {path}")

        self._capture = cv2.VideoCapture(self._source)
        if not self._capture.isOpened():
            raise VideoSourceError(f"Gagal membuka video source: {self._source}")

        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._frame_config.width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._frame_config.height)

    def read(self) -> tuple[bool, Optional[np.ndarray]]:
        if self._capture is None:
            raise VideoSourceError("Video source belum dibuka. Panggil open() terlebih dahulu.")

        success, frame = self._capture.read()
        if not success or frame is None:
            return False, None

        frame = cv2.resize(frame, (self._frame_config.width, self._frame_config.height))
        return True, frame

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def __enter__(self) -> "VideoSource":
        self.open()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:  # type: ignore[no-untyped-def]
        self.release()
