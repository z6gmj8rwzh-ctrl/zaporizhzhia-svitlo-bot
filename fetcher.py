"""Async multi-source schedule fetcher prioritizing direct ZOE + fast GitHub/TG mirrors."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from channel_monitor import parse_channel_html
from config import DEFAULT_ZOE_SCHEDULE_URL, DEFAULT_ZOE_TG_URL, KYIV_TZ
from zoe_parser import (
    ParsedDaySchedule,
    build_payload_from_parsed,
    parse_zoe_telegram_posts,
    parse_zoe_website_html,
)

logger = logging.getLogger(__name__)

_GITHUB_SYNC_INTERVAL_WHEN_WEB_OK = 60.0
_ZOE_WEB_TIMEOUT_SECONDS = 3.5
_ZOE_WEB_BACKOFF_FAILURES = 2
_ZOE_WEB_BACKOFF_SECONDS = 300.0


def _parse_last_updated(payload: dict[str, Any]) -> datetime | None:
    raw = payload.get("lastUpdated")
    if isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(KYIV_TZ)
        except ValueError:
            pass
    return None


def _parse_kyiv_label(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.strptime(raw.strip(), fmt).replace(tzinfo=KYIV_TZ)
        except ValueError:
            continue
    return None


def _is_valid_payload(payload: Any) -> bool:
    return (
        isinstance(payload, dict)
        and isinstance(payload.get("fact"), dict)
        and isinstance(payload["fact"].get("data"), dict)
        and len(payload["fact"]["data"]) > 0
    )


def _content_hash(payload: dict[str, Any] | None) -> str:
    if not payload:
        return ""
    core = {
        "data": payload.get("fact", {}).get("data", {}),
        "availability": payload.get("availability", {}),
    }
    blob = json.dumps(core, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def extract_days_from_json(payload: dict[str, Any], source: str = "github") -> dict[str, ParsedDaySchedule]:
    """Convert a canonical JSON payload into per-day ParsedDaySchedule records."""
    days: dict[str, ParsedDaySchedule] = {}
    fact_data = payload.get("fact", {}).get("data", {})
    sched_updates = payload.get("schedule_updates") or {}
    availability = payload.get("availability") or {}
    fallback_upd_str = payload.get("fact", {}).get("update")
    fallback_upd_dt = _parse_kyiv_label(fallback_upd_str)
    payload_ts = _parse_last_updated(payload)

    for day_ts, queues in fact_data.items():
        if not isinstance(queues, dict) or not queues:
            continue
        try:
            day_dt = datetime.fromtimestamp(int(day_ts), tz=KYIV_TZ)
        except (ValueError, OSError):
            continue
        raw_upd = sched_updates.get(day_ts)
        upd_dt = _parse_kyiv_label(raw_upd)
        upd_label = raw_upd if isinstance(raw_upd, str) and raw_upd.strip() else None
        if upd_dt is None and fallback_upd_dt is not None and str(payload.get("fact", {}).get("today")) == str(day_ts):
            upd_dt = fallback_upd_dt
            upd_label = str(fallback_upd_str)
        days[str(day_ts)] = ParsedDaySchedule(
            day_dt=day_dt,
            day_ts=str(day_ts),
            queues=queues,
            updated_at=upd_dt,
            updated_label=upd_label,
            source=source,
            post_id=0,
            no_gpv=(availability.get(str(day_ts)) == "no_gpv"),
            is_update=bool(upd_dt),
            payload_ts=payload_ts,
        )
    return days


def _effective_ts(item: ParsedDaySchedule) -> datetime | None:
    return item.updated_at or item.payload_ts


def should_replace_day(current: ParsedDaySchedule | None, incoming: ParsedDaySchedule) -> bool:
    """Decide whether incoming day schedule is fresher/better than current without freezing or rolling back."""
    if current is None:
        return True

    # Same live official website source
    if current.source == "zoe_web" and incoming.source == "zoe_web":
        if incoming.post_id > current.post_id:
            return True
        if incoming.post_id < current.post_id:
            return False
        if incoming.queues != current.queues or incoming.no_gpv != current.no_gpv:
            return True
        if incoming.updated_at and (current.updated_at is None or incoming.updated_at > current.updated_at):
            return True
        return False

    # Same Telegram channel source
    if current.source == "zoe_tg" and incoming.source == "zoe_tg":
        if incoming.post_id > current.post_id:
            return True
        if incoming.post_id < current.post_id:
            return False
        return incoming.queues != current.queues

    # Official ZOE website vs Telegram channel
    if current.source == "zoe_web" and incoming.source == "zoe_tg":
        if current.updated_at and incoming.updated_at:
            return incoming.updated_at >= current.updated_at + timedelta(seconds=60)
        if current.updated_at is None and not current.is_update and incoming.is_update:
            return True
        return False

    if current.source == "zoe_tg" and incoming.source == "zoe_web":
        if current.updated_at and incoming.updated_at:
            return incoming.updated_at >= current.updated_at - timedelta(seconds=60)
        if current.updated_at is not None and incoming.updated_at is None:
            return False
        if incoming.is_update and not current.is_update:
            return True
        if not current.is_update and not incoming.is_update:
            return True
        return False

    # Direct ZOE source vs GitHub mirror fallback
    if current.source in ("zoe_web", "zoe_tg") and incoming.source == "github":
        if current.updated_at and incoming.updated_at:
            if incoming.updated_at >= current.updated_at + timedelta(seconds=60):
                return True
            return False
        # Initial web/tg post without an explicit update timestamp: allow a timestamped GitHub update
        if current.updated_at is None and incoming.updated_at is not None:
            return True
        if current.updated_at is None and incoming.payload_ts is not None and incoming.queues != current.queues:
            return True
        return False

    if current.source == "github" and incoming.source in ("zoe_web", "zoe_tg"):
        if current.updated_at and incoming.updated_at:
            if incoming.source == "zoe_web":
                return incoming.updated_at >= current.updated_at - timedelta(seconds=60)
            return incoming.updated_at >= current.updated_at + timedelta(seconds=60)
        # Never let a timestamp-less initial post roll back a timestamped GitHub schedule
        if current.updated_at is not None and incoming.updated_at is None:
            return False
        if current.updated_at is None and incoming.updated_at is not None:
            return True
        return incoming.source == "zoe_web" and incoming.queues != current.queues

    # GitHub vs GitHub (milkmann vs yaroslav, or newer commits from the same repo)
    if current.updated_at and incoming.updated_at:
        if incoming.updated_at > current.updated_at:
            return True
        if incoming.updated_at < current.updated_at:
            return False
        # Same update minute: accept if queues changed and incoming scrape timestamp is not older
        if incoming.queues != current.queues or incoming.no_gpv != current.no_gpv:
            if incoming.payload_ts is None or current.payload_ts is None:
                return True
            return incoming.payload_ts >= current.payload_ts
        # Prefer the record that also has a newer payload_ts / label
        if incoming.updated_label and not current.updated_label:
            return True
        return False

    if incoming.updated_at is not None and current.updated_at is None:
        return True
    if current.updated_at is not None and incoming.updated_at is None:
        # e.g. yaroslav updated tomorrow without schedule_updates while payload_ts is strictly newer
        if (
            incoming.payload_ts is not None
            and incoming.payload_ts >= current.updated_at + timedelta(seconds=120)
            and incoming.queues != current.queues
        ):
            return True
        return False

    # Neither has updated_at: compare payload_ts
    cur_eff = _effective_ts(current)
    inc_eff = _effective_ts(incoming)
    if cur_eff and inc_eff:
        if inc_eff > cur_eff:
            return True
        if inc_eff == cur_eff and incoming.queues != current.queues:
            return True
        return False
    return inc_eff is not None and cur_eff is None


class ScheduleFetcher:
    """Fetches Zaporizhzhia outage schedules directly from ZOE web + TG + GitHub mirrors."""

    def __init__(
        self,
        primary_url: str,
        fallback_url: str,
        cache_path: Path,
        zoe_schedule_url: str = DEFAULT_ZOE_SCHEDULE_URL,
        zoe_tg_url: str = DEFAULT_ZOE_TG_URL,
    ) -> None:
        self.primary_url = primary_url
        self.fallback_url = fallback_url
        self.zoe_schedule_url = zoe_schedule_url
        self.zoe_tg_url = zoe_tg_url
        self.cache_path = cache_path
        self._data: dict[str, Any] | None = self._load_disk_cache()
        self._day_cache: dict[str, ParsedDaySchedule] = (
            extract_days_from_json(self._data, source="github") if self._data else {}
        )
        self._first_seen_labels: dict[tuple[str, int], str] = {}
        self._client: httpx.AsyncClient | None = None
        self._last_github_sync: float = 0.0
        self._zoe_web_failures: int = 0
        self._zoe_web_backoff_until: float = 0.0
        self._etags: dict[str, str] = {}
        self._json_cache_by_url: dict[str, dict[str, Any]] = {}

    @property
    def data(self) -> dict[str, Any] | None:
        return self._data

    @property
    def content_version(self) -> str:
        return _content_hash(self._data)

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                    "Accept-Language": "uk-UA,uk;q=0.9,en;q=0.8",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                follow_redirects=True,
                timeout=12.0,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _load_disk_cache(self) -> dict[str, Any] | None:
        if not self.cache_path.is_file():
            return None
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if _is_valid_payload(payload):
                return payload
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read disk cache %s: %s", self.cache_path, exc)
        return None

    def _save_disk_cache(self, payload: dict[str, Any]) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            logger.warning("Failed to save disk cache %s: %s", self.cache_path, exc)

    async def _fetch_text(self, url: str, timeout: float = 10.0) -> str | None:
        if not url:
            return None
        try:
            resp = await self._get_client().get(url, timeout=timeout)
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPError as exc:
            detail = str(exc) or type(exc).__name__
            logger.warning("Failed to fetch %s: %s", url, detail)
            return None

    async def _fetch_json(self, url: str) -> dict[str, Any] | None:
        if not url:
            return None
        req_headers: dict[str, str] = {}
        if url in self._etags:
            req_headers["If-None-Match"] = self._etags[url]
        try:
            resp = await self._get_client().get(url, timeout=10.0, headers=req_headers)
            if resp.status_code == 304 and url in self._json_cache_by_url:
                return self._json_cache_by_url[url]
            resp.raise_for_status()
            payload = resp.json()
            if _is_valid_payload(payload):
                etag = resp.headers.get("etag")
                if etag:
                    self._etags[url] = etag
                self._json_cache_by_url[url] = payload
                return payload
            logger.warning("Invalid schedule payload from %s", url)
        except (httpx.HTTPError, ValueError) as exc:
            detail = str(exc) or type(exc).__name__
            logger.warning("Failed to fetch schedule from %s: %s", url, detail)
        return None

    def _stabilize_label(self, day: ParsedDaySchedule, now_kyiv: datetime) -> ParsedDaySchedule:
        """Keep a stable first-seen timestamp for initial posts without '(оновлено HH:MM)'."""
        if day.updated_label or day.source != "zoe_web":
            return day
        key = (day.day_ts, day.post_id)
        label = self._first_seen_labels.get(key)
        if not label:
            label = now_kyiv.strftime("%d.%m.%Y %H:%M")
            self._first_seen_labels[key] = label
        return ParsedDaySchedule(
            day_dt=day.day_dt,
            day_ts=day.day_ts,
            queues=day.queues,
            updated_at=day.updated_at,
            updated_label=label,
            source=day.source,
            post_id=day.post_id,
            no_gpv=day.no_gpv,
            is_update=day.is_update,
            payload_ts=day.payload_ts,
        )

    def merge_candidates(
        self,
        candidate_maps: list[dict[str, ParsedDaySchedule]],
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Merge parsed day schedules from multiple sources monotonically without freezing or rollback."""
        now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
        today_dt = now_kyiv.replace(hour=0, minute=0, second=0, microsecond=0)
        min_keep_ts = int((today_dt - timedelta(days=2)).timestamp())

        self._day_cache = {
            ts: item for ts, item in self._day_cache.items() if int(ts) >= min_keep_ts
        }

        updated_any = False
        for day_map in candidate_maps:
            for day_ts, raw_item in day_map.items():
                if int(day_ts) < min_keep_ts:
                    continue
                item = self._stabilize_label(raw_item, now_kyiv)
                current = self._day_cache.get(day_ts)
                if should_replace_day(current, item):
                    changed_hours = current is None or current.queues != item.queues
                    self._day_cache[day_ts] = item
                    updated_any = True
                    if changed_hours:
                        logger.info(
                            "Schedule updated for %s via %s (updated=%s)",
                            item.day_dt.strftime("%Y-%m-%d"),
                            item.source,
                            item.updated_label or "n/a",
                        )

        if not self._day_cache:
            return self._data

        new_payload = build_payload_from_parsed(self._day_cache, now=now_kyiv)
        if not new_payload:
            return self._data

        if self._data is None or updated_any or _content_hash(new_payload) != _content_hash(self._data):
            self._data = new_payload
            self._save_disk_cache(new_payload)
        return self._data

    async def refresh(self) -> dict[str, Any] | None:
        """Fetch latest schedule from all reachable sources in parallel with smart zoe.com.ua backoff."""
        now_kyiv = datetime.now(KYIV_TZ)
        now_mono = time.monotonic()

        try_zoe_web = bool(self.zoe_schedule_url) and (now_mono >= self._zoe_web_backoff_until)
        # When zoe.com.ua is backed off (e.g. geo-blocked on EU cloud), poll GitHub mirrors on EVERY tick!
        sync_github = (
            self._data is None
            or not try_zoe_web
            or self._zoe_web_failures > 0
            or (now_mono - self._last_github_sync) >= _GITHUB_SYNC_INTERVAL_WHEN_WEB_OK
        )

        async def _noop() -> None:
            return None

        tasks: list[Any] = [
            self._fetch_text(self.zoe_schedule_url, timeout=_ZOE_WEB_TIMEOUT_SECONDS) if try_zoe_web else _noop(),
            self._fetch_text(self.zoe_tg_url, timeout=8.0),
        ]
        if sync_github:
            tasks.append(self._fetch_json(self.primary_url))
            tasks.append(self._fetch_json(self.fallback_url))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        zoe_html = results[0] if isinstance(results[0], str) else None
        tg_html = results[1] if isinstance(results[1], str) else None

        if try_zoe_web:
            if zoe_html:
                self._zoe_web_failures = 0
                self._zoe_web_backoff_until = 0.0
            else:
                self._zoe_web_failures += 1
                if self._zoe_web_failures >= _ZOE_WEB_BACKOFF_FAILURES:
                    self._zoe_web_backoff_until = now_mono + _ZOE_WEB_BACKOFF_SECONDS
                    logger.warning(
                        "zoe.com.ua failed %d times in a row; backing off for %ds and polling mirrors every tick.",
                        self._zoe_web_failures,
                        int(_ZOE_WEB_BACKOFF_SECONDS),
                    )

        candidate_maps: list[dict[str, ParsedDaySchedule]] = []
        if zoe_html:
            web_days = parse_zoe_website_html(zoe_html, now=now_kyiv)
            if web_days:
                candidate_maps.append(web_days)
        if tg_html:
            tg_posts = parse_channel_html("Zaporizhzhyaoblenergo_news", "@Zaporizhzhyaoblenergo_news", tg_html)
            tg_days = parse_zoe_telegram_posts(tg_posts, now=now_kyiv)
            if tg_days:
                candidate_maps.append(tg_days)

        # If zoe_web just failed and we hadn't included GitHub in this tick yet, fetch GitHub immediately
        if not zoe_html and not sync_github:
            gh_results = await asyncio.gather(
                self._fetch_json(self.primary_url),
                self._fetch_json(self.fallback_url),
                return_exceptions=True,
            )
            sync_github = True
        else:
            gh_results = results[2:] if sync_github else []

        if sync_github:
            self._last_github_sync = now_mono
            gh_payloads = [r for r in gh_results if isinstance(r, dict)]
            gh_payloads.sort(key=lambda p: _parse_last_updated(p) or datetime.min.replace(tzinfo=KYIV_TZ))
            for payload in gh_payloads:
                candidate_maps.append(extract_days_from_json(payload, source="github"))

        if not candidate_maps:
            return self._data

        return self.merge_candidates(candidate_maps, now=now_kyiv)
