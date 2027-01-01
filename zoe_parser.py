"""Direct parsers for official Zaporizhzhiaoblenergo (ZOE) schedule sources.

Parses schedules directly from:
1. https://www.zoe.com.ua/графіки-погодинних-стабілізаційних/ (primary, 3s cache)
2. https://checkenergy.zp.ua/api/schedule (fast public JSON mirror, ~1-2m after ZOE)
3. https://t.me/s/Zaporizhzhyaoblenergo_news (official Telegram channel)

Produces canonical schedule dictionaries matching the bot's internal JSON schema
(`fact.data[day_ts]["GPV1.1"]["1".."24"]`).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from channel_monitor import ChannelPost
from config import KYIV_TZ
from schedule import QUEUES, day_timestamp_for

_UK_MONTHS: dict[str, int] = {
    "січ": 1,
    "лют": 2,
    "берез": 3,
    "квіт": 4,
    "трав": 5,
    "черв": 6,
    "лип": 7,
    "серп": 8,
    "верес": 9,
    "жовт": 10,
    "листопад": 11,
    "груд": 12,
}

_ARTICLE_RE = re.compile(r"<article\b([^>]*)>(.*?)</article>", re.S | re.I)
_POST_ID_RE = re.compile(r'id="post-(\d+)"', re.I)
_HEADING_RE = re.compile(r"<h[1-3][^>]*>(.*?)</h[1-3]>", re.S | re.I)

_DATE_UK_RE = re.compile(
    r"\b(\d{1,2})\s+"
    r"(січ\w*|лют\w*|берез\w*|квіт\w*|трав\w*|черв\w*|лип\w*|серп\w*|верес\w*|жовт\w*|листопад\w*|груд\w*)",
    re.I,
)
_DATE_NUM_FULL_RE = re.compile(r"\b(\d{1,2})\.(\d{2})\.(\d{4})\b")
_DATE_NUM_SHORT_RE = re.compile(
    r"(?<!\d)(?<!о\s)(?<!в\s)(?<!оновлено\s)(?<!на\s)\b(\d{1,2})\.(\d{2})\b(?!\.\d)",
    re.I,
)
_UPDATED_TIME_RE = re.compile(
    r"(?:оновлено|станом\s+на)\s*(?:о\s*)?(\d{1,2})[:.](\d{2})",
    re.I,
)

# Inline queue line: "1.1: 00:00 – 02:00, 11:30 – 16:30" or "Черга 1.1: ..."
_INLINE_QUEUE_RE = re.compile(
    r"^\s*(?:[^\w\d]{0,3}\s*)?(?:черга\s+|підчерга\s+)?([1-6]\.[12])\s*[:\-–—]?\s*(.*)$",
    re.I,
)
# Multiline header: "⚡ Черга 1.1" (no times on same line)
_HEADER_QUEUE_RE = re.compile(
    r"^\s*(?:[^\w\d]{0,4}\s*)?(?:черга|підчерга)\s+([1-6]\.[12])\s*:?\s*$",
    re.I,
)

# Time ranges: "00:30 – 05:30", "00:30-05:30", "з 00:30 до 05:30"
_RANGE_RE = re.compile(
    r"(?:з\s*)?(\d{1,2})[:.](\d{2})\s*(?:[-–—−]|до)\s*(\d{1,2})[:.](\d{2})",
    re.I,
)

_NO_OUTAGE_QUEUE_HINTS = (
    "не вимик",
    "без відключ",
    "відключень не",
    "не застосов",
    "світло є",
    "скасован",
)

_FULL_DAY_CANCEL_HINTS = (
    "гпв скасован",
    "скасовано гпв",
    "відключення скасован",
    "графіки погодинних відключень скасован",
    "гпв не застосову",
    "відключення не застосову",
    "без відключень",
)

_GPV_CONTEXT_HINTS = (
    "гпв",
    "погодинних відключень",
    "години відсутності",
    "по чергам",
    "підчергам",
)

_CE_NO_GPV_STATUSES = frozenset({"no_gpv", "cancelled", "canceled", "no_outages", "none"})
_TIME_HM_RE = re.compile(r"^(\d{1,2})[:.](\d{2})$")
_QUEUES_SET = frozenset(QUEUES)


@dataclass(frozen=True)
class ParsedDaySchedule:
    day_dt: datetime
    day_ts: str
    queues: dict[str, dict[str, str]]
    updated_at: datetime | None
    updated_label: str | None
    source: str
    post_id: int = 0
    no_gpv: bool = False
    is_update: bool = False
    payload_ts: datetime | None = None


def _clean_html_to_lines(raw_html: str) -> list[str]:
    text = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.I)
    text = re.sub(r"</(?:p|div|li|h[1-6]|tr)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    return [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]


def _resolve_closest_date(day_num: int, month_num: int, ref_date: date, explicit_year: int | None = None) -> date | None:
    years = [explicit_year] if explicit_year else [ref_date.year - 1, ref_date.year, ref_date.year + 1]
    candidates: list[date] = []
    for y in years:
        try:
            candidates.append(date(y, month_num, day_num))
        except ValueError:
            continue
    if not candidates:
        return None
    return min(candidates, key=lambda d: abs((d - ref_date).days))


def _extract_target_date(text: str, ref_date: date) -> date | None:
    m_full = _DATE_NUM_FULL_RE.search(text)
    if m_full:
        day_num, month_num, year_num = int(m_full.group(1)), int(m_full.group(2)), int(m_full.group(3))
        if 1 <= month_num <= 12:
            resolved = _resolve_closest_date(day_num, month_num, ref_date, explicit_year=year_num)
            if resolved:
                return resolved
    m = _DATE_UK_RE.search(text)
    if m:
        day_num = int(m.group(1))
        month_word = m.group(2).lower()
        for stem, month_num in _UK_MONTHS.items():
            if month_word.startswith(stem):
                resolved = _resolve_closest_date(day_num, month_num, ref_date)
                if resolved:
                    return resolved
    # Strip '(оновлено HH.MM)' / 'станом на HH.MM' fragments before matching short DD.MM
    cleaned_for_short = _UPDATED_TIME_RE.sub(" ", text)
    m_num = _DATE_NUM_SHORT_RE.search(cleaned_for_short)
    if m_num:
        day_num = int(m_num.group(1))
        month_num = int(m_num.group(2))
        if 1 <= month_num <= 12:
            return _resolve_closest_date(day_num, month_num, ref_date)
    return None


def _all_yes_hours() -> dict[str, str]:
    return {str(h): "yes" for h in range(1, 25)}


def _ranges_to_hours(ranges: list[tuple[int, int]]) -> dict[str, str]:
    """Convert list of (start_min, end_min) outage ranges in [0, 1440] into 24-hour ZOE dict."""
    slots = [False] * 48  # True = off
    for start_m, end_m in ranges:
        s_clamped = max(0, min(1440, start_m))
        e_clamped = max(0, min(1440, end_m))
        if e_clamped <= s_clamped:
            continue
        start_idx = s_clamped // 30
        end_idx = (e_clamped + 29) // 30
        for idx in range(start_idx, min(48, end_idx)):
            slots[idx] = True

    hours: dict[str, str] = {}
    for hour_idx in range(1, 25):
        first_off = slots[(hour_idx - 1) * 2]
        second_off = slots[(hour_idx - 1) * 2 + 1]
        if first_off and second_off:
            hours[str(hour_idx)] = "no"
        elif first_off:
            hours[str(hour_idx)] = "first"
        elif second_off:
            hours[str(hour_idx)] = "second"
        else:
            hours[str(hour_idx)] = "yes"
    return hours


def _parse_ranges_from_text(text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for m in _RANGE_RE.finditer(text):
        sh, sm, eh, em = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        if sh > 24 or eh > 24 or sm >= 60 or em >= 60:
            continue
        start_m = sh * 60 + sm
        end_m = eh * 60 + em
        if end_m == 0 and start_m > 0:
            end_m = 24 * 60
        if 0 <= start_m < end_m <= 1440:
            ranges.append((start_m, end_m))
    return ranges


def parse_queues_from_lines(lines: Iterable[str], min_queues: int = 6) -> dict[str, dict[str, str]]:
    """Parse queue schedules from inline ('1.1: 00:00 - 02:00') or multiline ('Черга 1.1\\nз 00:00 до 02:00') lines."""
    collected: dict[str, list[tuple[int, int]]] = {}
    seen_queues: set[str] = set()
    substantive_queues: set[str] = set()
    current_queue: str | None = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # Check multiline header first: "⚡ Черга 1.1"
        hm = _HEADER_QUEUE_RE.match(line)
        if hm:
            q_key = f"GPV{hm.group(1)}"
            current_queue = q_key
            seen_queues.add(q_key)
            collected.setdefault(q_key, [])
            continue

        # Check inline queue line: "1.1: 00:00 – 02:00, ..."
        im = _INLINE_QUEUE_RE.match(line)
        if im:
            q_key = f"GPV{im.group(1)}"
            rest = im.group(2).strip()
            ranges = _parse_ranges_from_text(rest)
            lower_rest = rest.lower()
            has_no_outage_hint = any(h in lower_rest for h in _NO_OUTAGE_QUEUE_HINTS)
            if ranges or has_no_outage_hint or rest in ("", "-", "–", "—"):
                current_queue = q_key
                seen_queues.add(q_key)
                if ranges or has_no_outage_hint:
                    substantive_queues.add(q_key)
                collected.setdefault(q_key, []).extend(ranges)
                continue

        # Continuation line for multiline queue block ("з 04:00 до 09:00")
        if current_queue:
            lower = line.lower()
            # Stop continuation if we hit general footer text (e.g. "Також з 00:00 до 24:00 діятимуть ГОП")
            if "гоп" in lower or "промисловост" in lower or "бізнесу" in lower or "актуальні графіки" in lower:
                current_queue = None
                continue
            ranges = _parse_ranges_from_text(line)
            if ranges:
                collected[current_queue].extend(ranges)
                substantive_queues.add(current_queue)
            elif any(h in lower for h in _NO_OUTAGE_QUEUE_HINTS):
                seen_queues.add(current_queue)
                substantive_queues.add(current_queue)
            else:
                current_queue = None

    if len(seen_queues) < min_queues or not substantive_queues:
        return {}

    result: dict[str, dict[str, str]] = {}
    for q in QUEUES:
        if q in collected:
            result[q] = _ranges_to_hours(collected[q])
        else:
            result[q] = _all_yes_hours()
    return result


def _infer_update_dt(day_date: date, hh: int, mm: int, now_kyiv: datetime) -> datetime:
    """Resolve an '(оновлено HH:MM)' timestamp to a concrete Kyiv datetime, never in the future."""
    if day_date > now_kyiv.date():
        # Tomorrow's schedule updated today (e.g. evening before)
        upd_date = now_kyiv.date()
    elif day_date == now_kyiv.date():
        candidate = datetime(day_date.year, day_date.month, day_date.day, hh, mm, tzinfo=KYIV_TZ)
        # If HH:MM is in the future (e.g. 23:51 when it's 00:30), it happened late yesterday
        if candidate > now_kyiv + timedelta(minutes=15):
            upd_date = day_date - timedelta(days=1)
        else:
            upd_date = day_date
    else:
        upd_date = day_date
    resolved = datetime(upd_date.year, upd_date.month, upd_date.day, hh, mm, tzinfo=KYIV_TZ)
    if resolved > now_kyiv + timedelta(minutes=15):
        shifted = resolved - timedelta(days=1)
        return shifted if shifted <= now_kyiv + timedelta(minutes=15) else now_kyiv.replace(second=0, microsecond=0)
    return resolved


def parse_zoe_website_html(page_html: str, now: datetime | None = None) -> dict[str, ParsedDaySchedule]:
    """Parse latest schedule per day from the official zoe.com.ua GPV page HTML."""
    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
    ref_date = now_kyiv.date()
    by_day: dict[str, ParsedDaySchedule] = {}

    for match in _ARTICLE_RE.finditer(page_html):
        attrs, body = match.group(1), match.group(2)
        post_id_m = _POST_ID_RE.search(attrs)
        post_id = int(post_id_m.group(1)) if post_id_m else 0

        heading_m = _HEADING_RE.search(body)
        title_text = html.unescape(re.sub(r"<[^>]+>", "", heading_m.group(1))).strip() if heading_m else ""
        lines = _clean_html_to_lines(body)
        full_text = f"{title_text}\n" + "\n".join(lines[:4])

        target_date = _extract_target_date(title_text, ref_date) or _extract_target_date(full_text, ref_date)
        if not target_date:
            continue
        # Only care about recent / upcoming schedules (ignore very old posts)
        if (target_date - ref_date).days < -2 or (target_date - ref_date).days > 3:
            continue

        day_dt = datetime(target_date.year, target_date.month, target_date.day, 0, 0, tzinfo=KYIV_TZ)
        day_ts = day_timestamp_for(day_dt)

        # Page lists newest posts first; keep the newest (first / highest post_id) per day
        existing = by_day.get(day_ts)
        if existing is not None and (existing.post_id >= post_id or post_id == 0):
            continue

        lower_context = (title_text + " " + " ".join(lines[:4])).lower()
        has_gpv_ctx = any(h in lower_context for h in _GPV_CONTEXT_HINTS)
        queues = parse_queues_from_lines(lines, min_queues=1 if has_gpv_ctx else 6)
        no_gpv = False
        if not queues:
            lower_all = (title_text + " " + " ".join(lines[:6])).lower()
            if any(hint in lower_all for hint in _FULL_DAY_CANCEL_HINTS):
                queues = {q: _all_yes_hours() for q in QUEUES}
                no_gpv = True
            else:
                continue

        upd_dt: datetime | None = None
        upd_label: str | None = None
        upd_m = _UPDATED_TIME_RE.search(title_text) or _UPDATED_TIME_RE.search("\n".join(lines[:3]))
        if upd_m:
            hh, mm = int(upd_m.group(1)), int(upd_m.group(2))
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                upd_dt = _infer_update_dt(target_date, hh, mm, now_kyiv)
                upd_label = upd_dt.strftime("%d.%m.%Y %H:%M")

        is_update = bool(upd_m) or ("оновлен" in title_text.lower()) or ("змін" in title_text.lower()) or no_gpv
        by_day[day_ts] = ParsedDaySchedule(
            day_dt=day_dt,
            day_ts=day_ts,
            queues=queues,
            updated_at=upd_dt,
            updated_label=upd_label,
            source="zoe_web",
            post_id=post_id,
            no_gpv=no_gpv,
            is_update=is_update,
        )

    return by_day


def parse_zoe_telegram_posts(posts: Iterable[ChannelPost], now: datetime | None = None) -> dict[str, ParsedDaySchedule]:
    """Parse latest schedule per day from @Zaporizhzhyaoblenergo_news ChannelPosts."""
    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
    by_day: dict[str, ParsedDaySchedule] = {}

    # Iterate oldest -> newest so newer posts naturally win
    ordered = sorted(posts, key=lambda p: (p.published_at, p.numeric_id))
    for post in ordered:
        post_local = post.published_at.astimezone(KYIV_TZ)
        post_date = post_local.date()
        lines = [ln.strip() for ln in post.text.splitlines() if ln.strip()]
        if not lines:
            continue

        header_text = "\n".join(lines[:3])
        target_date = _extract_target_date(header_text, post_date)
        if not target_date:
            continue
        # Guard against human month typos in Telegram posts (e.g. '02 листопада' posted on Dec 2)
        if abs((target_date - post_date).days) > 2:
            continue
        if (target_date - now_kyiv.date()).days < -2 or (target_date - now_kyiv.date()).days > 3:
            continue

        has_gpv_ctx = any(h in header_text.lower() for h in _GPV_CONTEXT_HINTS)
        queues = parse_queues_from_lines(lines, min_queues=1 if has_gpv_ctx else 6)
        no_gpv = False
        if not queues:
            lower_head = header_text.lower()
            if any(hint in lower_head for hint in _FULL_DAY_CANCEL_HINTS):
                queues = {q: _all_yes_hours() for q in QUEUES}
                no_gpv = True
            else:
                continue

        day_dt = datetime(target_date.year, target_date.month, target_date.day, 0, 0, tzinfo=KYIV_TZ)
        day_ts = day_timestamp_for(day_dt)
        upd_dt = post_local.replace(second=0, microsecond=0)
        lower_head = header_text.lower()
        is_update = ("оновлен" in lower_head) or ("змін" in lower_head) or no_gpv
        by_day[day_ts] = ParsedDaySchedule(
            day_dt=day_dt,
            day_ts=day_ts,
            queues=queues,
            updated_at=upd_dt,
            updated_label=upd_dt.strftime("%d.%m.%Y %H:%M"),
            source="zoe_tg",
            post_id=post.numeric_id,
            no_gpv=no_gpv,
            is_update=is_update,
        )

    return by_day


def _parse_checkenergy_update_time(
    raw_upd: str,
    target_date: date,
    now_kyiv: datetime,
) -> tuple[datetime | None, str | None]:
    text = raw_upd.strip()
    if not text:
        return None, None
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt).replace(tzinfo=KYIV_TZ)
            ceiling = now_kyiv + timedelta(minutes=15)
            if dt > ceiling:
                shifted = dt - timedelta(days=1)
                dt = shifted if shifted <= ceiling else now_kyiv.replace(second=0, microsecond=0)
            return dt, dt.strftime("%d.%m.%Y %H:%M")
        except ValueError:
            continue
    m = _TIME_HM_RE.match(text)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            upd_dt = _infer_update_dt(target_date, hh, mm, now_kyiv)
            return upd_dt, upd_dt.strftime("%d.%m.%Y %H:%M")
    return None, None


def parse_checkenergy_json(
    payload: Any,
    now: datetime | None = None,
) -> dict[str, ParsedDaySchedule]:
    """Parse schedules from https://checkenergy.zp.ua/api/schedule JSON."""
    if not isinstance(payload, dict):
        return {}
    days_raw = payload.get("days")
    if not isinstance(days_raw, dict):
        return {}

    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
    ref_date = now_kyiv.date()

    changed_at_dt: datetime | None = None
    raw_changed = payload.get("changed_at")
    if isinstance(raw_changed, str) and raw_changed.strip():
        try:
            parsed_ch = datetime.fromisoformat(raw_changed.strip().replace("Z", "+00:00"))
            if parsed_ch.tzinfo is None:
                parsed_ch = parsed_ch.replace(tzinfo=KYIV_TZ)
            parsed_ch = parsed_ch.astimezone(KYIV_TZ)
            if parsed_ch <= now_kyiv + timedelta(minutes=5):
                changed_at_dt = parsed_ch
            else:
                changed_at_dt = now_kyiv.replace(second=0, microsecond=0)
        except ValueError:
            changed_at_dt = None

    by_day: dict[str, ParsedDaySchedule] = {}
    for iso_key, day_obj in days_raw.items():
        if not isinstance(iso_key, str) or not isinstance(day_obj, dict):
            continue
        try:
            target_date = date.fromisoformat(iso_key.strip())
        except ValueError:
            continue
        if (target_date - ref_date).days < -2 or (target_date - ref_date).days > 3:
            continue

        status = str(day_obj.get("status") or "").strip().lower()
        raw_queues = day_obj.get("queues")
        no_gpv = False
        queues: dict[str, dict[str, str]] = {}

        if status in _CE_NO_GPV_STATUSES:
            queues = {q: _all_yes_hours() for q in QUEUES}
            no_gpv = True
        elif status in ("gpv", "") and isinstance(raw_queues, dict):
            matched_raw: dict[str, Any] = {}
            for k, v in raw_queues.items():
                if not isinstance(k, str):
                    continue
                clean_k = k.strip().upper()
                q_key = clean_k if clean_k.startswith("GPV") else f"GPV{clean_k}"
                if q_key in _QUEUES_SET:
                    matched_raw[q_key] = v
            if not matched_raw:
                continue

            corrupt_day = False
            parsed_queues: dict[str, dict[str, str]] = {}
            for q_key, raw_val in matched_raw.items():
                val_str = "" if raw_val is None else str(raw_val).strip()
                low_val = val_str.lower()
                if not val_str or val_str in ("-", "–", "—") or any(h in low_val for h in _NO_OUTAGE_QUEUE_HINTS):
                    parsed_queues[q_key] = _all_yes_hours()
                    continue
                ranges = _parse_ranges_from_text(val_str)
                if not ranges:
                    if any(ch.isdigit() for ch in val_str):
                        corrupt_day = True
                        break
                    parsed_queues[q_key] = _all_yes_hours()
                else:
                    parsed_queues[q_key] = _ranges_to_hours(ranges)
            if corrupt_day:
                continue
            for q in QUEUES:
                queues[q] = parsed_queues.get(q) or _all_yes_hours()
        else:
            continue

        upd_dt, upd_label = _parse_checkenergy_update_time(
            str(day_obj.get("updated_time") or ""),
            target_date,
            now_kyiv,
        )
        day_dt = datetime(target_date.year, target_date.month, target_date.day, 0, 0, tzinfo=KYIV_TZ)
        day_ts = day_timestamp_for(day_dt)
        by_day[day_ts] = ParsedDaySchedule(
            day_dt=day_dt,
            day_ts=day_ts,
            queues=queues,
            updated_at=upd_dt,
            updated_label=upd_label,
            source="checkenergy",
            post_id=0,
            no_gpv=no_gpv,
            is_update=bool(upd_dt) or no_gpv,
            payload_ts=changed_at_dt,
        )

    return by_day


def parse_checkenergy_outlook(
    payload: Any,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Parse structured tomorrow outlook forecast from checkenergy.zp.ua/api/schedule."""
    if not isinstance(payload, dict):
        return None
    raw = payload.get("outlook")
    if not isinstance(raw, dict):
        return None

    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
    ref_date = now_kyiv.date()

    raw_date = str(raw.get("date") or "").strip()
    if not raw_date:
        return None
    target_date: date | None = None
    try:
        target_date = date.fromisoformat(raw_date)
    except ValueError:
        target_date = _extract_target_date(raw_date, ref_date)
    if target_date is None:
        return None
    if target_date < ref_date or (target_date - ref_date).days > 2:
        return None

    try:
        chance = float(raw.get("chance"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not (0.0 <= chance <= 1.0):
        return None

    try:
        samples = max(0, int(raw.get("samples") or 0))
    except (TypeError, ValueError):
        samples = 0

    peak_val: list[int] | None = None
    raw_peak = raw.get("peak")
    if isinstance(raw_peak, (list, tuple)) and len(raw_peak) == 2:
        try:
            ps, pe = int(raw_peak[0]), int(raw_peak[1])
            if 0 <= ps < pe <= 24:
                peak_val = [ps, pe]
        except (TypeError, ValueError):
            peak_val = None

    publish_val: list[str] | None = None
    raw_pub = raw.get("publish")
    if isinstance(raw_pub, (list, tuple)) and len(raw_pub) == 2:
        p0, p1 = str(raw_pub[0] or "").strip(), str(raw_pub[1] or "").strip()
        if p0 and p1:
            publish_val = [p0, p1]

    quiet_window: list[int] | None = None
    raw_hourly = raw.get("hourly")
    if isinstance(raw_hourly, (list, tuple)) and len(raw_hourly) == 24:
        try:
            probs = [float(x) for x in raw_hourly]
        except (TypeError, ValueError):
            probs = []
        if len(probs) == 24 and all(0.0 <= p <= 1.0 for p in probs):
            best_h = 0
            best_avg = 2.0
            for h in range(0, 21):
                avg = sum(probs[h : h + 4]) / 4.0
                if avg < best_avg:
                    best_avg = avg
                    best_h = h
            if best_avg < 0.35 and (max(probs) - best_avg) >= 0.08:
                quiet_window = [best_h, best_h + 4]

    return {
        "date_iso": target_date.isoformat(),
        "chance": round(chance, 4),
        "samples": samples,
        "today_has_gpv": bool(raw.get("today_has_gpv")),
        "peak": peak_val,
        "publish": publish_val,
        "quiet_window": quiet_window,
    }


def build_payload_from_parsed(
    days: dict[str, ParsedDaySchedule],
    now: datetime | None = None,
    outlook: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Convert ParsedDaySchedule map into the canonical schedule JSON payload."""
    if not days:
        return None
    now_kyiv = (now or datetime.now(KYIV_TZ)).astimezone(KYIV_TZ)
    today_dt = now_kyiv.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow_dt = today_dt + timedelta(days=1)
    today_ts = day_timestamp_for(today_dt)
    tomorrow_ts = day_timestamp_for(tomorrow_dt)

    fact_data: dict[str, dict[str, dict[str, str]]] = {}
    schedule_updates: dict[str, str] = {}
    availability: dict[str, str] = {}
    latest_upd: datetime | None = None
    latest_label: str | None = None
    latest_payload_ts: datetime | None = None

    for day_ts, parsed in sorted(days.items(), key=lambda kv: int(kv[0]), reverse=True):
        fact_data[day_ts] = parsed.queues
        if parsed.updated_label:
            schedule_updates[day_ts] = parsed.updated_label
        if parsed.no_gpv:
            availability[day_ts] = "no_gpv"
        if parsed.updated_at and (latest_upd is None or parsed.updated_at > latest_upd):
            latest_upd = parsed.updated_at
            latest_label = parsed.updated_label
        if parsed.payload_ts and (latest_payload_ts is None or parsed.payload_ts > latest_payload_ts):
            latest_payload_ts = parsed.payload_ts

    if tomorrow_ts not in fact_data:
        availability[tomorrow_ts] = "unpublished"

    fallback_dt = latest_upd or latest_payload_ts or now_kyiv
    last_updated_iso = fallback_dt.isoformat()
    result: dict[str, Any] = {
        "regionId": "Zaporizhzhia",
        "lastUpdated": last_updated_iso,
        "fact": {
            "today": int(today_ts),
            "update": latest_label or fallback_dt.strftime("%d.%m.%Y %H:%M"),
            "data": fact_data,
        },
        "availability": availability,
        "schedule_updates": schedule_updates,
    }
    if isinstance(outlook, dict):
        result["outlook"] = outlook
    return result
