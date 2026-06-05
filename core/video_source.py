from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from config import FrameConfig, RtspConfig, VideoSourceType, is_rtsp_source


class VideoSourceError(RuntimeError):
    """Raised when a webcam or video file cannot be opened."""


class VideoSource:
    """Unified video source supporting webcam, local files, and RTSP streams.

    For RTSP sources, this class automatically:
      - Sets the transport protocol (TCP or UDP).
      - Limits the internal buffer for lower latency.
      - Retries the connection on failure (configurable).
    """

    def __init__(
        self,
        source: VideoSourceType,
        frame_config: FrameConfig,
        rtsp_config: Optional[RtspConfig] = None,
    ) -> None:
        self._source = int(source) if str(source).isdigit() else str(source)
        self._frame_config = frame_config
        self._rtsp_config = rtsp_config or RtspConfig()
        self._capture: Optional[cv2.VideoCapture] = None
        self._is_rtsp = is_rtsp_source(self._source)
        self._consecutive_failures: int = 0
        self._max_read_failures: int = 30  # frames before attempting reconnect

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def open(self) -> None:
        """Open the video source (webcam, file, or RTSP stream)."""
        if self._is_rtsp:
            self._open_rtsp()
        else:
            self._open_local()

    def read(self) -> tuple[bool, Optional[np.ndarray]]:
        """Read and resize the next frame.

        For RTSP sources, transparently reconnects on transient errors.
        """
        if self._capture is None:
            raise VideoSourceError(
                "Video source belum dibuka. Panggil open() terlebih dahulu."
            )

        success, frame = self._capture.read()

        if not success or frame is None:
            if self._is_rtsp:
                return self._handle_rtsp_read_failure()
            return False, None

        self._consecutive_failures = 0
        frame = cv2.resize(
            frame, (self._frame_config.width, self._frame_config.height)
        )
        return True, frame

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "VideoSource":
        self.open()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:  # type: ignore[no-untyped-def]
        self.release()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _open_local(self) -> None:
        """Open a local webcam index or video file."""
        if isinstance(self._source, str) and not self._source.isdigit():
            path = Path(self._source)
            if not path.exists():
                raise VideoSourceError(f"Video file tidak ditemukan: {path}")

        self._capture = cv2.VideoCapture(self._source)
        if not self._capture.isOpened():
            raise VideoSourceError(
                f"Gagal membuka video source: {self._source}"
            )

        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._frame_config.width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._frame_config.height)

    def _open_rtsp(self) -> None:
        """Open an RTSP stream with optimised settings."""
        cfg = self._rtsp_config
        env_flags = self._rtsp_transport_flag(cfg.transport)

        self._capture = cv2.VideoCapture(self._source, cv2.CAP_FFMPEG, env_flags)

        # Reduce internal buffer so we always get the latest frame.
        self._capture.set(cv2.CAP_PROP_BUFFERSIZE, cfg.buffer_size)

        # Wait up to *connection_timeout* seconds for the stream to open.
        deadline = time.monotonic() + cfg.connection_timeout
        while not self._capture.isOpened() and time.monotonic() < deadline:
            time.sleep(0.25)

        if not self._capture.isOpened():
            raise VideoSourceError(
                f"Gagal membuka RTSP stream: {self._source} "
                f"(timeout {cfg.connection_timeout}s)"
            )

        print(
            f"[RTSP] Terkoneksi ke {self._source} "
            f"(transport={cfg.transport})"
        )

    def _handle_rtsp_read_failure(self) -> tuple[bool, Optional[np.ndarray]]:
        """Attempt to reconnect to the RTSP stream after read failures."""
        self._consecutive_failures += 1

        if self._consecutive_failures < self._max_read_failures:
            # Transient drop — skip this frame.
            return False, None

        cfg = self._rtsp_config
        for attempt in range(1, cfg.max_reconnect_attempts + 1):
            print(
                f"[RTSP] Koneksi terputus. Mencoba reconnect "
                f"({attempt}/{cfg.max_reconnect_attempts})…"
            )
            self.release()
            time.sleep(cfg.reconnect_delay)

            try:
                self._open_rtsp()
                self._consecutive_failures = 0
                print("[RTSP] Reconnect berhasil!")
                return False, None  # skip one frame while reconnecting
            except VideoSourceError:
                continue

        print("[RTSP] Gagal reconnect setelah semua percobaan.")
        return False, None

    @staticmethod
    def _rtsp_transport_flag(transport: str) -> list[int]:
        """Return OpenCV CAP_PROP parameters for the requested RTSP transport."""
        transport = transport.lower()
        if transport == "tcp":
            return [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 10000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC, 10000]
        elif transport == "udp":
            return [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 10000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC, 10000]
        else:
            raise ValueError(
                f"Transport RTSP tidak dikenal: '{transport}'. "
                f"Gunakan 'tcp' atau 'udp'."
            )
