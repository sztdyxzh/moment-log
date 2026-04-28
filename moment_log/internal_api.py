from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from moment_log.config import Settings
from moment_log.service import MomentService


_server_lock = threading.Lock()
_server_started = False


def ensure_internal_api_server(settings: Settings) -> None:
    global _server_started
    if _server_started:
        return
    with _server_lock:
        if _server_started:
            return
        server = ThreadingHTTPServer((settings.internal_api_host, settings.internal_api_port), _make_handler(settings))
        thread = threading.Thread(target=server.serve_forever, daemon=True, name="moment-log-internal-api")
        thread.start()
        _server_started = True


def _make_handler(settings: Settings):
    service = MomentService(settings)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/reverse-geocode":
                self._write_json(404, {"ok": False, "message": "not found"})
                return
            params = parse_qs(parsed.query)
            try:
                lng = float(params.get("lng", [""])[0])
                lat = float(params.get("lat", [""])[0])
            except ValueError:
                self._write_json(400, {"ok": False, "message": "坐标格式无效，可手动填写"})
                return

            place_name, message = service.reverse_geocode_amap(lng, lat)
            if place_name:
                self._write_json(200, {"ok": True, "place_name": place_name, "message": "已自动获取当前位置和地点名称"})
                return
            self._write_json(200, {"ok": False, "place_name": None, "message": message or "地点名称自动解析失败，可手动填写"})

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def _write_json(self, status: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

    return Handler
