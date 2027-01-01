"""Alert evaluation engine for pre-outage warnings, power restoration, and schedule updates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from config import KYIV_TZ
from i18n import effective_tone_for_chat, t, t_tone
from schedule import (
    _slots_from_hours,
    collect_timeline_intervals,
    compute_hours_diff,
    day_timestamp_for,
    extract_day_hours,
    format_day_schedule,
    format_duration,
    format_queue,
    schedule_signature,
)
from storage import Storage, UserConfig


@dataclass(frozen=True)
class PendingAlert:
    chat_id: int
    text: str
    card_day_dt: datetime | None = None
    card_queue: str | None = None
    card_title: str | None = None


def _hours_states_equal(
    old_hours: dict[str, Any] | None,
    new_hours: dict[str, Any] | None,
    day_ts: str,
) -> bool:
    if not old_hours or not new_hours:
        return False
    old_states = [s.state for s in _slots_from_hours(old_hours, day_ts)]
    new_states = [s.state for s in _slots_from_hours(new_hours, day_ts)]
    return old_states == new_states


def seed_user_snapshots(storage: Storage, data: dict[str, Any] | None, chat_id: int, queue: str, now: datetime) -> None:
    """Record current schedule signatures as baseline when a user selects a queue."""
    if not data:
        return
    local_now = now.astimezone(KYIV_TZ)
    now_ts = int(local_now.timestamp())
    local_today = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in (0, 1):
        day_ts = day_timestamp_for(local_today + timedelta(days=offset))
        sig = schedule_signature(data, day_ts, queue)
        if sig:
            hours = extract_day_hours(data, day_ts, queue)
            storage.set_snapshot(chat_id, day_ts, queue, sig, hours=hours)
            storage.mark_notified(chat_id, f"sched_sig:{day_ts}:{queue}:{sig}", now_ts)
            if offset == 1:
                storage.mark_notified(chat_id, f"sched_pub:{day_ts}:{queue}", now_ts)


def evaluate_user_alerts(
    user: UserConfig,
    data: dict[str, Any],
    now: datetime,
    storage: Storage,
) -> list[PendingAlert]:
    """Compute all pending Telegram messages for a single active user and persist dedup state."""
    if not user.queue or user.paused:
        return []

    local_now = now.astimezone(KYIV_TZ)
    now_ts = int(local_now.timestamp())
    queue = user.queue
    lang = user.lang
    tone = effective_tone_for_chat(user.chat_id, user.tone)
    q_label = format_queue(queue)
    alerts: list[PendingAlert] = []

    today_dt = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow_dt = today_dt + timedelta(days=1)
    today_ts = day_timestamp_for(today_dt)
    tomorrow_ts = day_timestamp_for(tomorrow_dt)

    # Fetch today & tomorrow snapshots once to reduce Postgres round-trips
    today_snap = storage.get_snapshot_with_hours(user.chat_id, today_ts)
    tomorrow_snap = storage.get_snapshot_with_hours(user.chat_id, tomorrow_ts)
    had_today_before = today_snap is not None

    # 1. Schedule change & newly published tomorrow schedule alerts
    for day_dt, day_ts, label_key, snap in (
        (today_dt, today_ts, "today_title", today_snap),
        (tomorrow_dt, tomorrow_ts, "tomorrow_title", tomorrow_snap),
    ):
        sig = schedule_signature(data, day_ts, queue)
        if not sig:
            continue
        prev = (snap[0], snap[1]) if snap is not None else None
        prev_hours = snap[2] if (snap is not None and snap[0] == queue) else None
        label = t(lang, label_key)
        new_hours = extract_day_hours(data, day_ts, queue)
        sig_key = f"sched_sig:{day_ts}:{queue}:{sig}"

        if prev is None:
            # First time seeing this day: notify if tomorrow just appeared and user already tracked today
            pub_key = f"sched_pub:{day_ts}:{queue}"
            if (
                day_ts == tomorrow_ts
                and had_today_before
                and user.notify_on_change
                and not storage.was_notified(user.chat_id, pub_key)
                and not storage.was_notified(user.chat_id, sig_key)
            ):
                body = format_day_schedule(data, day_dt, queue, label, lang=lang)
                alerts.append(
                    PendingAlert(
                        chat_id=user.chat_id,
                        text=t_tone(lang, tone, "alert_tomorrow_published", body=body),
                        card_day_dt=day_dt,
                        card_queue=queue,
                        card_title=label,
                    )
                )
                storage.mark_notified(user.chat_id, pub_key, now_ts)
            storage.set_snapshot(user.chat_id, day_ts, queue, sig, hours=new_hours)
            storage.mark_notified(user.chat_id, sig_key, now_ts)
        elif prev != (queue, sig):
            storage.set_snapshot(user.chat_id, day_ts, queue, sig, hours=new_hours)
            # Never re-send an identical schedule signature we already notified (prevents A->B->A duplicates),
            # and skip no-op metadata changes where all 48 half-hour slots stayed identical.
            already_sent_sig = storage.was_notified(user.chat_id, sig_key)
            slots_unchanged = prev[0] == queue and _hours_states_equal(prev_hours, new_hours, day_ts)
            storage.mark_notified(user.chat_id, sig_key, now_ts)
            if user.notify_on_change and not already_sent_sig and not slots_unchanged:
                diff_text = compute_hours_diff(prev_hours, new_hours, day_dt, lang=lang)
                body = format_day_schedule(data, day_dt, queue, label, lang=lang)
                if diff_text:
                    body = f"{diff_text}\n\n{body}"
                alerts.append(
                    PendingAlert(
                        chat_id=user.chat_id,
                        text=t_tone(lang, tone, "alert_schedule_changed", body=body),
                        card_day_dt=day_dt,
                        card_queue=queue,
                        card_title=label,
                    )
                )

    # 2. Pre-outage and restoration alerts across today + tomorrow
    intervals = collect_timeline_intervals(data, queue, today_dt, days_ahead=2, collapse_outage_types=True)
    lead_seconds = user.lead_minutes * 60
    at_word = t(lang, "at_word")
    local_now_ts = local_now.timestamp()

    for idx, iv in enumerate(intervals):
        if iv.state == "off":
            seconds_until = iv.start.timestamp() - local_now_ts
            if 0 < seconds_until <= lead_seconds:
                event_key = f"pre_off:{int(iv.start.timestamp())}:{user.lead_minutes}"
                if not storage.was_notified(user.chat_id, event_key):
                    mins_left = max(1, int((seconds_until + 59) // 60))
                    end_label = iv.end.strftime("%H:%M")
                    if iv.end.date() > iv.start.date():
                        end_label = iv.end.strftime("%d.%m %H:%M")
                    alerts.append(
                        PendingAlert(
                            chat_id=user.chat_id,
                            text=t_tone(
                                lang,
                                tone,
                                "alert_pre_off",
                                q=q_label,
                                start=iv.start.strftime("%H:%M"),
                                mins=format_duration(mins_left, lang),
                                end=end_label,
                                dur=format_duration(iv.duration_minutes, lang),
                            ),
                        )
                    )
                    storage.mark_notified(user.chat_id, event_key, now_ts)

        elif iv.state == "on" and user.notify_on_restore and idx > 0 and intervals[idx - 1].state == "off":
            seconds_since_restore = local_now_ts - iv.start.timestamp()
            if 0 <= seconds_since_restore <= 300:
                event_key = f"restore:{int(iv.start.timestamp())}"
                if not storage.was_notified(user.chat_id, event_key):
                    next_off = next((n for n in intervals[idx + 1 :] if n.state == "off"), None)
                    extra = ""
                    if next_off:
                        day_prefix = "" if next_off.start.date() == local_now.date() else f"{next_off.start.strftime('%d.%m')} {at_word} "
                        extra = t_tone(lang, tone, "alert_restore_next", day_prefix=day_prefix, time=next_off.start.strftime("%H:%M"))
                    alerts.append(
                        PendingAlert(
                            chat_id=user.chat_id,
                            text=t_tone(lang, tone, "alert_restore", q=q_label, time=iv.start.strftime("%H:%M"), extra=extra),
                        )
                    )
                    storage.mark_notified(user.chat_id, event_key, now_ts)

    return alerts
