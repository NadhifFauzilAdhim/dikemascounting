"""HTTP client for uploading production count data to the backend API."""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Optional
from urllib import error, request

logger = logging.getLogger(__name__)


class UploadStatus(str, Enum):
    """Status of an upload attempt."""
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PENDING = "PENDING"


@dataclass(frozen=True)
class ProductionPayload:
    """Data payload for a single production count upload.

    Attributes:
        production_count: Total number of products counted in this session.
        session_start: ISO-8601 timestamp when the counting session started.
        session_end: ISO-8601 timestamp when the counting session ended.
        source_id: Identifier for the video source (e.g. camera name or RTSP URL).
        device_id: Identifier for the device running the counter (optional).
        metadata: Additional key-value pairs for custom data.
    """
    production_count: int
    session_start: str
    session_end: str
    source_id: str = ""
    device_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert payload to a dictionary suitable for JSON serialisation."""
        return asdict(self)


@dataclass(frozen=True)
class UploadResult:
    """Result of an upload attempt."""
    status: UploadStatus
    status_code: int = 0
    response_body: str = ""
    error_message: str = ""
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass(frozen=True)
class ApiConfig:
    """Configuration for the production API client.

    Attributes:
        base_url: Base URL of the backend (e.g. "http://localhost:8000").
        endpoint: API endpoint path (default: "/api/v1/production").
        api_key: Optional API key sent via X-API-Key header.
        timeout: Request timeout in seconds.
        max_retries: Maximum number of retry attempts on failure.
        retry_delay: Seconds to wait between retries.
    """
    base_url: str = "http://localhost:8000"
    endpoint: str = "/api/v1/production"
    api_key: str = ""
    timeout: int = 10
    max_retries: int = 3
    retry_delay: float = 2.0


class ProductionApiClient:
    """Client that uploads production count data to the backend.

    Usage::

        client = ProductionApiClient(ApiConfig(base_url="http://your-server:8000"))

        payload = ProductionPayload(
            production_count=42,
            session_start="2026-06-04T09:00:00+07:00",
            session_end="2026-06-04T09:30:00+07:00",
            source_id="camera-1",
        )

        result = client.upload(payload)
        print(result.status)  # UploadStatus.SUCCESS
    """

    def __init__(self, config: Optional[ApiConfig] = None) -> None:
        self._config = config or ApiConfig()
        self._url = f"{self._config.base_url.rstrip('/')}{self._config.endpoint}"

    @property
    def url(self) -> str:
        return self._url

    # ------------------------------------------------------------------ #
    #  Public API                                                         #
    # ------------------------------------------------------------------ #

    def upload(self, payload: ProductionPayload) -> UploadResult:
        """Upload production data synchronously (with retries).

        Args:
            payload: The production data to send.

        Returns:
            An ``UploadResult`` indicating success or failure.
        """
        last_error = ""
        for attempt in range(1, self._config.max_retries + 1):
            try:
                result = self._send(payload)
                if result.status == UploadStatus.SUCCESS:
                    logger.info(
                        "[API] Upload berhasil (attempt %d/%d): %d produk",
                        attempt, self._config.max_retries, payload.production_count,
                    )
                    return result
                last_error = result.error_message
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                logger.warning(
                    "[API] Upload gagal (attempt %d/%d): %s",
                    attempt, self._config.max_retries, last_error,
                )

            if attempt < self._config.max_retries:
                time.sleep(self._config.retry_delay)

        logger.error("[API] Upload gagal setelah %d percobaan.", self._config.max_retries)
        return UploadResult(
            status=UploadStatus.FAILED,
            error_message=last_error,
        )

    def upload_async(
        self,
        payload: ProductionPayload,
        callback: Optional[Callable[[UploadResult], None]] = None,
    ) -> threading.Thread:
        """Upload production data in a background thread.

        Args:
            payload: The production data to send.
            callback: Optional function called with the ``UploadResult``
                      once the upload finishes.

        Returns:
            The background ``Thread`` (already started).
        """

        def _worker() -> None:
            result = self.upload(payload)
            if callback is not None:
                callback(result)

        thread = threading.Thread(target=_worker, daemon=True, name="api-upload")
        thread.start()
        return thread

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                    #
    # ------------------------------------------------------------------ #

    def _send(self, payload: ProductionPayload) -> UploadResult:
        """Perform the actual HTTP POST request using urllib (no dependencies)."""
        body = json.dumps(payload.to_dict()).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "DikemasCountingApp/1.0",
        }
        if self._config.api_key:
            headers["X-API-Key"] = self._config.api_key

        req = request.Request(
            self._url,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._config.timeout) as resp:
                response_body = resp.read().decode("utf-8")
                return UploadResult(
                    status=UploadStatus.SUCCESS,
                    status_code=resp.status,
                    response_body=response_body,
                )
        except error.HTTPError as exc:
            response_body = exc.read().decode("utf-8", errors="replace")
            return UploadResult(
                status=UploadStatus.FAILED,
                status_code=exc.code,
                response_body=response_body,
                error_message=f"HTTP {exc.code}: {exc.reason}",
            )
        except error.URLError as exc:
            return UploadResult(
                status=UploadStatus.FAILED,
                error_message=f"Connection error: {exc.reason}",
            )


# ====================================================================== #
#  Realtime heartbeat streaming                                           #
# ====================================================================== #


class HeartbeatStatus(str, Enum):
    """Status of a counting session heartbeat."""
    STARTED = "started"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True)
class RealtimePayload:
    """Data payload for a single realtime heartbeat.

    Attributes:
        current_count: Current total count at this heartbeat moment.
        status: Session status (started / running / stopped).
        source_id: Identifier for the video source.
        device_id: Identifier for the device running the counter.
        timestamp: ISO-8601 timestamp of this heartbeat.
        fps: Current processing FPS (optional, for monitoring).
        metadata: Additional key-value pairs.
    """
    current_count: int
    status: HeartbeatStatus
    source_id: str = ""
    device_id: str = ""
    timestamp: str = ""
    fps: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert payload to a dictionary suitable for JSON serialisation."""
        data = asdict(self)
        data["status"] = self.status.value
        return data


@dataclass(frozen=True)
class RealtimeConfig:
    """Configuration for the realtime heartbeat API client.

    Attributes:
        base_url: Base URL of the backend (e.g. "http://localhost:8000").
        endpoint: API endpoint path (default: "/api/v1/counting/heartbeat").
        token: Sanctum Bearer token for authentication.
        timeout: Request timeout in seconds (keep short).
    """
    base_url: str = "http://localhost:8000"
    endpoint: str = "/api/v1/counting/heartbeat"
    token: str = ""
    timeout: int = 5


class RealtimeApiClient:
    """Client that sends periodic heartbeat data to the Laravel backend.

    Uses Sanctum Bearer token for authentication.

    Usage::

        client = RealtimeApiClient(
            RealtimeConfig(base_url="http://localhost:8000", token="1|abc123...")
        )

        payload = RealtimePayload(
            current_count=42,
            status=HeartbeatStatus.RUNNING,
            source_id="camera-1",
        )

        result = client.send(payload)
    """

    def __init__(self, config: Optional[RealtimeConfig] = None) -> None:
        self._config = config or RealtimeConfig()
        self._url = f"{self._config.base_url.rstrip('/')}{self._config.endpoint}"

    @property
    def url(self) -> str:
        return self._url

    def send(self, payload: RealtimePayload) -> UploadResult:
        """Send a heartbeat synchronously (no retries — fire and forget).

        Args:
            payload: The heartbeat data to send.

        Returns:
            An ``UploadResult`` indicating success or failure.
        """
        body = json.dumps(payload.to_dict()).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "DikemasCountingApp/1.0",
        }
        if self._config.token:
            headers["Authorization"] = f"Bearer {self._config.token}"

        req = request.Request(
            self._url,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._config.timeout) as resp:
                response_body = resp.read().decode("utf-8")
                return UploadResult(
                    status=UploadStatus.SUCCESS,
                    status_code=resp.status,
                    response_body=response_body,
                )
        except error.HTTPError as exc:
            response_body = exc.read().decode("utf-8", errors="replace")
            return UploadResult(
                status=UploadStatus.FAILED,
                status_code=exc.code,
                response_body=response_body,
                error_message=f"HTTP {exc.code}: {exc.reason}",
            )
        except error.URLError as exc:
            return UploadResult(
                status=UploadStatus.FAILED,
                error_message=f"Connection error: {exc.reason}",
            )
        except Exception as exc:  # noqa: BLE001
            return UploadResult(
                status=UploadStatus.FAILED,
                error_message=f"Unexpected error: {exc}",
            )

    def send_async(
        self,
        payload: RealtimePayload,
        callback: Optional[Callable[[UploadResult], None]] = None,
    ) -> threading.Thread:
        """Send heartbeat in a background thread (non-blocking).

        Args:
            payload: The heartbeat data to send.
            callback: Optional function called with the ``UploadResult``.

        Returns:
            The background ``Thread`` (already started).
        """

        def _worker() -> None:
            result = self.send(payload)
            if callback is not None:
                callback(result)

        thread = threading.Thread(target=_worker, daemon=True, name="heartbeat")
        thread.start()
        return thread
