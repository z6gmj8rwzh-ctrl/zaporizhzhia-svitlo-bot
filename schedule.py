"""Parsing and formatting for Zaporizhzhiaoblenergo (ZOE) outage schedules."""

from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from config import KYIV_TZ
from i18n import (
    DEFAULT_LANG,
    format_duration_localized,
    format_hours_total_localized,
    t,
)

QUEUES: tuple[str, ...] = (
    "GPV1.1",
    "GPV1.2",
    "GPV2.1",
    "GPV2.2",
    "GPV3.1",
    "GPV3.2",
    "GPV4.1",
    "GPV4.2",
    "GPV5.1",
    "GPV5.2",
    "GPV6.1",
    "GPV6.2",
)

OFF_STATES = {"no", "maybe"}


def format_queue(queue: str) -> str:
    """Return human-friendly queue number, e.g. 'GPV1.1' -> '1.1'."""
    return queue.removeprefix("GPV")


def normalize_queue(value: str) -> str | None:
    """Normalize '1.1' or 'GPV1.1' to canonical queue key, or None if invalid."""
    cleaned = value.strip().upper()
    if not cleaned.startswith("GPV"):
        cleaned = f"GPV{cleaned}"
    return cleaned if cleaned in QUEUES else None


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime
    state: str  # "on" | "off" | "maybe"


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime
    state: str  # "on" | "off" | "maybe"

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


def day_timestamp_for(dt: datetime) -> str:
    """Return midnight Kyiv Unix timestamp string for the given datetime's date."""
    local = dt.astimezone(KYIV_TZ)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return str(int(midnight.timestamp()))


def _hour_to_half_states(raw_state: str) -> tuple[str, str]:
    """Map ZOE hourly status string to (first_30_min_state, second_30_min_state)."""
    state = (raw_state or "yes").strip().lower()
    if state == "no":
        return ("off", "off")
    if state == "first":
        return ("off", "on")
    if state == "second":
        return ("on", "off")
    if state == "maybe":
        return ("maybe", "maybe")
    if state == "mfirst":
        return ("maybe", "on")
    if state == "msecond":
        return ("on", "maybe")
    return ("on", "on")


def extract_day_hours(data: dict[str, Any], day_ts: str, queue: str) -> dict[str, Any] | None:
    """Return raw hourly schedule dictionary for day_ts and queue, or None."""
    fact_data = data.get("fact", {}).get("data", {})
    day_entry = fact_data.get(day_ts)
    if not isinstance(day_entry, dict):
        return None
    queue_hours = day_entry.get(queue)
    return queue_hours if isinstance(queue_hours, dict) else None


def _slots_from_hours(queue_hours: dict[str, Any], day_ts: str) -> list[Slot]:
    """Build 48 half-hour slots for a single day timestamp from a raw hours dict."""
    day_start = datetime.fromtimestamp(int(day_ts), tz=KYIV_TZ)
    slots: list[Slot] = []
    for hour_idx in range(1, 25):
        raw_state = str(queue_hours.get(str(hour_idx), "yes"))
        first_state, second_state = _hour_to_half_states(raw_state)
        h_start = day_start + timedelta(hours=hour_idx - 1)
        h_mid = h_start + timedelta(minutes=30)
        h_end = h_start + timedelta(hours=1)
        slots.append(Slot(start=h_start, end=h_mid, state=first_state))
        slots.append(Slot(start=h_mid, end=h_end, state=second_state))
    return slots


def extract_day_slots(data: dict[str, Any], day_ts: str, queue: str) -> list[Slot] | None:
    """Extract 48 half-hour slots for a single day timestamp and queue."""
    queue_hours = extract_day_hours(data, day_ts, queue)
    if queue_hours is None:
        return None
    return _slots_from_hours(queue_hours, day_ts)


def merge_slots(slots: list[Slot], collapse_outage_types: bool = False) -> list[Interval]:
    """Merge consecutive slots of the same state into Intervals."""
    if not slots:
        return []
    ordered = sorted(slots, key=lambda s: s.start)

    def norm(st: str) -> str:
        if collapse_outage_types and st in ("off", "maybe"):
            return "off"
        return st

    merged: list[Interval] = []
    cur_start = ordered[0].start
    cur_end = ordered[0].end
    cur_state = norm(ordered[0].state)

    for slot in ordered[1:]:
        s_state = norm(slot.state)
        if s_state == cur_state and slot.start == cur_end:
            cur_end = slot.end
        else:
            merged.append(Interval(start=cur_start, end=cur_end, state=cur_state))
            cur_start = slot.start
            cur_end = slot.end
            cur_state = s_state

    merged.append(Interval(start=cur_start, end=cur_end, state=cur_state))
    return merged


def collect_timeline_intervals(
    data: dict[str, Any],
    queue: str,
    start_day_dt: datetime,
    days_ahead: int = 2,
    collapse_outage_types: bool = True,
) -> list[Interval]:
    """Build merged continuous intervals starting from start_day_dt across consecutive published days."""
    base = start_day_dt.astimezone(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    all_slots: list[Slot] = []
    for offset in range(days_ahead):
        day_dt = base + timedelta(days=offset)
        day_ts = day_timestamp_for(day_dt)
        slots = extract_day_slots(data, day_ts, queue)
        if slots is None:
            break
        all_slots.extend(slots)
    return merge_slots(all_slots, collapse_outage_types=collapse_outage_types)


def schedule_signature(data: dict[str, Any], day_ts: str, queue: str) -> str | None:
    """Return deterministic hash of a queue's schedule + availability for day_ts, or None if unavailable."""
    availability = data.get("availability", {}).get(day_ts)
    if availability == "unpublished":
        return None
    fact_data = data.get("fact", {}).get("data", {})
    day_entry = fact_data.get(day_ts)
    if not isinstance(day_entry, dict) or queue not in day_entry:
        return None
    payload = {
        "hours": day_entry[queue],
        "availability": availability or "confirmed",
    }
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def format_duration(minutes: int, lang: str = DEFAULT_LANG) -> str:
    """Format duration in minutes into concise localized text."""
    return format_duration_localized(minutes, lang)


def format_hours_total(minutes: int, lang: str = DEFAULT_LANG) -> str:
    """Format total outage minutes (always multiple of 30) nicely."""
    return format_hours_total_localized(minutes, lang)


def _availability_note(availability: str | None, lang: str = DEFAULT_LANG) -> str | None:
    if availability == "no_gpv":
        return t(lang, "avail_no_gpv")
    if availability == "cached":
        return t(lang, "avail_cached")
    if availability == "update_failed":
        return t(lang, "avail_failed")
    return None


def _format_update_time(data: dict[str, Any], day_ts: str) -> str | None:
    updates = data.get("schedule_updates", {})
    if isinstance(updates, dict) and day_ts in updates:
        return str(updates[day_ts])
    fact_update = data.get("fact", {}).get("update")
    if fact_update:
        return str(fact_update)
    last_updated = data.get("lastUpdated")
    if isinstance(last_updated, str):
        try:
            dt = datetime.fromisoformat(last_updated.replace("Z", "+00:00")).astimezone(KYIV_TZ)
            return dt.strftime("%d.%m.%Y %H:%M")
        except ValueError:
            return None
    return None


def _format_interval_range(start: datetime, end: datetime, local_day: datetime) -> str:
    start_s = start.strftime("%H:%M")
    end_s = (
        "24:00"
        if end.hour == 0 and end.minute == 0 and end.date() > local_day.date()
        else end.strftime("%H:%M")
    )
    return f"{start_s} – {end_s}"


def day_has_schedule_toggle(data: dict[str, Any], day_dt: datetime, queue: str) -> bool:
    """Return True when a day's schedule is published and has outages worth toggling."""
    day_ts = day_timestamp_for(day_dt)
    if data.get("availability", {}).get(day_ts) == "unpublished":
        return False
    slots = extract_day_slots(data, day_ts, queue)
    if not slots:
        return False
    return any(s.state in ("off", "maybe") for s in slots)


def compute_hours_diff(
    old_hours: dict[str, Any] | None,
    new_hours: dict[str, Any] | None,
    day_dt: datetime,
    lang: str = DEFAULT_LANG,
) -> str | None:
    """Return a concise 1-2 line diff of added/cancelled outage slots between two versions."""
    if not old_hours or not new_hours:
        return None
    local_day = day_dt.astimezone(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    day_ts = day_timestamp_for(local_day)
    old_slots = _slots_from_hours(old_hours, day_ts)
    new_slots = _slots_from_hours(new_hours, day_ts)

    added_slots: list[Slot] = []
    removed_slots: list[Slot] = []
    for old_s, new_s in zip(old_slots, new_slots):
        was_off = old_s.state in ("off", "maybe")
        is_off = new_s.state in ("off", "maybe")
        if not was_off and is_off:
            added_slots.append(Slot(start=new_s.start, end=new_s.end, state="off"))
        elif was_off and not is_off:
            removed_slots.append(Slot(start=old_s.start, end=old_s.end, state="off"))

    if not added_slots and not removed_slots:
        return None

    lines: list[str] = []
    if added_slots:
        added_ivs = merge_slots(added_slots)
        ranges = ", ".join(_format_interval_range(iv.start, iv.end, local_day) for iv in added_ivs)
        lines.append(t(lang, "diff_added_inline", ranges=ranges))
    if removed_slots:
        removed_ivs = merge_slots(removed_slots)
        ranges = ", ".join(_format_interval_range(iv.start, iv.end, local_day) for iv in removed_ivs)
        lines.append(t(lang, "diff_removed_inline", ranges=ranges))
    return "\n".join(lines)


def format_day_schedule(
    data: dict[str, Any],
    day_dt: datetime,
    queue: str,
    title: str,
    lang: str = DEFAULT_LANG,
    mode: str = "off",
) -> str:
    """Format full schedule message for a given date and queue ('off' outages or 'on' light windows)."""
    local_day = day_dt.astimezone(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    day_ts = day_timestamp_for(local_day)
    date_label = local_day.strftime("%d.%m.%Y")
    q_label = format_queue(queue)

    availability = data.get("availability", {}).get(day_ts)
    if availability == "unpublished":
        return t(lang, "sched_unpublished", title=title, date=date_label, q=q_label)

    slots = extract_day_slots(data, day_ts, queue)
    if not slots:
        return t(lang, "sched_no_data", title=title, date=date_label, q=q_label)

    intervals = merge_slots(slots, collapse_outage_types=False)
    lines = [t(lang, "sched_header", title=title, date=date_label, q=q_label)]
    note = _availability_note(availability, lang)
    if note:
        lines.append(note)

    if mode == "on":
        on_windows = merge_slots(slots, collapse_outage_types=True)
        on_windows = [iv for iv in on_windows if iv.state == "on"]
        if not on_windows:
            lines.append(t(lang, "sched_no_light"))
        else:
            total_on_min = sum(iv.duration_minutes for iv in on_windows)
            longest_min = max(iv.duration_minutes for iv in on_windows)
            lines.append("")
            for iv in on_windows:
                span = _format_interval_range(iv.start, iv.end, local_day)
                lines.append(f"🟢 <b>{span}</b> ({format_duration(iv.duration_minutes, lang)})")
            longest_part = (
                t(lang, "sched_longest_on", longest=format_duration(longest_min, lang))
                if len(on_windows) > 1
                else ""
            )
            lines.append(
                t(lang, "sched_total_on", total=format_hours_total(total_on_min, lang), longest=longest_part)
            )
    else:
        outages = [iv for iv in intervals if iv.state in ("off", "maybe")]
        if not outages:
            if availability != "no_gpv":
                lines.append(t(lang, "sched_no_outages"))
        else:
            total_off_min = sum(iv.duration_minutes for iv in outages)
            lines.append("")
            for iv in outages:
                span = _format_interval_range(iv.start, iv.end, local_day)
                icon = "🔴" if iv.state == "off" else "🟡"
                suffix = t(lang, "sched_maybe_suffix") if iv.state == "maybe" else ""
                lines.append(f"{icon} <b>{span}</b> ({format_duration(iv.duration_minutes, lang)}){suffix}")
            lines.append(t(lang, "sched_total_off", total=format_hours_total(total_off_min, lang)))

    updated = _format_update_time(data, day_ts)
    if updated:
        lines.append(t(lang, "sched_updated_at", updated=updated))

    return "\n".join(lines)


def _progress_bar(elapsed_sec: float, total_sec: float, width: int = 10) -> tuple[str, int]:
    """Return (unicode_bar, percent_int) for current interval progress."""
    if total_sec <= 0:
        return ("░" * width, 0)
    ratio = max(0.0, min(1.0, elapsed_sec / total_sec))
    pct = min(99, max(0, int(round(ratio * 100))))
    filled = min(width, max(0, int(round(ratio * width))))
    return ("▓" * filled + "░" * (width - filled), pct)


def _true_interval_start(data: dict[str, Any], queue: str, cur_start: datetime, is_off: bool) -> datetime:
    """Walk back into yesterday if current interval starts right at 00:00."""
    if cur_start.hour != 0 or cur_start.minute != 0:
        return cur_start
    prev_day_ts = day_timestamp_for(cur_start - timedelta(days=1))
    prev_slots = extract_day_slots(data, prev_day_ts, queue)
    if not prev_slots:
        return cur_start
    prev_intervals = merge_slots(prev_slots, collapse_outage_types=True)
    if not prev_intervals:
        return cur_start
    last_prev = prev_intervals[-1]
    prev_is_off = last_prev.state in ("off", "maybe")
    if prev_is_off == is_off and last_prev.end == cur_start:
        return last_prev.start
    return cur_start


def _remaining_today_outages_line(
    intervals: list[Interval],
    after_dt: datetime,
    local_day: datetime,
    lang: str,
) -> str:
    """Format remaining outages on local_day starting at or after after_dt."""
    day_end = local_day + timedelta(days=1)
    # Merge adjacent off/maybe slots so ranges look clean
    collapsed = merge_slots(
        [Slot(start=iv.start, end=iv.end, state=iv.state) for iv in intervals],
        collapse_outage_types=True,
    )
    later = [
        iv
        for iv in collapsed
        if iv.state == "off" and iv.start >= after_dt and iv.start < day_end
    ]
    if not later:
        return t(lang, "now_rest_none_today")
    ranges = ", ".join(f"<b>{_format_interval_range(iv.start, min(iv.end, day_end), local_day)}</b>" for iv in later)
    return t(lang, "now_rest_today", ranges=ranges)


def format_now_status(
    data: dict[str, Any],
    now: datetime,
    queue: str,
    lang: str = DEFAULT_LANG,
    place_name: str | None = None,
) -> str:
    """Format current power status, progress, next window, and rest-of-day summary."""
    place_prefix = f"📍 <b>{html.escape(place_name)}</b>\n" if place_name else ""
    local_now = now.astimezone(KYIV_TZ)
    local_day = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    q_label = format_queue(queue)
    intervals = collect_timeline_intervals(data, queue, local_now, days_ahead=2, collapse_outage_types=False)
    if not intervals:
        return place_prefix + t(lang, "now_no_data", time=local_now.strftime("%H:%M"), q=q_label)

    current_idx: int | None = None
    for idx, iv in enumerate(intervals):
        if iv.start <= local_now < iv.end:
            current_idx = idx
            break

    if current_idx is None:
        return place_prefix + t(lang, "now_no_interval", time=local_now.strftime("%H:%M"), q=q_label)

    cur = intervals[current_idx]
    is_off = cur.state in ("off", "maybe")
    at_word = t(lang, "at_word")
    checked_line = t(lang, "now_checked_at", time=local_now.strftime("%H:%M"))

    if is_off:
        off_start = _true_interval_start(data, queue, cur.start, is_off=True)
        restore_dt = cur.end
        found_restore = False
        for nxt in intervals[current_idx + 1 :]:
            if nxt.state == "on":
                restore_dt = nxt.start
                found_restore = True
                break
            restore_dt = nxt.end
        if not found_restore:
            end_label = restore_dt.strftime("%d.%m %H:%M")
            return place_prefix + t(lang, "now_off_unknown_end", q=q_label, end=end_label) + f"\n{checked_line}"

        remaining_sec = restore_dt.timestamp() - local_now.timestamp()
        remaining_min = max(1, int((remaining_sec + 59) // 60))
        day_prefix = "" if restore_dt.date() == local_now.date() else f"{restore_dt.strftime('%d.%m')} {at_word} "
        end_str = (
            "24:00"
            if restore_dt.hour == 0 and restore_dt.minute == 0 and restore_dt.date() == local_day.date() + timedelta(days=1)
            else restore_dt.strftime("%H:%M")
        )
        span = f"{off_start.strftime('%H:%M')} – {end_str}"
        bar, pct = _progress_bar(
            local_now.timestamp() - off_start.timestamp(),
            restore_dt.timestamp() - off_start.timestamp(),
        )
        lines = [
            t(
                lang,
                "now_off_detail",
                span=span,
                q=q_label,
                day_prefix=day_prefix,
                time=restore_dt.strftime("%H:%M"),
                dur=format_duration(remaining_min, lang),
                bar=bar,
                pct=pct,
            ),
            "",
        ]

        next_after_restore = next(
            (iv for iv in intervals[current_idx + 1 :] if iv.start >= restore_dt and iv.state in ("off", "maybe")),
            None,
        )
        if next_after_restore is not None:
            on_dur_sec = next_after_restore.start.timestamp() - restore_dt.timestamp()
            on_dur_min = max(1, int((on_dur_sec + 59) // 60))
            until_prefix = (
                ""
                if next_after_restore.start.date() == local_now.date()
                else f"{next_after_restore.start.strftime('%d.%m')} {at_word} "
            )
            lines.append(
                t(
                    lang,
                    "now_after_on_until",
                    dur=format_duration(on_dur_min, lang),
                    until=f"{until_prefix}{next_after_restore.start.strftime('%H:%M')}",
                )
            )

        lines.append(_remaining_today_outages_line(intervals, restore_dt, local_day, lang))
        lines.append(checked_line)
        return place_prefix + "\n".join(lines)

    next_outage = next((iv for iv in intervals[current_idx + 1 :] if iv.state in ("off", "maybe")), None)
    if not next_outage:
        return place_prefix + t(lang, "now_on_clear", q=q_label) + f"\n{checked_line}"

    until_sec = next_outage.start.timestamp() - local_now.timestamp()
    until_min = max(1, int((until_sec + 59) // 60))
    day_prefix = "" if next_outage.start.date() == local_now.date() else f"{next_outage.start.strftime('%d.%m')} {at_word} "
    end_dt = next_outage.end
    next_idx = intervals.index(next_outage)
    for nxt in intervals[next_idx + 1 :]:
        if nxt.state in ("off", "maybe") and nxt.start == end_dt:
            end_dt = nxt.end
        else:
            break
    end_s = (
        "24:00"
        if end_dt.hour == 0 and end_dt.minute == 0 and end_dt.date() == next_outage.start.date() + timedelta(days=1)
        else end_dt.strftime("%H:%M")
    )
    kind = t(lang, "now_on_kind_off") if next_outage.state == "off" else t(lang, "now_on_kind_maybe")

    lines = [
        t(
            lang,
            "now_on_detail",
            q=q_label,
            kind=kind,
            day_prefix=day_prefix,
            start=next_outage.start.strftime("%H:%M"),
            end=end_s,
            dur=format_duration(until_min, lang),
        ),
    ]
    if next_outage.start.date() == local_now.date():
        lines.append(_remaining_today_outages_line(intervals, end_dt, local_day, lang))
    lines.append(checked_line)
    return place_prefix + "\n".join(lines)


def _queue_current_summary(
    data: dict[str, Any],
    local_now: datetime,
    queue: str,
    lang: str,
) -> tuple[bool | None, str]:
    """Return (is_off_or_None, compact_status_summary) for a single queue at local_now."""
    intervals = collect_timeline_intervals(data, queue, local_now, days_ahead=2, collapse_outage_types=True)
    if not intervals:
        return None, t(lang, "all_no_data")

    current_idx: int | None = None
    for idx, iv in enumerate(intervals):
        if iv.start <= local_now < iv.end:
            current_idx = idx
            break
    if current_idx is None:
        return None, t(lang, "all_no_data")

    cur = intervals[current_idx]
    at_word = t(lang, "at_word")
    if cur.state in ("off", "maybe"):
        restore_dt = cur.end
        found_restore = False
        for nxt in intervals[current_idx + 1 :]:
            if nxt.state == "on":
                restore_dt = nxt.start
                found_restore = True
                break
            restore_dt = nxt.end
        if not found_restore:
            return True, t(lang, "all_off_min_until", time=restore_dt.strftime("%d.%m %H:%M"))
        rem_sec = restore_dt.timestamp() - local_now.timestamp()
        rem_min = max(1, int((rem_sec + 59) // 60))
        day_prefix = "" if restore_dt.date() == local_now.date() else f"{restore_dt.strftime('%d.%m')} {at_word} "
        return True, t(
            lang,
            "all_until",
            day_prefix=day_prefix,
            time=restore_dt.strftime("%H:%M"),
            dur=format_duration(rem_min, lang),
        )

    next_off = next((iv for iv in intervals[current_idx + 1 :] if iv.state in ("off", "maybe")), None)
    if not next_off:
        return False, t(lang, "all_on_clear")
    until_sec = next_off.start.timestamp() - local_now.timestamp()
    until_min = max(1, int((until_sec + 59) // 60))
    day_prefix = "" if next_off.start.date() == local_now.date() else f"{next_off.start.strftime('%d.%m')} {at_word} "
    return False, t(
        lang,
        "all_until",
        day_prefix=day_prefix,
        time=next_off.start.strftime("%H:%M"),
        dur=format_duration(until_min, lang),
    )


def format_all_queues_status(
    data: dict[str, Any],
    now: datetime,
    user_queue: str | None = None,
    places: list[Any] | None = None,
    lang: str = DEFAULT_LANG,
) -> str:
    """Format a compact live overview across all 12 Zaporizhzhia queues."""
    local_now = now.astimezone(KYIV_TZ)
    labels_by_q: dict[str, list[str]] = {}
    for p in places or []:
        labels_by_q.setdefault(p.queue, []).append(html.escape(p.name))

    on_lines: list[str] = []
    off_lines: list[str] = []
    unknown_lines: list[str] = []

    for q in QUEUES:
        is_off, summary = _queue_current_summary(data, local_now, q, lang)
        q_lbl = format_queue(q)
        tags: list[str] = []
        if q in labels_by_q:
            tags.extend(labels_by_q[q])
        elif user_queue == q:
            tags.append("★")
        tag_str = f" <i>({', '.join(tags)})</i>" if tags else ""
        line = f"• <b>{q_lbl}</b>{tag_str} — {summary}"
        if is_off is False:
            on_lines.append(line)
        elif is_off is True:
            off_lines.append(line)
        else:
            unknown_lines.append(line)

    parts = [t(lang, "all_header", time=local_now.strftime("%H:%M"))]
    if on_lines:
        parts.append("")
        parts.append(t(lang, "all_section_on", count=len(on_lines)))
        parts.extend(on_lines)
    if off_lines:
        parts.append("")
        parts.append(t(lang, "all_section_off", count=len(off_lines)))
        parts.extend(off_lines)
    if unknown_lines:
        parts.append("")
        parts.extend(unknown_lines)
    return "\n".join(parts)


def format_places_overview(
    data: dict[str, Any] | None,
    now: datetime,
    places: list[Any],
    user_queue: str | None = None,
    lang: str = DEFAULT_LANG,
) -> str:
    """Format saved custom places with their live power status."""
    local_now = now.astimezone(KYIV_TZ)
    if not places:
        return t(lang, "places_empty")

    lines = [t(lang, "places_header")]
    for p in places:
        q_lbl = format_queue(p.queue)
        name_safe = html.escape(p.name)
        star = " ⭐" if user_queue == p.queue else ""
        if data:
            is_off, summary = _queue_current_summary(data, local_now, p.queue, lang)
            icon = "🔴" if is_off is True else ("🟢" if is_off is False else "⚪")
            lines.append(f"{icon} <b>{name_safe}</b> ({q_lbl}){star} — {summary}")
        else:
            lines.append(f"📍 <b>{name_safe}</b> ({q_lbl}){star}")
    lines.append("")
    lines.append(t(lang, "places_hint"))
    return "\n".join(lines)
