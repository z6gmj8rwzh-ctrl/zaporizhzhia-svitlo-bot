"""Embedded zero-dependency HTTP server hosting the Telegram Mini App air-defense game & leaderboard API."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlparse

from storage import Storage

logger = logging.getLogger(__name__)

_WEBAPP_HTML_PATH = Path(__file__).resolve().parent / "webapp" / "game.html"
_MAX_INIT_DATA_AGE_SECONDS = 86400


def verify_telegram_webapp_init_data(
    init_data: str,
    bot_token: str,
    *,
    now_ts: int | None = None,
) -> dict[str, Any] | None:
    """Validate Telegram WebApp initData HMAC-SHA256 signature and return verified user dict."""
    if not init_data or not bot_token:
        return None
    pairs = parse_qsl(init_data, keep_blank_values=True)
    if not pairs:
        return None

    data_map: dict[str, str] = {}
    received_hash = ""
    for k, v in pairs:
        if k == "hash":
            received_hash = v
        else:
            data_map[k] = v
    if not received_hash:
        return None

    check_string = "\n".join(f"{k}={data_map[k]}" for k in sorted(data_map.keys()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        return None

    try:
        auth_date = int(data_map.get("auth_date", "0"))
    except ValueError:
        return None
    ref_ts = int(now_ts if now_ts is not None else time.time())
    if auth_date <= 0 or abs(ref_ts - auth_date) > _MAX_INIT_DATA_AGE_SECONDS:
        return None

    raw_user = data_map.get("user")
    if not raw_user:
        return None
    try:
        user_obj = json.loads(raw_user)
    except json.JSONDecodeError:
        return None
    if not isinstance(user_obj, dict) or not isinstance(user_obj.get("id"), int):
        return None
    return user_obj


def format_player_name(user_obj: dict[str, Any]) -> str:
    username = str(user_obj.get("username") or "").strip()
    if username:
        return f"@{username}"[:28]
    first = str(user_obj.get("first_name") or "").strip()
    last = str(user_obj.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    return (full or f"Player {str(user_obj['id'])[-4:]}")[:28]


def _is_plausible_score(score: int, wave: int, kills: int) -> bool:
    if score < 0 or score > 5_000_000:
        return False
    if wave < 1 or wave > 999:
        return False
    if kills < 0 or kills > 50_000:
        return False
    # Max per kill: FAB-3000(650)*hardcore(1.5)*combo(6) + multi-kill(120*6) = 6570 -> generous 7200 headroom.
    # Cumulative wave clear bonus grows quadratically: sum(150*w + 225) = 75*w*(w+1) + 225*w.
    max_possible = kills * 7200 + 200 * wave * (wave + 1) + 750 * wave + 5000
    return score <= max_possible


class _FastThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer without slow reverse-DNS socket.getfqdn() in server_bind()."""

    allow_reuse_address = True
    daemon_threads = True

    def server_bind(self) -> None:
        from socketserver import TCPServer

        TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


class GameWebServer:
    """Thread-safe background HTTP server serving /game and /api/game/* endpoints."""

    def __init__(self, storage: Storage, bot_token: str, port: int = 8080, host: str = "0.0.0.0") -> None:
        self.storage = storage
        self.bot_token = bot_token
        self.port = port
        self.host = host
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        storage = self.storage
        bot_token = self.bot_token

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: object) -> None:
                logger.debug("GameWebServer: " + format, *args)

            def _send_bytes(self, status: int, body: bytes, content_type: str, cache_ctrl: str = "no-store") -> None:
                self.close_connection = True
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", cache_ctrl)
                self.send_header("Connection", "close")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def _send_json(self, status: int, data: dict[str, Any]) -> None:
                raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self._send_bytes(status, raw, "application/json; charset=utf-8")

            def do_HEAD(self) -> None:
                self.close_connection = True
                path = urlparse(self.path).path
                if path in ("/", "/game", "/health"):
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", "0")
                    self.send_header("Connection", "close")
                    self.end_headers()
                else:
                    self.send_response(HTTPStatus.NOT_FOUND)
                    self.send_header("Content-Length", "0")
                    self.send_header("Connection", "close")
                    self.end_headers()

            def do_GET(self) -> None:
                path = urlparse(self.path).path
                if path == "/health":
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if path in ("/", "/game"):
                    if not _WEBAPP_HTML_PATH.is_file():
                        self._send_bytes(HTTPStatus.NOT_FOUND, b"Game asset not found", "text/plain; charset=utf-8")
                        return
                    html_bytes = _WEBAPP_HTML_PATH.read_bytes()
                    self._send_bytes(
                        HTTPStatus.OK,
                        html_bytes,
                        "text/html; charset=utf-8",
                        cache_ctrl="no-cache",
                    )
                    return

                if path == "/api/game/leaderboard":
                    try:
                        board = storage.get_game_leaderboard(limit=15)
                        items = [
                            {
                                "rank": idx,
                                "name": rec.display_name,
                                "score": rec.best_score,
                                "wave": rec.best_wave,
                                "kills": rec.best_kills,
                            }
                            for idx, rec in enumerate(board, start=1)
                        ]
                        self._send_json(HTTPStatus.OK, {"ok": True, "leaderboard": items})
                    except Exception as exc:
                        logger.warning("Failed to load game leaderboard: %s", exc)
                        self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "db_error"})
                    return

                self._send_bytes(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain; charset=utf-8")

            def do_POST(self) -> None:
                path = urlparse(self.path).path
                if path != "/api/game/score":
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                    return

                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = 0
                if length <= 0 or length > 16_384:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_length"})
                    return

                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"})
                    return
                if not isinstance(payload, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_payload"})
                    return

                init_data = str(payload.get("initData") or "")
                user_obj = verify_telegram_webapp_init_data(init_data, bot_token)
                if not user_obj:
                    logger.warning("Rejected game score: invalid_auth (initData_len=%d)", len(init_data))
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "invalid_auth"})
                    return

                try:
                    score = int(payload.get("score", 0))
                    wave = int(payload.get("wave", 1))
                    kills = int(payload.get("kills", 0))
                except (TypeError, ValueError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_numbers"})
                    return

                if not _is_plausible_score(score, wave, kills):
                    logger.warning(
                        "Rejected game score: implausible_score user=%s score=%d wave=%d kills=%d",
                        user_obj.get("id"),
                        score,
                        wave,
                        kills,
                    )
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "implausible_score"})
                    return

                try:
                    chat_id = int(user_obj["id"])
                    name = format_player_name(user_obj)
                    is_record, rec, rank = storage.record_game_score(chat_id, name, score, wave, kills)
                    logger.info(
                        "Saved game score: user=%s (%s) score=%d wave=%d kills=%d best=%d rank=#%d new_record=%s",
                        chat_id,
                        name,
                        score,
                        wave,
                        kills,
                        rec.best_score,
                        rank,
                        is_record,
                    )
                    board = storage.get_game_leaderboard(limit=15)
                    items = [
                        {
                            "rank": idx,
                            "name": item.display_name,
                            "score": item.best_score,
                            "wave": item.best_wave,
                            "kills": item.best_kills,
                            "is_me": item.chat_id == chat_id,
                        }
                        for idx, item in enumerate(board, start=1)
                    ]
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "is_new_record": is_record,
                            "best_score": rec.best_score,
                            "best_wave": rec.best_wave,
                            "rank": rank,
                            "leaderboard": items,
                        },
                    )
                except Exception as exc:
                    logger.warning("Failed to record game score: %s", exc)
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "db_error"})

        self._server = _FastThreadingHTTPServer((self.host, self.port), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, name="game_web_server", daemon=True)
        self._thread.start()
        logger.info("Mini App web server listening on http://%s:%d/game", self.host, self.port)

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
