from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class MediaItem:
    media_id: str
    entry_id: str
    media_type: str
    file_name: str
    storage_path: str
    thumbnail_path: str | None
    mime_type: str | None
    size_bytes: int
    width: int | None = None
    height: int | None = None
    duration_sec: float | None = None
    position: int = 0


@dataclass(frozen=True)
class Entry:
    entry_id: str
    text: str
    created_at: str
    captured_at: str
    timezone: str
    place_name: str | None
    latitude: float | None
    longitude: float | None
    source_device: str
    visibility: str
    sync_state: str
    user_id: str
    device_id: str
    deleted_at: str | None = None
    media_items: list[MediaItem] = field(default_factory=list)


@dataclass(frozen=True)
class CreateMediaPayload:
    file_name: str
    content: bytes
    mime_type: str | None = None


@dataclass(frozen=True)
class CreateEntryPayload:
    text: str
    captured_at: str
    timezone: str
    place_name: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    source_device: str = "web"
    visibility: str = "private"
    sync_state: str = "local_only"
    user_id: str = "local-user"
    device_id: str = "local-device"
    media_items: list[CreateMediaPayload] = field(default_factory=list)


@dataclass(frozen=True)
class TimelineBucket:
    day: str
    entry_count: int
    image_count: int
    video_count: int


@dataclass(frozen=True)
class TimelineMonthBucket:
    month: str
    active_days: int
    entry_count: int
    image_count: int
    video_count: int


@dataclass(frozen=True)
class MapPoint:
    place_name: str
    latitude: float
    longitude: float
    entry_count: int
