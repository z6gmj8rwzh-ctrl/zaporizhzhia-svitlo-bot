"""Parsing and formatting for Zaporizhzhiaoblenergo (ZOE) outage schedules."""

from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from config import KYIV_TZ
from i18n import (
    DEFAULT_LANG,
    DEFAULT_TONE,
    format_duration_localized,
    format_hours_total_localized,
    t,
    t_tone,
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


def calc_day_off_minutes(queue_hours: dict[str, Any]) -> int:
    """Return total planned outage minutes (0..1440) for a single day's 1..24 hours dict."""
    total = 0
    for hour_idx in range(1, 25):
        first_st, second_st = _hour_to_half_states(str(queue_hours.get(str(hour_idx), "yes")))
        if first_st in ("off", "maybe"):
            total += 30
        if second_st in ("off", "maybe"):
            total += 30
    return total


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


def _format_outlook_block(
    outlook: dict[str, Any] | None,
    target_iso: str,
    lang: str,
) -> str | None:
    """Format localized historical forecast block when tomorrow's schedule is still unpublished."""
    if not isinstance(outlook, dict):
        return None
    if str(outlook.get("date_iso") or "") != target_iso:
        return None
    try:
        chance = float(outlook["chance"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0.0 <= chance <= 1.0):
        return None

    lines: list[str] = []
    publish = outlook.get("publish")
    if isinstance(publish, (list, tuple)) and len(publish) == 2 and publish[0] and publish[1]:
        lines.append(t(lang, "outlook_publish_hint", start=publish[0], end=publish[1]))

    samples = int(outlook.get("samples") or 0)
    lines.append("")
    if samples > 0:
        lines.append(t(lang, "outlook_header_samples", samples=samples))
    else:
        lines.append(t(lang, "outlook_header"))

    pct = int(round(chance * 100))
    if chance >= 0.75:
        level = t(lang, "outlook_risk_high")
    elif chance >= 0.40:
        level = t(lang, "outlook_risk_med")
    else:
        level = t(lang, "outlook_risk_low")
    lines.append(t(lang, "outlook_chance_line", pct=pct, level=level))

    peak = outlook.get("peak")
    if isinstance(peak, (list, tuple)) and len(peak) == 2:
        try:
            ps, pe = int(peak[0]), int(peak[1])
            if 0 <= ps < pe <= 24:
                lines.append(t(lang, "outlook_peak_line", start=ps, end=pe))
        except (TypeError, ValueError):
            pass

    quiet = outlook.get("quiet_window")
    if isinstance(quiet, (list, tuple)) and len(quiet) == 2:
        try:
            qs, qe = int(quiet[0]), int(quiet[1])
            if 0 <= qs < qe <= 24:
                lines.append(t(lang, "outlook_quiet_line", start=qs, end=qe))
        except (TypeError, ValueError):
            pass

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
        base_msg = t(lang, "sched_unpublished", title=title, date=date_label, q=q_label)
        outlook_block = _format_outlook_block(data.get("outlook"), local_day.strftime("%Y-%m-%d"), lang)
        if outlook_block:
            return f"{base_msg}\n{outlook_block}"
        return base_msg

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
    tone: str = DEFAULT_TONE,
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
            return place_prefix + t_tone(lang, tone, "now_off_unknown_end", q=q_label, end=end_label) + f"\n{checked_line}"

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
            t_tone(
                lang,
                tone,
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
        return place_prefix + t_tone(lang, tone, "now_on_clear", q=q_label) + f"\n{checked_line}"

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
        t_tone(
            lang,
            tone,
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


def _mini_bar(value_min: int, scale_max_min: int, width: int = 8) -> str:
    if value_min <= 0 or scale_max_min <= 0:
        return "░" * width
    ratio = max(0.0, min(1.0, value_min / scale_max_min))
    filled = max(1, min(width, int(round(ratio * width))))
    return "█" * filled + "░" * (width - filled)


def format_weekly_stats(
    stats: list[Any],
    queue: str | None,
    now: datetime,
    *,
    lang: str = DEFAULT_LANG,
    place_name: str | None = None,
    places: list[Any] | None = None,
    view: str = "summary",
    days: int = 7,
) -> str:
    """Format 7-day or 30-day outage statistics for a queue (summary) or all 12 queues (ranking)."""
    if not stats:
        return t(lang, "stats_empty")

    period_days = 30 if days >= 30 else 7
    local_today = now.astimezone(KYIV_TZ).date()
    today_iso = local_today.isoformat()
    min_iso = (local_today - timedelta(days=period_days - 1)).isoformat()

    by_day_queue: dict[str, dict[str, int]] = {}
    for row in stats:
        d_iso = str(row.day_iso)
        if d_iso < min_iso or d_iso > today_iso:
            continue
        by_day_queue.setdefault(d_iso, {})[str(row.queue)] = int(row.off_minutes)

    ordered_days = sorted(by_day_queue.keys())
    if not ordered_days:
        return t(lang, "stats_empty")

    num_days = len(ordered_days)
    start_lbl = date.fromisoformat(ordered_days[0]).strftime("%d.%m")
    end_lbl = date.fromisoformat(ordered_days[-1]).strftime("%d.%m")

    # Compute total minutes for every queue that has entries across all available days
    queue_totals: list[tuple[str, int]] = []
    for q in QUEUES:
        if all(q in by_day_queue[d] for d in ordered_days):
            queue_totals.append((q, sum(by_day_queue[d][q] for d in ordered_days)))
    queue_totals.sort(key=lambda item: (item[1], item[0]))

    labels_by_q: dict[str, list[str]] = {}
    for p in places or []:
        labels_by_q.setdefault(p.queue, []).append(html.escape(p.name))

    if view == "ranking" or not queue:
        if not queue_totals:
            return t(lang, "stats_empty")
        scale_max = max(max(tot for _, tot in queue_totals), 360)
        lines = [
            t(lang, "stats_ranking_header", days=num_days, start=start_lbl, end=end_lbl),
            "",
        ]
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        for idx, (q, tot_min) in enumerate(queue_totals, start=1):
            prefix = medals.get(idx, f"{idx:2d}.")
            q_lbl = format_queue(q)
            bar = _mini_bar(tot_min, scale_max, width=8)
            tags: list[str] = []
            if q in labels_by_q:
                tags.extend(labels_by_q[q])
            elif queue == q:
                tags.append("★")
            tag_str = f" <i>({', '.join(tags)})</i>" if tags else ""
            lines.append(
                f"{prefix} <code>{q_lbl}  {bar}</code>  <b>{format_hours_total(tot_min, lang)}</b>{tag_str}"
            )
        lines.append("")
        lines.append(t(lang, "stats_ranking_footer"))
        if num_days < period_days:
            lines.append(t(lang, "stats_accumulating_note", have=num_days, target=period_days))
        return "\n".join(lines)

    q_days = [(d, by_day_queue[d][queue]) for d in ordered_days if queue in by_day_queue[d]]
    if not q_days:
        return t(lang, "stats_empty")

    total_min = sum(m for _, m in q_days)
    avg_min = int(round(total_min / len(q_days)))
    clear_days = sum(1 for _, m in q_days if m == 0)
    weekdays = t(lang, "card_weekdays").split(",")
    q_lbl = format_queue(queue)
    place_prefix = f"📍 <b>{html.escape(place_name)}</b>\n" if place_name else ""

    avg_hours_str = format_hours_total(int(round(avg_min / 6.0) * 6), lang)
    lines = [
        place_prefix + t(lang, "stats_header", days=len(q_days), start=start_lbl, end=end_lbl, q=q_lbl),
        "",
        t(lang, "stats_total_line", total=format_hours_total(total_min, lang), avg=avg_hours_str),
        t(lang, "stats_clear_days_line", clear=clear_days, days=len(q_days)),
    ]

    if len(q_days) > 1:
        min_d, min_m = min(q_days, key=lambda x: (x[1], x[0]))
        max_d, max_m = max(q_days, key=lambda x: (x[1], x[0]))
        lines.append(
            t(
                lang,
                "stats_extremes_line",
                min_day=date.fromisoformat(min_d).strftime("%d.%m"),
                min_val=format_hours_total(min_m, lang),
                max_day=date.fromisoformat(max_d).strftime("%d.%m"),
                max_val=format_hours_total(max_m, lang),
            )
        )

    lines.append("")
    if len(q_days) <= 10:
        scale_day_max = max(max(m for _, m in q_days), 360)
        lines.append(t(lang, "stats_days_title"))
        for d_iso, mins in q_days:
            dt_obj = date.fromisoformat(d_iso)
            wd = weekdays[dt_obj.weekday()] if dt_obj.weekday() < len(weekdays) else ""
            bar = _mini_bar(mins, scale_day_max, width=8)
            today_tag = t(lang, "stats_today_tag") if d_iso == today_iso else ""
            lines.append(
                f"• <code>{wd} {dt_obj.strftime('%d.%m')}  {bar}</code>  <b>{format_hours_total(mins, lang)}</b>{today_tag}"
            )
    else:
        # Group into up to 5 compact weekly buckets so 30-day captions stay crisp & under 1024 UTF-16 chars
        buckets: list[list[tuple[str, int]]] = [q_days[i : i + 7] for i in range(0, len(q_days), 7)]
        bucket_totals = [sum(m for _, m in b) for b in buckets]
        scale_wk_max = max(max(bucket_totals), 1440)
        lines.append(t(lang, "stats_weeks_title"))
        for bucket, b_tot in zip(buckets, bucket_totals):
            s_lbl = date.fromisoformat(bucket[0][0]).strftime("%d.%m")
            e_lbl = date.fromisoformat(bucket[-1][0]).strftime("%d.%m")
            span = s_lbl if s_lbl == e_lbl else f"{s_lbl}–{e_lbl}"
            bar = _mini_bar(b_tot, scale_wk_max, width=8)
            lines.append(f"• <code>{span:<11} {bar}</code>  <b>{format_hours_total(b_tot, lang)}</b>")

    if len(queue_totals) >= 2:
        least_q, least_min = queue_totals[0]
        most_q, most_min = queue_totals[-1]
        your_rank = next((i for i, (q_item, _) in enumerate(queue_totals, start=1) if q_item == queue), None)
        lines.append("")
        lines.append(t(lang, "stats_compare_title", days=num_days))
        lines.append(t(lang, "stats_compare_least", q=format_queue(least_q), total=format_hours_total(least_min, lang)))
        if your_rank is not None:
            lines.append(
                t(
                    lang,
                    "stats_compare_yours",
                    q=q_lbl,
                    rank=your_rank,
                    count=len(queue_totals),
                    total=format_hours_total(total_min, lang),
                )
            )
        lines.append(t(lang, "stats_compare_most", q=format_queue(most_q), total=format_hours_total(most_min, lang)))

    if len(q_days) < period_days:
        lines.append("")
        lines.append(t(lang, "stats_accumulating_note", have=len(q_days), target=period_days))

    return "\n".join(lines)


def inline_now_brief(
    data: dict[str, Any],
    now: datetime,
    queue: str,
    lang: str = DEFAULT_LANG,
) -> str:
    """Return a clean plain-text 1-line status preview for Telegram inline query results."""
    local_now = now.astimezone(KYIV_TZ)
    is_off, summary_html = _queue_current_summary(data, local_now, queue, lang)
    summary = summary_html.replace("<b>", "").replace("</b>", "")
    if is_off is True:
        return f"{t(lang, 'inl_now_off_prefix')} · {summary}"
    if is_off is False:
        return f"{t(lang, 'inl_now_on_prefix')} · {summary}"
    return summary


def inline_day_brief(
    data: dict[str, Any],
    day_dt: datetime,
    queue: str,
    lang: str = DEFAULT_LANG,
) -> str:
    """Return a clean plain-text 1-line schedule preview for Telegram inline query results."""
    local_day = day_dt.astimezone(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    day_ts = day_timestamp_for(local_day)
    if data.get("availability", {}).get(day_ts) == "unpublished":
        outlook = data.get("outlook")
        if isinstance(outlook, dict) and str(outlook.get("date_iso") or "") == local_day.strftime("%Y-%m-%d"):
            try:
                pct = int(round(float(outlook["chance"]) * 100))
                return t(lang, "inl_day_unpub_outlook_brief", pct=pct)
            except (KeyError, TypeError, ValueError):
                pass
        return t(lang, "inl_day_unpub_brief")

    slots = extract_day_slots(data, day_ts, queue)
    if not slots:
        return t(lang, "inl_day_unpub_brief")
    intervals = merge_slots(slots, collapse_outage_types=True)
    outages = [iv for iv in intervals if iv.state == "off"]
    if not outages:
        return t(lang, "inl_day_clear_brief")
    total_min = sum(iv.duration_minutes for iv in outages)
    ranges = ", ".join(_format_interval_range(iv.start, iv.end, local_day) for iv in outages)
    return t(lang, "inl_day_outages_brief", ranges=ranges, total=format_hours_total(total_min, lang))


def inline_all_brief(
    data: dict[str, Any],
    now: datetime,
    lang: str = DEFAULT_LANG,
) -> str:
    """Return a compact plain-text count of ON vs OFF queues right now for inline preview."""
    local_now = now.astimezone(KYIV_TZ)
    on_count = 0
    off_count = 0
    for q in QUEUES:
        is_off, _ = _queue_current_summary(data, local_now, q, lang)
        if is_off is True:
            off_count += 1
        elif is_off is False:
            on_count += 1
    return t(lang, "inl_all_brief", on=on_count, off=off_count)
