"""Async multi-source schedule fetcher prioritizing direct ZOE + checkenergy + zero-CDN GitHub/TG mirrors."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from channel_monitor import parse_channel_html
from config import DEFAULT_CHECKENERGY_URL, DEFAULT_ZOE_SCHEDULE_URL, DEFAULT_ZOE_TG_URL, KYIV_TZ
from schedule import QUEUES, calc_day_off_minutes
from zoe_parser import (
    ParsedDaySchedule,
    _all_yes_hours,
    build_payload_from_parsed,
    parse_checkenergy_json,
    parse_checkenergy_outlook,
    parse_zoe_telegram_posts,
    parse_zoe_website_html,
)

logger = logging.getLogger(__name__)

_GITHUB_SYNC_INTERVAL_WHEN_WEB_OK = 60.0
_GITHUB_INFO_REFS_MIN_INTERVAL = 10.0
_TG_SYNC_INTERVAL_SECONDS = 15.0
_ZOE_WEB_TIMEOUT_SECONDS = 2.5
_ZOE_WEB_BACKOFF_STEPS = (60.0, 300.0, 1800.0, 3600.0)
_CHECKENERGY_TIMEOUT_SECONDS = 6.0
_CHECKENERGY_BACKOFF_STEPS = (15.0, 30.0, 60.0, 120.0)
_INFO_REFS_BACKOFF_SECONDS = 60.0

_RAW_GITHUB_RE = re.compile(
    r"^https://raw\.githubusercontent\.com/(?P<repo>[^/]+/[^/]+)/(?:refs/heads/)?(?P<branch>[^/]+)/(?P<path>.+)$"
)


def parse_github_raw_url(url: str) -> tuple[str, str, str] | None:
    """Parse a raw.githubusercontent.com URL into (owner/repo, branch, file_path)."""
    m = _RAW_GITHUB_RE.match((url or "").strip())
    if not m:
        return None
    return m.group("repo"), m.group("branch"), m.group("path")


def extract_git_ref_sha(info_refs_text: str, branch: str) -> str | None:
    """Extract the 40-hex commit SHA for refs/heads/<branch> from Git Smart-HTTP info/refs output."""
    if not info_refs_text or not branch:
        return None
    m = re.search(
        rf"(?:^|\n|0000)[0-9a-f]{{4}}([0-9a-f]{{40}}) refs/heads/{re.escape(branch)}(?:\x00|\r?\n|$)",
        info_refs_text,
    )
    return m.group(1) if m else None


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


def _sanitize_update_dt(
    upd_dt: datetime | None,
    ref_dt: datetime,
) -> tuple[datetime | None, str | None]:
    """Fix mirror date-rollover typos (e.g. '22.12 23:45' published at '22.12 00:05')."""
    if upd_dt is None:
        return None, None
    ceiling = ref_dt + timedelta(minutes=15)
    if upd_dt > ceiling:
        shifted = upd_dt - timedelta(days=1)
        if shifted <= ceiling:
            return shifted, shifted.strftime("%d.%m.%Y %H:%M")
        clamped = ref_dt.replace(second=0, microsecond=0)
        return clamped, clamped.strftime("%d.%m.%Y %H:%M")
    return upd_dt, upd_dt.strftime("%d.%m.%Y %H:%M")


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


def extract_days_from_json(
    payload: dict[str, Any],
    source: str = "github",
    now: datetime | None = None,
) -> dict[str, ParsedDaySchedule]:
    """Convert a canonical JSON payload into per-day ParsedDaySchedule records."""
    days: dict[str, ParsedDaySchedule] = {}
    fact_data = payload.get("fact", {}).get("data", {})
    sched_updates = payload.get("schedule_updates") or {}
    availability = payload.get("availability") or {}
    fallback_upd_str = payload.get("fact", {}).get("update")
    raw_fallback_dt = _parse_kyiv_label(fallback_upd_str)
    payload_ts = _parse_last_updated(payload)
    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)

    # Use payload_ts (capped at now_kyiv + 5m) as reference time so future date typos get fixed
    ref_dt = payload_ts if (payload_ts is not None and payload_ts <= now_kyiv + timedelta(minutes=5)) else now_kyiv
    fact_today = str(payload.get("fact", {}).get("today") or "")

    for day_ts, raw_queues in fact_data.items():
        if not isinstance(raw_queues, dict) or not raw_queues:
            continue
        if availability.get(str(day_ts)) == "unpublished":
            continue
        try:
            day_dt = datetime.fromtimestamp(int(day_ts), tz=KYIV_TZ)
        except (ValueError, OSError):
            continue

        # Mirrors like yaroslav2901 omit queues that have no outages for the day.
        # Backfill omitted canonical queues with all-day light so no queue falsely shows "no data".
        present_canonical = {q: raw_queues[q] for q in QUEUES if isinstance(raw_queues.get(q), dict)}
        if not present_canonical:
            continue
        queues: dict[str, dict[str, str]] = {
            q: present_canonical.get(q) or _all_yes_hours() for q in QUEUES
        }

        raw_upd = sched_updates.get(day_ts)
        raw_upd_dt = _parse_kyiv_label(raw_upd)
        if raw_upd_dt is not None:
            upd_dt, upd_label = _sanitize_update_dt(raw_upd_dt, ref_dt)
        elif raw_fallback_dt is not None and (
            fact_today == str(day_ts)
            or (raw_fallback_dt.date() == day_dt.date() and day_dt.date() > ref_dt.date())
        ):
            upd_dt, upd_label = _sanitize_update_dt(raw_fallback_dt, ref_dt)
        else:
            upd_dt, upd_label = None, None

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


def _mirror_rank(item: ParsedDaySchedule) -> tuple[int, datetime, int, datetime]:
    """Strict total-order rank for structured mirrors (checkenergy, github) so A -> B -> A cycles are impossible."""
    epoch = datetime.min.replace(tzinfo=KYIV_TZ)
    p_ts = item.payload_ts or epoch
    # Prefer checkenergy on an exact timestamp tie because it updates directly from ZOE with zero CDN cache.
    source_pref = 1 if item.source == "checkenergy" else 0
    if item.updated_at is not None:
        return (1, item.updated_at, source_pref, p_ts)
    return (0, p_ts, source_pref, p_ts)


def _effective_ts(item: ParsedDaySchedule) -> datetime | None:
    return item.updated_at or item.payload_ts


def should_replace_day(current: ParsedDaySchedule | None, incoming: ParsedDaySchedule) -> bool:
    """Monotonic, cycle-free decision on whether incoming schedule should replace current."""
    if current is None:
        return True

    # 1. Same live official website source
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

    # 2. Same Telegram channel source
    if current.source == "zoe_tg" and incoming.source == "zoe_tg":
        if incoming.post_id > current.post_id:
            return True
        if incoming.post_id < current.post_id:
            return False
        return incoming.queues != current.queues

    # 3. Structured mirrors: checkenergy / GitHub (strict total order on sanitized update time, source, payload_ts)
    if current.source in ("checkenergy", "github") and incoming.source in ("checkenergy", "github"):
        cur_rank = _mirror_rank(current)
        inc_rank = _mirror_rank(incoming)
        if inc_rank > cur_rank:
            return True
        if inc_rank == cur_rank and incoming.updated_label and not current.updated_label:
            return True
        return False

    # 4. Official ZOE website / structured mirrors vs Telegram channel
    # Telegram channel often reposts schedules 10-45 min late without 'оновлено' and skips daytime edits.
    if current.source in ("zoe_web", "checkenergy", "github") and incoming.source == "zoe_tg":
        if not incoming.is_update:
            return False
        cur_ts = _effective_ts(current)
        inc_ts = _effective_ts(incoming)
        if cur_ts is None:
            return inc_ts is not None
        if inc_ts is None:
            return False
        return inc_ts >= cur_ts + timedelta(minutes=2) and incoming.queues != current.queues

    if current.source == "zoe_tg" and incoming.source in ("zoe_web", "checkenergy", "github"):
        cur_ts = _effective_ts(current)
        inc_ts = _effective_ts(incoming)
        if cur_ts is None:
            return True
        if inc_ts is None:
            return incoming.source == "zoe_web" and incoming.is_update
        # Direct ZOE web/mirrors are authoritative; allow takeover if equal/newer (within 60s)
        return inc_ts >= cur_ts - timedelta(seconds=60)

    # 5. Official ZOE website vs structured mirrors (checkenergy / GitHub)
    if current.source == "zoe_web" and incoming.source in ("checkenergy", "github"):
        if current.updated_at and incoming.updated_at:
            return incoming.updated_at >= current.updated_at + timedelta(seconds=60)
        if current.updated_at is None and incoming.updated_at is not None:
            return True
        return False

    if current.source in ("checkenergy", "github") and incoming.source == "zoe_web":
        if current.updated_at and incoming.updated_at:
            return incoming.updated_at >= current.updated_at - timedelta(seconds=60)
        if current.updated_at is not None and incoming.updated_at is None:
            return False
        if current.updated_at is None and incoming.updated_at is not None:
            return True
        return incoming.queues != current.queues

    return False


class ScheduleFetcher:
    """Fetches Zaporizhzhia outage schedules from ZOE web + checkenergy API + zero-CDN GitHub + TG."""

    def __init__(
        self,
        primary_url: str,
        fallback_url: str,
        cache_path: Path,
        zoe_schedule_url: str = DEFAULT_ZOE_SCHEDULE_URL,
        zoe_tg_url: str = DEFAULT_ZOE_TG_URL,
        checkenergy_url: str = DEFAULT_CHECKENERGY_URL,
    ) -> None:
        self.primary_url = primary_url
        self.fallback_url = fallback_url
        self.zoe_schedule_url = zoe_schedule_url
        self.zoe_tg_url = zoe_tg_url
        self.checkenergy_url = checkenergy_url
        self.cache_path = cache_path
        self._data: dict[str, Any] | None = self._load_disk_cache()
        self._content_version: str = _content_hash(self._data)
        self._day_cache: dict[str, ParsedDaySchedule] = (
            extract_days_from_json(self._data, source="github") if self._data else {}
        )
        self._first_seen_labels: dict[tuple[str, int], str] = {}
        self._client: httpx.AsyncClient | None = None
        self._last_github_sync: float = 0.0
        self._last_tg_sync: float = 0.0
        self._zoe_web_failures: int = 0
        self._zoe_web_backoff_until: float = 0.0
        self._checkenergy_failures: int = 0
        self._checkenergy_backoff_until: float = 0.0
        self._last_checkenergy_bytes: bytes | None = None
        self._checkenergy_days_cache: dict[str, ParsedDaySchedule] = {}
        self._outlook: dict[str, Any] | None = (
            self._data.get("outlook") if isinstance(self._data, dict) and isinstance(self._data.get("outlook"), dict) else None
        )
        self._etags: dict[str, str] = {}
        self._json_cache_by_url: dict[str, dict[str, Any]] = {}
        self._github_shas: dict[str, str] = {}
        self._info_refs_backoff_until: dict[str, float] = {}
        self._last_built_date: date | None = None
        self._pending_live_stats: dict[tuple[str, str], tuple[int, int]] = {}
        self._pending_backfill_stats: dict[tuple[str, str], tuple[int, int]] = {}
        self._flushed_live_stats: dict[tuple[str, str], tuple[int, int]] = {}
        self._flushed_backfill_days: set[str] = set()

    @property
    def data(self) -> dict[str, Any] | None:
        return self._data

    @property
    def content_version(self) -> str:
        return self._content_version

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
            tmp_path = self.cache_path.with_suffix(f"{self.cache_path.suffix}.tmp")
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_path, self.cache_path)
        except OSError as exc:
            logger.warning("Failed to save disk cache %s: %s", self.cache_path, exc)

    async def _fetch_text(self, url: str, timeout: float = 8.0) -> str | None:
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

    def _accept_json_for_url(self, url: str, payload: dict[str, Any], etag: str | None = None) -> dict[str, Any]:
        """Reject stale Fastly CDN edge responses whose lastUpdated is older than already cached."""
        prev = self._json_cache_by_url.get(url)
        if prev is not None:
            prev_ts = _parse_last_updated(prev)
            inc_ts = _parse_last_updated(payload)
            if prev_ts is not None and inc_ts is not None and inc_ts < prev_ts:
                logger.debug(
                    "Ignoring stale CDN response from %s (%s < %s)",
                    url,
                    inc_ts.isoformat(),
                    prev_ts.isoformat(),
                )
                return prev
        if etag:
            self._etags[url] = etag
        self._json_cache_by_url[url] = payload
        return payload

    async def _fetch_json_direct(self, url: str) -> tuple[dict[str, Any] | None, bool]:
        """Direct ETag/304 JSON fetch (used for non-GitHub URLs or fallback when info/refs fails)."""
        if not url:
            return None, False
        req_headers: dict[str, str] = {}
        if url in self._etags:
            req_headers["If-None-Match"] = self._etags[url]
        try:
            resp = await self._get_client().get(url, timeout=10.0, headers=req_headers)
            if resp.status_code == 304 and url in self._json_cache_by_url:
                return self._json_cache_by_url[url], False
            resp.raise_for_status()
            payload = resp.json()
            if _is_valid_payload(payload):
                accepted = self._accept_json_for_url(url, payload, etag=resp.headers.get("etag"))
                return accepted, (accepted is payload)
            logger.warning("Invalid schedule payload from %s", url)
        except (httpx.HTTPError, ValueError) as exc:
            detail = str(exc) or type(exc).__name__
            logger.warning("Failed to fetch schedule from %s: %s", url, detail)
        return None, False

    async def _fetch_json(self, url: str) -> tuple[dict[str, Any] | None, bool]:
        """Return (payload_or_None, is_fresh_200), bypassing GitHub's 5-min Fastly /main/ CDN via info/refs."""
        if not url:
            return None, False

        parsed = parse_github_raw_url(url)
        now_mono = time.monotonic()
        if parsed is not None and now_mono >= self._info_refs_backoff_until.get(url, 0.0):
            repo, branch, path = parsed
            info_url = f"https://github.com/{repo}.git/info/refs?service=git-upload-pack"
            try:
                info_resp = await self._get_client().get(info_url, timeout=6.0)
                if info_resp.status_code == 429:
                    retry_hdr = info_resp.headers.get("retry-after", "")
                    retry_s = float(retry_hdr) if retry_hdr.isdigit() else _INFO_REFS_BACKOFF_SECONDS
                    retry_s = max(30.0, min(300.0, retry_s))
                    self._info_refs_backoff_until[url] = now_mono + retry_s
                    logger.warning(
                        "GitHub info/refs 429 for %s; backing off %ds and falling back to direct raw URL.",
                        repo,
                        int(retry_s),
                    )
                    return await self._fetch_json_direct(url)
                info_resp.raise_for_status()
                sha = extract_git_ref_sha(info_resp.text, branch)
                if sha:
                    if sha == self._github_shas.get(url) and url in self._json_cache_by_url:
                        return self._json_cache_by_url[url], False
                    raw_sha_url = f"https://raw.githubusercontent.com/{repo}/{sha}/{path}"
                    raw_resp = await self._get_client().get(raw_sha_url, timeout=10.0)
                    raw_resp.raise_for_status()
                    payload = raw_resp.json()
                    if _is_valid_payload(payload):
                        accepted = self._accept_json_for_url(url, payload, etag=raw_resp.headers.get("etag"))
                        self._github_shas[url] = sha
                        return accepted, (accepted is payload)
                    logger.warning("Invalid schedule payload from %s@%s", repo, sha[:10])
                else:
                    logger.warning("Branch %s not found in info/refs for %s", branch, repo)
            except (httpx.HTTPError, ValueError) as exc:
                detail = str(exc) or type(exc).__name__
                logger.warning("GitHub info/refs fetch failed for %s (%s); falling back to direct raw.", repo, detail)
            return await self._fetch_json_direct(url)

        return await self._fetch_json_direct(url)

    async def _fetch_checkenergy(
        self,
        now_kyiv: datetime,
    ) -> tuple[dict[str, ParsedDaySchedule] | None, bool, bool, float | None]:
        """Fetch checkenergy.zp.ua/api/schedule. Returns (days_or_None, is_fresh, ok, retry_after_s)."""
        if not self.checkenergy_url:
            return None, False, True, None
        try:
            resp = await self._get_client().get(self.checkenergy_url, timeout=_CHECKENERGY_TIMEOUT_SECONDS)
            if resp.status_code == 429:
                retry_hdr = resp.headers.get("retry-after", "")
                retry_s = float(retry_hdr) if retry_hdr.isdigit() else None
                logger.warning("checkenergy.zp.ua returned 429 Too Many Requests.")
                return None, False, False, retry_s
            resp.raise_for_status()
            raw_bytes = resp.content
            if self._last_checkenergy_bytes is not None and raw_bytes == self._last_checkenergy_bytes:
                return self._checkenergy_days_cache, False, True, None
            payload = resp.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("days"), dict):
                logger.warning("Unexpected JSON schema from %s", self.checkenergy_url)
                return None, False, False, None
            days = parse_checkenergy_json(payload, now=now_kyiv)
            outlook = parse_checkenergy_outlook(payload, now=now_kyiv)
            outlook_changed = outlook != self._outlook
            self._outlook = outlook
            self._last_checkenergy_bytes = raw_bytes
            self._checkenergy_days_cache = days
            return days, (bool(days) or outlook_changed), True, None
        except (httpx.HTTPError, ValueError) as exc:
            detail = str(exc) or type(exc).__name__
            logger.warning("Failed to fetch %s: %s", self.checkenergy_url, detail)
            return None, False, False, None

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

    def _queue_history_from_days(
        self,
        days: dict[str, ParsedDaySchedule],
        now_kyiv: datetime,
        *,
        live: bool,
    ) -> None:
        today_date = now_kyiv.date()
        yesterday_date = today_date - timedelta(days=1)
        min_hist_date = today_date - timedelta(days=14)
        for parsed in days.values():
            d = parsed.day_dt.date()
            if d > today_date or d < min_hist_date:
                continue
            day_iso = d.isoformat()
            no_gpv_int = 1 if parsed.no_gpv else 0
            if live and d >= yesterday_date:
                for q in QUEUES:
                    hrs = parsed.queues.get(q)
                    if not isinstance(hrs, dict):
                        continue
                    val = (calc_day_off_minutes(hrs), no_gpv_int)
                    if self._flushed_live_stats.get((day_iso, q)) != val:
                        self._pending_live_stats[(day_iso, q)] = val
            elif not live and d < yesterday_date:
                if day_iso in self._flushed_backfill_days:
                    continue
                added = False
                for q in QUEUES:
                    hrs = parsed.queues.get(q)
                    if not isinstance(hrs, dict):
                        continue
                    self._pending_backfill_stats[(day_iso, q)] = (calc_day_off_minutes(hrs), no_gpv_int)
                    added = True
                if added:
                    self._flushed_backfill_days.add(day_iso)

    def sync_pending_stats(self, storage: Any, now: datetime | None = None) -> int:
        """Persist queued daily outage stats to storage (zero DB queries when nothing changed)."""
        if not self._pending_live_stats and not self._pending_backfill_stats:
            return 0
        now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
        now_ts = int(now_kyiv.timestamp())
        min_keep_iso = (now_kyiv.date() - timedelta(days=14)).isoformat()

        backfill_items = list(self._pending_backfill_stats.items())
        live_items = list(self._pending_live_stats.items())
        written = 0

        if backfill_items:
            rows = [(d, q, mins, nogpv, now_ts) for (d, q), (mins, nogpv) in backfill_items]
            storage.upsert_daily_stats(rows, overwrite=False)
            for key, _val in backfill_items:
                self._pending_backfill_stats.pop(key, None)
            written += len(rows)

        if live_items:
            rows = [(d, q, mins, nogpv, now_ts) for (d, q), (mins, nogpv) in live_items]
            storage.upsert_daily_stats(rows, overwrite=True)
            for key, val in live_items:
                if self._pending_live_stats.get(key) == val:
                    self._pending_live_stats.pop(key, None)
                self._flushed_live_stats[key] = val
            written += len(rows)

        # Keep in-memory dedup caches bounded to recent days
        self._flushed_live_stats = {k: v for k, v in self._flushed_live_stats.items() if k[0] >= min_keep_iso}
        self._flushed_backfill_days = {d for d in self._flushed_backfill_days if d >= min_keep_iso}
        return written

    def merge_candidates(
        self,
        candidate_maps: list[dict[str, ParsedDaySchedule]],
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Merge parsed day schedules from multiple sources monotonically without freezing or ping-pong."""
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

        self._queue_history_from_days(self._day_cache, now_kyiv, live=True)

        # Drop stale outlook if its target date already passed
        if isinstance(self._outlook, dict):
            out_iso = str(self._outlook.get("date_iso") or "")
            if out_iso and out_iso < now_kyiv.date().isoformat():
                self._outlook = None

        new_payload = build_payload_from_parsed(self._day_cache, now=now_kyiv, outlook=self._outlook)
        if not new_payload:
            return self._data

        new_hash = _content_hash(new_payload)
        outlook_changed = (self._data.get("outlook") if isinstance(self._data, dict) else None) != new_payload.get("outlook")
        if self._data is None or updated_any or new_hash != self._content_version or outlook_changed:
            self._data = new_payload
            self._content_version = new_hash
            self._save_disk_cache(new_payload)
        self._last_built_date = now_kyiv.date()
        return self._data

    async def refresh(self) -> dict[str, Any] | None:
        """Fetch latest schedule from reachable sources with zero-CDN GitHub SHA + checkenergy API."""
        now_kyiv = datetime.now(KYIV_TZ)
        now_mono = time.monotonic()

        try_zoe_web = bool(self.zoe_schedule_url) and (now_mono >= self._zoe_web_backoff_until)
        try_checkenergy = bool(self.checkenergy_url) and (now_mono >= self._checkenergy_backoff_until)
        sync_tg = bool(self.zoe_tg_url) and (
            self._data is None or (now_mono - self._last_tg_sync) >= _TG_SYNC_INTERVAL_SECONDS
        )
        gh_min_interval = (
            _GITHUB_SYNC_INTERVAL_WHEN_WEB_OK
            if (try_zoe_web and self._zoe_web_failures == 0)
            else _GITHUB_INFO_REFS_MIN_INTERVAL
        )
        sync_github = bool(self.primary_url or self.fallback_url) and (
            self._data is None or (now_mono - self._last_github_sync) >= gh_min_interval
        )

        async def _noop() -> None:
            return None

        tasks: list[Any] = [
            self._fetch_text(self.zoe_schedule_url, timeout=_ZOE_WEB_TIMEOUT_SECONDS) if try_zoe_web else _noop(),
            self._fetch_text(self.zoe_tg_url, timeout=8.0) if sync_tg else _noop(),
            self._fetch_checkenergy(now_kyiv) if try_checkenergy else _noop(),
        ]
        if sync_github:
            tasks.append(self._fetch_json(self.primary_url))
            tasks.append(self._fetch_json(self.fallback_url))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        zoe_html = results[0] if isinstance(results[0], str) else None
        tg_html = results[1] if isinstance(results[1], str) else None
        ce_res = results[2] if isinstance(results[2], tuple) and len(results[2]) == 4 else None

        if sync_tg:
            self._last_tg_sync = now_mono

        if try_zoe_web:
            if zoe_html:
                self._zoe_web_failures = 0
                self._zoe_web_backoff_until = 0.0
            else:
                self._zoe_web_failures += 1
                step_idx = min(self._zoe_web_failures - 1, len(_ZOE_WEB_BACKOFF_STEPS) - 1)
                backoff_s = _ZOE_WEB_BACKOFF_STEPS[step_idx]
                self._zoe_web_backoff_until = now_mono + backoff_s
                logger.warning(
                    "zoe.com.ua failed (%d in a row); backing off for %ds and using fast mirrors.",
                    self._zoe_web_failures,
                    int(backoff_s),
                )

        ce_days: dict[str, ParsedDaySchedule] | None = None
        ce_fresh = False
        ce_ok = False
        if try_checkenergy:
            ce_ok = bool(ce_res and ce_res[2])
            if ce_ok and ce_res is not None:
                self._checkenergy_failures = 0
                self._checkenergy_backoff_until = 0.0
                ce_days = ce_res[0]
                ce_fresh = bool(ce_res[1])
            else:
                self._checkenergy_failures += 1
                step_idx = min(self._checkenergy_failures - 1, len(_CHECKENERGY_BACKOFF_STEPS) - 1)
                backoff_s = _CHECKENERGY_BACKOFF_STEPS[step_idx]
                if ce_res is not None and ce_res[3] is not None:
                    backoff_s = max(backoff_s, min(300.0, float(ce_res[3])))
                self._checkenergy_backoff_until = now_mono + backoff_s
                logger.warning(
                    "checkenergy.zp.ua failed (%d in a row); backing off for %ds.",
                    self._checkenergy_failures,
                    int(backoff_s),
                )

        candidate_maps: list[dict[str, ParsedDaySchedule]] = []
        any_fresh = False
        if zoe_html:
            web_days = parse_zoe_website_html(zoe_html, now=now_kyiv)
            if web_days:
                candidate_maps.append(web_days)
                any_fresh = True

        if ce_fresh:
            if ce_days:
                candidate_maps.append(ce_days)
            any_fresh = True

        # If both zoe_web and checkenergy failed on a tick where GitHub wasn't queued, fetch GitHub now
        if not zoe_html and not ce_ok and not sync_github and (self.primary_url or self.fallback_url):
            gh_results = await asyncio.gather(
                self._fetch_json(self.primary_url),
                self._fetch_json(self.fallback_url),
                return_exceptions=True,
            )
            sync_github = True
        else:
            gh_results = results[3:] if sync_github else []

        if sync_github:
            self._last_github_sync = now_mono
            gh_payloads: list[dict[str, Any]] = []
            for r in gh_results:
                if isinstance(r, tuple) and len(r) == 2 and isinstance(r[0], dict):
                    gh_payloads.append(r[0])
                    if r[1]:
                        any_fresh = True
            if any_fresh or self._data is None or self._last_built_date != now_kyiv.date():
                gh_payloads.sort(key=lambda p: _parse_last_updated(p) or datetime.min.replace(tzinfo=KYIV_TZ))
                for payload in gh_payloads:
                    gh_days = extract_days_from_json(payload, source="github", now=now_kyiv)
                    self._queue_history_from_days(gh_days, now_kyiv, live=False)
                    candidate_maps.append(gh_days)

        if tg_html:
            tg_posts = parse_channel_html("Zaporizhzhyaoblenergo_news", "@Zaporizhzhyaoblenergo_news", tg_html)
            tg_days = parse_zoe_telegram_posts(tg_posts, now=now_kyiv)
            if tg_days:
                candidate_maps.append(tg_days)
                any_fresh = True

        # Fast-path idle tick: nothing changed across all sources and date has not rolled over at midnight
        if not any_fresh and self._data is not None and self._last_built_date == now_kyiv.date():
            return self._data

        if not candidate_maps and not any_fresh and self._last_built_date == now_kyiv.date():
            return self._data

        return self.merge_candidates(candidate_maps, now=now_kyiv)
