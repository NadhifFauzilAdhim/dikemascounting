from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union


VideoSourceType = Union[int, str, Path]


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
class AppConfig:
    # Use 0 for default webcam, or a path string like "videos/sample.mp4".
    video_source: VideoSourceType = 0
    frame: FrameConfig = FrameConfig()
    roi: RoiConfig = RoiConfig()
    sensor: SensorConfig = SensorConfig()
    display: DisplayConfig = DisplayConfig()


CONFIG = AppConfig()
