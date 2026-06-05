from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import CONFIG, ApiConfig, AppConfig, RealtimeConfig, RtspConfig, is_rtsp_source
from core.api_client import (
    HeartbeatStatus,
    ProductionApiClient,
    ProductionPayload,
    RealtimeApiClient,
    RealtimePayload,
    UploadStatus,
)
from core.api_client import ApiConfig as _ClientApiCfg
from core.api_client import RealtimeConfig as _ClientRealtimeCfg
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
        help=(
            'Video source. Use webcam index like "0", '
            'a local path like "videos/sample.mp4", '
            'or an RTSP URL like "rtsp://user:pass@192.168.1.100:554/stream".'
        ),
    )
    parser.add_argument(
        "--rtsp-transport",
        type=str,
        default=None,
        choices=["tcp", "udp"],
        help='RTSP transport protocol (default: tcp). TCP is more reliable; UDP has lower latency.',
    )
    parser.add_argument(
        "--rtsp-reconnect",
        type=int,
        default=None,
        help='Maximum RTSP reconnect attempts (default: 5, 0 to disable).',
    )
    parser.add_argument("--roi-x", type=int, default=None, help="ROI top-left x position.")
    parser.add_argument("--roi-y", type=int, default=None, help="ROI top-left y position.")
    parser.add_argument("--roi-width", type=int, default=None, help="ROI width.")
    parser.add_argument("--roi-height", type=int, default=None, help="ROI height.")
    parser.add_argument("--min-area", type=int, default=None, help="Minimum changed contour area to detect object.")
    parser.add_argument("--debug-mask", action="store_true", help="Show threshold/motion mask window.")

    # ── API upload arguments ──
    parser.add_argument("--api-url", type=str, default=None, help='Backend base URL (e.g. "http://localhost:8000"). Enables upload.')
    parser.add_argument("--api-endpoint", type=str, default=None, help='API endpoint path (default: "/api/v1/production").')
    parser.add_argument("--api-key", type=str, default=None, help="API key for authentication (X-API-Key header).")
    parser.add_argument("--device-id", type=str, default="", help="Device identifier sent with the upload payload.")

    # ── Realtime heartbeat arguments ──
    parser.add_argument("--realtime", action="store_true", help="Enable realtime heartbeat streaming to backend.")
    parser.add_argument("--realtime-interval", type=float, default=None, help="Heartbeat interval in seconds (default: 5).")
    parser.add_argument("--realtime-token", type=str, default=None, help="Sanctum Bearer token for heartbeat authentication.")
    parser.add_argument("--realtime-endpoint", type=str, default=None, help='Heartbeat endpoint (default: "/api/v1/counting/heartbeat").')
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

    rtsp = CONFIG.rtsp.__class__(
        max_reconnect_attempts=(
            args.rtsp_reconnect if args.rtsp_reconnect is not None else CONFIG.rtsp.max_reconnect_attempts
        ),
        reconnect_delay=CONFIG.rtsp.reconnect_delay,
        connection_timeout=CONFIG.rtsp.connection_timeout,
        transport=args.rtsp_transport if args.rtsp_transport is not None else CONFIG.rtsp.transport,
        buffer_size=CONFIG.rtsp.buffer_size,
    )

    api = ApiConfig(
        base_url=args.api_url if args.api_url is not None else CONFIG.api.base_url,
        endpoint=args.api_endpoint if args.api_endpoint is not None else CONFIG.api.endpoint,
        api_key=args.api_key if args.api_key is not None else CONFIG.api.api_key,
        timeout=CONFIG.api.timeout,
        max_retries=CONFIG.api.max_retries,
        retry_delay=CONFIG.api.retry_delay,
        enabled=args.api_url is not None or CONFIG.api.enabled,
    )

    # Resolve the base URL for realtime — prefer --api-url if given.
    realtime_base = args.api_url if args.api_url is not None else CONFIG.api.base_url

    realtime = RealtimeConfig(
        interval=args.realtime_interval if args.realtime_interval is not None else CONFIG.realtime.interval,
        endpoint=args.realtime_endpoint if args.realtime_endpoint is not None else CONFIG.realtime.endpoint,
        enabled=args.realtime or CONFIG.realtime.enabled,
        token=args.realtime_token if args.realtime_token is not None else CONFIG.realtime.token,
        timeout=CONFIG.realtime.timeout,
    )

    source = _parse_source(args.source) if args.source is not None else CONFIG.video_source
    return AppConfig(
        video_source=source,
        frame=CONFIG.frame,
        roi=roi,
        sensor=sensor,
        display=display,
        rtsp=rtsp,
        api=api,
        realtime=realtime,
    )


def _parse_source(source: Optional[str]) -> int | str:
    if source is None:
        return CONFIG.video_source

    if source.isdigit():
        return int(source)

    # Return RTSP URLs as-is — Path() mangles the slashes on Windows.
    if is_rtsp_source(source):
        return source

    return str(Path(source))


def run(config: AppConfig) -> None:
    source_is_rtsp = is_rtsp_source(config.video_source)

    if source_is_rtsp:
        # Force FFmpeg to use the chosen transport protocol via environment.
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
            f"rtsp_transport;{config.rtsp.transport}"
        )
        print(f"[RTSP] Source: {config.video_source}")
        print(f"[RTSP] Transport: {config.rtsp.transport}")
        print(f"[RTSP] Max reconnect: {config.rtsp.max_reconnect_attempts}")

    if config.api.enabled:
        print(f"[API] Upload enabled → {config.api.base_url}{config.api.endpoint}")

    # ── Realtime heartbeat setup ──
    rt_client: Optional[RealtimeApiClient] = None
    if config.realtime.enabled:
        rt_base = config.api.base_url  # reuse API base URL
        rt_client = RealtimeApiClient(
            _ClientRealtimeCfg(
                base_url=rt_base,
                endpoint=config.realtime.endpoint,
                token=config.realtime.token,
                timeout=config.realtime.timeout,
            )
        )
        print(f"[REALTIME] Heartbeat enabled → {rt_base}{config.realtime.endpoint}")
        print(f"[REALTIME] Interval: {config.realtime.interval}s")

    sensor = RoiPresenceSensor(config.roi, config.sensor)
    counter = ProductCounter()
    visualizer = Visualizer(config.roi, config.display)
    session_start = datetime.now(timezone.utc).isoformat()
    source_label = str(config.video_source)
    last_heartbeat = 0.0
    frame_count = 0
    fps_timer_start = time.monotonic()

    # Send initial "started" heartbeat
    if rt_client is not None:
        _send_heartbeat(
            rt_client, counter.state.total, HeartbeatStatus.STARTED,
            source_label, config, fps=0.0,
        )

    try:
        with VideoSource(config.video_source, config.frame, config.rtsp) as video_source:
            while True:
                success, frame = video_source.read()
                if not success or frame is None:
                    if source_is_rtsp:
                        # RTSP streams may drop frames temporarily; keep looping.
                        continue
                    print("Stream selesai atau frame tidak tersedia.")
                    break

                reading = sensor.detect(frame)
                counter_state = counter.update(reading.object_present)
                output = visualizer.draw(frame, reading, counter_state)

                visualizer.show(output, reading)
                if visualizer.should_quit():
                    break

                # ── Periodic heartbeat ──
                frame_count += 1
                now = time.monotonic()
                if rt_client is not None and (now - last_heartbeat) >= config.realtime.interval:
                    elapsed = now - fps_timer_start
                    current_fps = frame_count / elapsed if elapsed > 0 else 0.0
                    _send_heartbeat(
                        rt_client, counter_state.total, HeartbeatStatus.RUNNING,
                        source_label, config, fps=round(current_fps, 1),
                    )
                    last_heartbeat = now

    except (VideoSourceError, ValueError) as err:
        print(f"Error: {err}")
    finally:
        visualizer.close_windows()

        # Send final "stopped" heartbeat
        if rt_client is not None:
            elapsed = time.monotonic() - fps_timer_start
            final_fps = frame_count / elapsed if elapsed > 0 else 0.0
            _send_heartbeat(
                rt_client, counter.state.total, HeartbeatStatus.STOPPED,
                source_label, config, fps=round(final_fps, 1),
            )

        _upload_production(config, counter.state.total, session_start)


def _send_heartbeat(
    client: RealtimeApiClient,
    count: int,
    status: HeartbeatStatus,
    source_label: str,
    config: AppConfig,
    *,
    fps: float = 0.0,
) -> None:
    """Fire-and-forget heartbeat in a background thread."""
    payload = RealtimePayload(
        current_count=count,
        status=status,
        source_id=source_label,
        device_id="",
        timestamp=datetime.now(timezone.utc).isoformat(),
        fps=fps,
    )

    def _on_result(result):
        if result.status == UploadStatus.SUCCESS:
            pass  # Silent on success to avoid log spam
        else:
            print(f"[REALTIME] ✗ Heartbeat gagal: {result.error_message}")

    client.send_async(payload, callback=_on_result)


def _upload_production(config: AppConfig, total: int, session_start: str) -> None:
    """Upload production count to backend if API is enabled."""
    if not config.api.enabled:
        return

    session_end = datetime.now(timezone.utc).isoformat()
    source_label = str(config.video_source)

    payload = ProductionPayload(
        production_count=total,
        session_start=session_start,
        session_end=session_end,
        source_id=source_label,
    )

    print(f"\n[API] Mengirim data produksi: {total} produk ...")
    client = ProductionApiClient(
        _ClientApiCfg(
            base_url=config.api.base_url,
            endpoint=config.api.endpoint,
            api_key=config.api.api_key,
            timeout=config.api.timeout,
            max_retries=config.api.max_retries,
            retry_delay=config.api.retry_delay,
        )
    )
    result = client.upload(payload)

    if result.status == UploadStatus.SUCCESS:
        print(f"[API] ✓ Upload berhasil (HTTP {result.status_code})")
    else:
        print(f"[API] ✗ Upload gagal: {result.error_message}")


if __name__ == "__main__":
    run(build_config(parse_args()))
