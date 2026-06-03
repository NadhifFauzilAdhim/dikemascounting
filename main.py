from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

from config import CONFIG, AppConfig
from core.counter import ProductCounter
from core.sensor import RoiPresenceSensor
from core.video_source import VideoSource, VideoSourceError
from ui.visualizer import Visualizer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simple local product counter with OpenCV ROI sensor.")
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        help='Video source. Use webcam index like "0" or path like "videos/sample.mp4".',
    )
    parser.add_argument("--roi-x", type=int, default=None, help="ROI top-left x position.")
    parser.add_argument("--roi-y", type=int, default=None, help="ROI top-left y position.")
    parser.add_argument("--roi-width", type=int, default=None, help="ROI width.")
    parser.add_argument("--roi-height", type=int, default=None, help="ROI height.")
    parser.add_argument("--min-area", type=int, default=None, help="Minimum changed contour area to detect object.")
    parser.add_argument("--debug-mask", action="store_true", help="Show threshold/motion mask window.")
    return parser.parse_args()


def build_config(args: argparse.Namespace) -> AppConfig:
    roi = CONFIG.roi.__class__(
        x=args.roi_x if args.roi_x is not None else CONFIG.roi.x,
        y=args.roi_y if args.roi_y is not None else CONFIG.roi.y,
        width=args.roi_width if args.roi_width is not None else CONFIG.roi.width,
        height=args.roi_height if args.roi_height is not None else CONFIG.roi.height,
    )
    sensor = CONFIG.sensor.__class__(
        threshold_value=CONFIG.sensor.threshold_value,
        min_changed_area=args.min_area if args.min_area is not None else CONFIG.sensor.min_changed_area,
        blur_kernel_size=CONFIG.sensor.blur_kernel_size,
        learning_rate=CONFIG.sensor.learning_rate,
        use_background_subtractor=CONFIG.sensor.use_background_subtractor,
    )
    display = CONFIG.display.__class__(
        window_name=CONFIG.display.window_name,
        show_debug_mask=args.debug_mask or CONFIG.display.show_debug_mask,
        quit_key=CONFIG.display.quit_key,
    )

    source = _parse_source(args.source) if args.source is not None else CONFIG.video_source
    return AppConfig(video_source=source, frame=CONFIG.frame, roi=roi, sensor=sensor, display=display)


def _parse_source(source: Optional[str]) -> int | str:
    if source is None:
        return CONFIG.video_source

    if source.isdigit():
        return int(source)

    return str(Path(source))


def run(config: AppConfig) -> None:
    sensor = RoiPresenceSensor(config.roi, config.sensor)
    counter = ProductCounter()
    visualizer = Visualizer(config.roi, config.display)

    try:
        with VideoSource(config.video_source, config.frame) as video_source:
            while True:
                success, frame = video_source.read()
                if not success or frame is None:
                    print("Stream selesai atau frame tidak tersedia.")
                    break

                reading = sensor.detect(frame)
                counter_state = counter.update(reading.object_present)
                output = visualizer.draw(frame, reading, counter_state)

                visualizer.show(output, reading)
                if visualizer.should_quit():
                    break
    except (VideoSourceError, ValueError) as error:
        print(f"Error: {error}")
    finally:
        visualizer.close_windows()


if __name__ == "__main__":
    run(build_config(parse_args()))
