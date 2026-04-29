from __future__ import annotations

import json
import mimetypes
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from moment_log.config import Settings
from moment_log.models import CreateEntryPayload, CreateMediaPayload, Entry, MediaItem
from moment_log.store import MomentStore
from moment_log.utils import stable_id, utc_now_iso


def reverse_geocode_amap(lng: float, lat: float) -> str | None:
    api_key = os.getenv("AMAP_WEB_SERVICE_KEY") or None
    if not api_key:
        return None
    return reverse_geocode_amap_with_key(lng, lat, api_key)


def reverse_geocode_amap_with_key(lng: float, lat: float, api_key: str) -> str | None:
    query = urlencode(
        {
            "key": api_key,
            "location": f"{lng},{lat}",
            "output": "json",
            "extensions": "base",
            "radius": 1000,
        }
    )
    request = Request(
        f"https://restapi.amap.com/v3/geocode/regeo?{query}",
        headers={"User-Agent": "MomentLog/0.1"},
    )
    try:
        with urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (TimeoutError, HTTPError, URLError, json.JSONDecodeError, Exception):
        return None

    if payload.get("status") != "1":
        return None

    regeocode = payload.get("regeocode")
    if not isinstance(regeocode, dict):
        return None

    formatted_address = regeocode.get("formatted_address")
    if isinstance(formatted_address, str) and formatted_address.strip():
        return formatted_address.strip()

    address_component = regeocode.get("addressComponent")
    if not isinstance(address_component, dict):
        return None
    return compose_address(address_component)


class MomentService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = MomentStore(settings.sqlite_db_path)

    def initialize(self) -> None:
        self.settings.ensure_dirs()
        self.store.initialize()

    def create_entry(self, payload: CreateEntryPayload) -> Entry:
        self.initialize()
        text = payload.text.strip()
        if not text:
            raise ValueError("Entry text cannot be empty.")
        created_at = utc_now_iso()
        captured_at = payload.captured_at or self.default_captured_at()
        entry_id = stable_id(f"entry:{created_at}:{captured_at}:{text}")
        saved_media: list[MediaItem] = []
        saved_paths: list[Path] = []
        try:
            for index, media in enumerate(payload.media_items):
                item = self._save_media(entry_id, index, index, media)
                saved_media.append(item)
                saved_paths.append(Path(item.storage_path))
        except Exception:
            for path in saved_paths:
                if path.exists():
                    try:
                        path.unlink()
                    except OSError:
                        pass
            raise
        media_items = saved_media
        normalized_place = payload.place_name.strip() if payload.place_name else None
        if not normalized_place and payload.latitude is not None and payload.longitude is not None:
            normalized_place = f"{payload.latitude:.5f}, {payload.longitude:.5f}"
        entry = Entry(
            entry_id=entry_id,
            text=text,
            created_at=created_at,
            captured_at=captured_at,
            timezone=payload.timezone,
            place_name=normalized_place,
            latitude=payload.latitude,
            longitude=payload.longitude,
            source_device=payload.source_device,
            visibility=payload.visibility,
            sync_state=payload.sync_state,
            user_id=payload.user_id,
            device_id=payload.device_id,
            media_items=media_items,
        )
        self.store.insert_entry(entry)
        return entry

    def create_entry_from_files(
        self,
        text: str,
        file_paths: list[Path],
        place_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        captured_at: str | None = None,
        timezone_name: str | None = None,
        source_device: str = "cli",
    ) -> Entry:
        media_items = [
            CreateMediaPayload(
                file_name=path.name,
                content=path.read_bytes(),
                mime_type=mimetypes.guess_type(path.name)[0],
            )
            for path in file_paths
        ]
        payload = CreateEntryPayload(
            text=text,
            captured_at=captured_at or self.default_captured_at(),
            timezone=timezone_name or self.local_timezone_name(),
            place_name=place_name,
            latitude=latitude,
            longitude=longitude,
            source_device=source_device,
            media_items=media_items,
        )
        return self.create_entry(payload)

    def delete_entry(self, entry_id: str) -> bool:
        self.initialize()
        return self.store.soft_delete_entry(entry_id, utc_now_iso())

    def restore_entry(self, entry_id: str) -> bool:
        self.initialize()
        return self.store.restore_entry(entry_id)

    def purge_entry(self, entry_id: str) -> bool:
        self.initialize()
        entry = self.store.get_entry(entry_id)
        if not entry:
            return False
        for media in entry.media_items:
            self._remove_media_file(media)
        return self.store.purge_entry(entry_id)

    def update_entry(
        self,
        entry_id: str,
        text: str,
        place_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        captured_at: str | None = None,
        source_device: str | None = None,
    ) -> bool:
        text = text.strip()
        if not text:
            raise ValueError("Entry text cannot be empty.")
        normalized_place = place_name.strip() if place_name else None
        return self.store.update_entry(
            entry_id=entry_id,
            text=text,
            place_name=normalized_place,
            latitude=latitude,
            longitude=longitude,
            captured_at=captured_at.strip() if captured_at else None,
            source_device=source_device.strip() if source_device else None,
        )

    def add_media_to_entry(self, entry_id: str, payload: CreateMediaPayload) -> MediaItem:
        self.initialize()
        position = self.store.next_media_position(entry_id)
        index = position
        item = self._save_media(entry_id, index, position, payload)
        self.store.insert_media_item(item)
        return item

    def remove_media(self, media_id: str) -> bool:
        self.initialize()
        media = self.store.delete_media_item(media_id)
        if not media:
            return False
        self._remove_media_file(media)
        return True

    def move_media(self, entry_id: str, media_id: str, direction: str) -> bool:
        self.initialize()
        entry = self.store.get_entry(entry_id)
        if not entry:
            return False
        sorted_media = sorted(entry.media_items, key=lambda m: m.position)
        idx = next((i for i, m in enumerate(sorted_media) if m.media_id == media_id), None)
        if idx is None:
            return False
        if direction == "left" and idx > 0:
            return self.store.swap_media_positions(media_id, sorted_media[idx - 1].media_id)
        if direction == "right" and idx < len(sorted_media) - 1:
            return self.store.swap_media_positions(media_id, sorted_media[idx + 1].media_id)
        return False

    def default_captured_at(self) -> str:
        return datetime.now().astimezone().isoformat(timespec="seconds")

    def local_timezone_name(self) -> str:
        tzinfo = datetime.now().astimezone().tzinfo
        return tzinfo.key if isinstance(tzinfo, ZoneInfo) else "local"

    def reverse_geocode_amap(self, lng: float, lat: float) -> tuple[str | None, str | None]:
        api_key = self.settings.amap_web_service_key
        if not api_key:
            return None, "未配置高德 Key，已仅保存经纬度"
        place_name = reverse_geocode_amap_with_key(lng, lat, api_key)
        if place_name:
            return place_name, None
        return None, "地点名称自动解析失败，可手动填写"

    def _save_media(self, entry_id: str, index: int, position: int, payload: CreateMediaPayload) -> MediaItem:
        media_type = self._detect_media_type(payload.file_name, payload.mime_type)
        if media_type not in {"image", "video"}:
            raise ValueError(f"Unsupported media type for {payload.file_name}.")
        media_id = stable_id(f"media:{entry_id}:{index}:{payload.file_name}:{len(payload.content)}")
        safe_name = self._sanitize_filename(payload.file_name)
        uid = uuid.uuid4().hex[:8]
        filename = f"{safe_name}_{uid}{Path(payload.file_name).suffix.lower() or ''}"
        day_prefix = datetime.now().strftime("%Y/%m/%d")
        media_dir = self.settings.media_root / day_prefix
        media_dir.mkdir(parents=True, exist_ok=True)
        storage_path = media_dir / filename
        if storage_path.exists():
            base = media_dir / f"{safe_name}_{uid}"
            counter = 1
            while storage_path.exists():
                storage_path = media_dir / f"{safe_name}_{uid}_{counter}{Path(payload.file_name).suffix.lower() or ''}"
                counter += 1
        storage_path.write_bytes(payload.content)
        return MediaItem(
            media_id=media_id,
            entry_id=entry_id,
            media_type=media_type,
            file_name=payload.file_name,
            storage_path=str(storage_path),
            thumbnail_path=None,
            mime_type=payload.mime_type or mimetypes.guess_type(payload.file_name)[0],
            size_bytes=len(payload.content),
            position=position,
        )

    @staticmethod
    def _remove_media_file(media: MediaItem) -> None:
        media_path = Path(media.storage_path)
        if media_path.exists():
            try:
                media_path.unlink()
            except OSError:
                pass
        if media.thumbnail_path:
            thumbnail_path = Path(media.thumbnail_path)
            if thumbnail_path.exists():
                try:
                    thumbnail_path.unlink()
                except OSError:
                    pass

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        stem = Path(filename).stem
        safe = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff._-]", "_", stem)
        safe = safe.strip("._-")[:80]
        return safe or "file"

    def _detect_media_type(self, file_name: str, mime_type: str | None) -> str:
        guessed = mime_type or mimetypes.guess_type(file_name)[0] or ""
        if guessed.startswith("image/"):
            return "image"
        if guessed.startswith("video/"):
            return "video"
        ext = Path(file_name).suffix.lower()
        if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic"}:
            return "image"
        if ext in {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}:
            return "video"
        return "unknown"



def compose_address(address_component: dict[str, object]) -> str | None:
    street_number = address_component.get("streetNumber")
    street = ""
    number = ""
    if isinstance(street_number, dict):
        street = str(street_number.get("street") or "").strip()
        number = str(street_number.get("number") or "").strip()
    parts = [
        str(address_component.get("province") or "").strip(),
        str(address_component.get("city") or "").strip(),
        str(address_component.get("district") or "").strip(),
        street,
        number,
    ]
    joined = " ".join(part for part in parts if part)
    return joined or None
