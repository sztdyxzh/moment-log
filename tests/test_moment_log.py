from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from moment_log.config import Settings
from moment_log.models import CreateEntryPayload, CreateMediaPayload
from moment_log.service import MomentService


def make_settings(root: Path) -> Settings:
    return Settings(
        data_root=root,
        sqlite_db_path=root / "metadata" / "moment_log.sqlite3",
        amap_web_service_key="test-key",
        internal_api_port=8765,
        ui_host="127.0.0.1",
        ui_port=8501,
        log_level="ERROR",
    )


class MomentLogTests(unittest.TestCase):
    def test_create_search_timeline_and_map(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = make_settings(Path(tmp))
            service = MomentService(settings)

            entry = service.create_entry(
                CreateEntryPayload(
                    text="在上海吃了一碗很好吃的面",
                    captured_at="2026-04-27T20:15:00+08:00",
                    timezone="Asia/Shanghai",
                    place_name="上海 静安寺",
                    latitude=31.223121,
                    longitude=121.445144,
                    media_items=[
                        CreateMediaPayload(file_name="meal.jpg", content=b"\xff\xd8\xff\xd9", mime_type="image/jpeg")
                    ],
                )
            )

            self.assertEqual(len(entry.media_items), 1)
            self.assertTrue(Path(entry.media_items[0].storage_path).exists())

            results = service.store.list_entries(query="上海 面", media_type="image", limit=10)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].entry_id, entry.entry_id)

            timeline = service.store.timeline()
            self.assertEqual(timeline[0].day, "2026-04-27")
            self.assertEqual(timeline[0].entry_count, 1)
            self.assertEqual(service.store.count_timeline_months(), 1)
            month_buckets = service.store.timeline_months(limit=12, offset=0)
            self.assertEqual(month_buckets[0].month, "2026-04")
            self.assertEqual(month_buckets[0].active_days, 1)
            day_buckets = service.store.list_timeline_days("2026-04", limit=12, offset=0)
            self.assertEqual(day_buckets[0].day, "2026-04-27")
            self.assertEqual(service.store.get_timeline_day_bucket("2026-04-27").entry_count, 1)

            points = service.store.map_points()
            self.assertEqual(points[0].place_name, "上海 静安寺")
            self.assertEqual(points[0].entry_count, 1)

    def test_reject_multiple_videos_in_single_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = make_settings(Path(tmp))
            service = MomentService(settings)

            with self.assertRaises(ValueError):
                service.create_entry(
                    CreateEntryPayload(
                        text="video burst",
                        captured_at="2026-04-27T20:15:00+08:00",
                        timezone="Asia/Shanghai",
                        media_items=[
                            CreateMediaPayload(file_name="a.mp4", content=b"aaa", mime_type="video/mp4"),
                            CreateMediaPayload(file_name="b.mov", content=b"bbb", mime_type="video/quicktime"),
                        ],
                    )
                )

    def test_soft_delete_restore_and_purge_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = make_settings(Path(tmp))
            service = MomentService(settings)
            entry = service.create_entry(
                CreateEntryPayload(
                    text="待删除记录",
                    captured_at="2026-04-27T20:15:00+08:00",
                    timezone="Asia/Shanghai",
                    media_items=[
                        CreateMediaPayload(file_name="cleanup.jpg", content=b"\xff\xd8\xff\xd9", mime_type="image/jpeg")
                    ],
                )
            )
            media_path = Path(entry.media_items[0].storage_path)
            self.assertTrue(media_path.exists())

            deleted = service.delete_entry(entry.entry_id)

            self.assertTrue(deleted)
            self.assertTrue(media_path.exists())
            self.assertEqual(service.store.count_entries(), 0)
            deleted_entries = service.store.list_entries(deleted_mode="deleted")
            self.assertEqual(len(deleted_entries), 1)
            self.assertIsNotNone(deleted_entries[0].deleted_at)

            restored = service.restore_entry(entry.entry_id)
            self.assertTrue(restored)
            self.assertEqual(service.store.count_entries(), 1)

            deleted_again = service.delete_entry(entry.entry_id)
            self.assertTrue(deleted_again)
            purged = service.purge_entry(entry.entry_id)
            self.assertTrue(purged)
            self.assertFalse(media_path.exists())
            self.assertEqual(service.store.count_entries(), 0)

    def test_reverse_geocode_uses_formatted_address(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = make_settings(Path(tmp))
            service = MomentService(settings)
            payload = '{"status":"1","regeocode":{"formatted_address":"上海市静安区静安寺"}}'.encode("utf-8")

            class FakeResponse:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

                def read(self):
                    return payload

            with patch("moment_log.service.urlopen", return_value=FakeResponse()) as mocked:
                place_name, message = service.reverse_geocode_amap(121.445144, 31.223121)

            self.assertEqual(place_name, "上海市静安区静安寺")
            self.assertIsNone(message)
            request = mocked.call_args.args[0]
            self.assertIn("location=121.445144%2C31.223121", request.full_url)
            self.assertNotIn("test-key", message or "")

    def test_reverse_geocode_missing_key_does_not_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(
                data_root=Path(tmp),
                sqlite_db_path=Path(tmp) / "metadata" / "moment_log.sqlite3",
                amap_web_service_key=None,
                internal_api_port=8765,
                ui_host="127.0.0.1",
                ui_port=8501,
                log_level="ERROR",
            )
            service = MomentService(settings)

            place_name, message = service.reverse_geocode_amap(121.445144, 31.223121)

            self.assertIsNone(place_name)
            self.assertEqual(message, "未配置高德 Key，已仅保存经纬度")

    def test_reverse_geocode_falls_back_to_address_components(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = make_settings(Path(tmp))
            service = MomentService(settings)
            payload = (
                '{"status":"1","regeocode":{"addressComponent":{"province":"上海市","city":"","district":"静安区",'
                '"streetNumber":{"street":"南京西路","number":"1038"}}}}'
            ).encode("utf-8")

            class FakeResponse:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

                def read(self):
                    return payload

            with patch("moment_log.service.urlopen", return_value=FakeResponse()):
                place_name, message = service.reverse_geocode_amap(121.445144, 31.223121)

            self.assertEqual(place_name, "上海市 静安区 南京西路 1038")
            self.assertIsNone(message)
