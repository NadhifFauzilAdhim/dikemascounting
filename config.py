from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from dotenv import load_dotenv

load_dotenv()


VideoSourceType = Union[int, str, Path]


def is_rtsp_source(source: VideoSourceType) -> bool:
    """Check whether a video source is an RTSP URL."""
    return isinstance(source, str) and source.lower().startswith("rtsp://")


@dataclass(frozen=True)
class FrameConfig:
    width: int = 960
    height: int = 540


@dataclass(frozen=True)
class RoiConfig:
    x: int = 420
    y: int = 220
    width: int = 120
    height: int = 100


@dataclass(frozen=True)
class SensorConfig:
    threshold_value: int = 35
    min_changed_area: int = 700
    blur_kernel_size: int = 5
    learning_rate: float = 0.02
    use_background_subtractor: bool = True


@dataclass(frozen=True)
class DisplayConfig:
    window_name: str = "Product Counter"
    show_debug_mask: bool = False
    quit_key: str = "q"


@dataclass(frozen=True)
class RtspConfig:
    """Configuration for RTSP stream connections."""
    # Maximum number of reconnect attempts before giving up (0 = no retry).
    max_reconnect_attempts: int = 5
    # Seconds to wait between reconnect attempts.
    reconnect_delay: float = 3.0
    # Connection timeout in seconds.
    connection_timeout: float = 10.0
    # Transport protocol: "tcp" (reliable) or "udp" (lower latency).
    transport: str = "tcp"
    # Size of the internal frame buffer (smaller = lower latency).
    buffer_size: int = 1


@dataclass(frozen=True)
class ApiConfig:
    """Configuration for the production upload API."""
    # Base URL of the backend server.
    base_url: str = os.getenv("API_BASE_URL", "http://localhost:8000")
    # API endpoint path for production uploads.
    endpoint: str = os.getenv("API_ENDPOINT", "/api/v1/production")
    # Optional API key for authentication (sent via X-API-Key header).
    api_key: str = os.getenv("API_KEY", "")
    # Request timeout in seconds.
    timeout: int = 10
    # Maximum number of retry attempts on failure.
    max_retries: int = 3
    # Seconds to wait between retries.
    retry_delay: float = 2.0
    # Enable automatic upload when session ends.
    enabled: bool = os.getenv("API_ENABLED", "False").lower() in ("true", "1", "yes")


@dataclass(frozen=True)
class RealtimeConfig:
    """Configuration for realtime heartbeat streaming."""
    # Heartbeat interval in seconds.
    interval: float = float(os.getenv("REALTIME_INTERVAL", "5.0"))
    # API endpoint path for heartbeat.
    endpoint: str = os.getenv("REALTIME_ENDPOINT", "/api/v1/counting/heartbeat")
    # Enable realtime streaming.
    enabled: bool = os.getenv("REALTIME_ENABLED", "False").lower() in ("true", "1", "yes")
    # Sanctum bearer token for authentication.
    token: str = os.getenv("REALTIME_TOKEN", "")
    # Timeout for heartbeat requests (keep short to avoid blocking).
    timeout: int = 5


@dataclass(frozen=True)
class AppConfig:
    # Use 0 for default webcam, a path like "videos/sample.mp4",
    # or an RTSP URL like "rtsp://user:pass@192.168.1.100:554/stream".
    video_source: VideoSourceType = os.getenv("VIDEO_SOURCE", "0")
    frame: FrameConfig = FrameConfig()
    roi: RoiConfig = RoiConfig()
    sensor: SensorConfig = SensorConfig()
    display: DisplayConfig = DisplayConfig()
    rtsp: RtspConfig = RtspConfig()
    api: ApiConfig = ApiConfig()
    realtime: RealtimeConfig = RealtimeConfig()


CONFIG = AppConfig()
