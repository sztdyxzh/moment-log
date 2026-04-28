from __future__ import annotations

import argparse
from pathlib import Path

from moment_log.config import get_settings
from moment_log.service import MomentService
from moment_log.utils import configure_logging


def init_command() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = MomentService(settings)
    service.initialize()
    entries, media = service.store.counts()
    print(f"entries={entries}\tmedia_items={media}\troot={settings.data_root}")


def add_command(
    text: str,
    images: list[str],
    video: str | None,
    place_name: str | None,
    latitude: float | None,
    longitude: float | None,
    captured_at: str | None,
    timezone_name: str | None,
    source_device: str,
) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = MomentService(settings)
    file_paths = [Path(path) for path in images]
    if video:
        file_paths.append(Path(video))
    entry = service.create_entry_from_files(
        text=text,
        file_paths=file_paths,
        place_name=place_name,
        latitude=latitude,
        longitude=longitude,
        captured_at=captured_at,
        timezone_name=timezone_name,
        source_device=source_device,
    )
    print(
        "\t".join(
            [
                f"entry_id={entry.entry_id}",
                f"captured_at={entry.captured_at}",
                f"place_name={entry.place_name or ''}",
                f"media_count={len(entry.media_items)}",
            ]
        )
    )


def search_command(
    query: str,
    date_from: str | None,
    date_to: str | None,
    place: str,
    media_type: str,
    limit: int,
) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = MomentService(settings)
    results = service.store.list_entries(
        query=query,
        date_from=date_from,
        date_to=date_to,
        place=place,
        media_type=media_type,
        limit=limit,
    )
    for entry in results:
        print(
            "\t".join(
                [
                    f"entry_id={entry.entry_id}",
                    f"captured_at={entry.captured_at}",
                    f"place_name={entry.place_name or ''}",
                    f"media_count={len(entry.media_items)}",
                    f"text={entry.text.replace(chr(9), ' ').replace(chr(10), ' ')}",
                ]
            )
        )


def stats_command() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = MomentService(settings)
    service.initialize()
    entries, media = service.store.counts()
    print(f"entries={entries}\tmedia_items={media}")


def edit_command(
    entry_id: str,
    text: str | None,
    place_name: str | None,
    latitude: float | None,
    longitude: float | None,
    captured_at: str | None,
    source_device: str | None,
) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    service = MomentService(settings)
    entry = service.store.get_entry(entry_id)
    if not entry:
        print(f"entry not found: {entry_id}")
        return
    updated = service.update_entry(
        entry_id=entry_id,
        text=text if text is not None else entry.text,
        place_name=place_name if place_name is not None else entry.place_name,
        latitude=latitude if latitude is not None else entry.latitude,
        longitude=longitude if longitude is not None else entry.longitude,
        captured_at=captured_at if captured_at is not None else entry.captured_at,
        source_device=source_device if source_device is not None else entry.source_device,
    )
    if updated:
        print(f"updated: {entry_id}")
    else:
        print(f"update failed: {entry_id}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m moment_log")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("init", help="Initialize local data folders and SQLite tables.")

    add_parser = subparsers.add_parser("add", help="Create a new moment entry.")
    add_parser.add_argument("text")
    add_parser.add_argument("--image", action="append", default=[], help="Image file path. Repeatable.")
    add_parser.add_argument("--video", default=None, help="Optional single video file path.")
    add_parser.add_argument("--place", default=None)
    add_parser.add_argument("--lat", type=float, default=None)
    add_parser.add_argument("--lon", type=float, default=None)
    add_parser.add_argument("--captured-at", default=None)
    add_parser.add_argument("--timezone", default=None)
    add_parser.add_argument("--source-device", default="cli")

    edit_parser = subparsers.add_parser("edit", help="Edit an existing moment entry.")
    edit_parser.add_argument("entry_id")
    edit_parser.add_argument("--text", default=None, help="New text for the entry.")
    edit_parser.add_argument("--place", default=None)
    edit_parser.add_argument("--lat", type=float, default=None)
    edit_parser.add_argument("--lon", type=float, default=None)
    edit_parser.add_argument("--captured-at", default=None)
    edit_parser.add_argument("--source-device", default=None)

    search_parser = subparsers.add_parser("search", help="Search moment entries.")
    search_parser.add_argument("query", nargs="?", default="")
    search_parser.add_argument("--date-from", default=None)
    search_parser.add_argument("--date-to", default=None)
    search_parser.add_argument("--place", default="")
    search_parser.add_argument("--media-type", choices=["all", "text_only", "image", "video"], default="all")
    search_parser.add_argument("--limit", type=int, default=50)

    subparsers.add_parser("stats", help="Print entry and media counts.")
    args = parser.parse_args()

    if args.command == "init":
        init_command()
        return
    if args.command == "add":
        add_command(
            text=args.text,
            images=args.image,
            video=args.video,
            place_name=args.place,
            latitude=args.lat,
            longitude=args.lon,
            captured_at=args.captured_at,
            timezone_name=args.timezone,
            source_device=args.source_device,
        )
        return
    if args.command == "search":
        search_command(
            query=args.query,
            date_from=args.date_from,
            date_to=args.date_to,
            place=args.place,
            media_type=args.media_type,
            limit=args.limit,
        )
        return
    if args.command == "edit":
        edit_command(
            entry_id=args.entry_id,
            text=args.text,
            place_name=args.place,
            latitude=args.lat,
            longitude=args.lon,
            captured_at=args.captured_at,
            source_device=args.source_device,
        )
        return
    if args.command == "stats":
        stats_command()
        return
    parser.print_help()


if __name__ == "__main__":
    main()

