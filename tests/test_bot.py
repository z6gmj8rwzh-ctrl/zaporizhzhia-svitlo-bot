"""Unit tests for schedule parsing, formatting, storage, and alert evaluation."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot import (
    _edit_text_safe,
    _parse_inline_queue,
    _put_bounded,
    _send_alert_safe,
    _telegram_text_len,
    build_all_keyboard,
    build_game_keyboard,
    build_now_keyboard,
    build_schedule_keyboard,
    build_stats_keyboard,
    format_game_hub_text,
    on_callback,
    on_inline_query,
)
from card_renderer import render_schedule_card_png, render_weekly_stats_card_png
from channel_monitor import parse_channel_html
from config import KYIV_TZ
from fetcher import (
    ScheduleFetcher,
    extract_days_from_json,
    extract_git_ref_sha,
    parse_github_raw_url,
)
from game_server import GameWebServer, _is_plausible_score, verify_telegram_webapp_init_data
from i18n import STRINGS
from notifier import evaluate_user_alerts, seed_user_snapshots
from telegram.error import BadRequest
from zoe_parser import (
    _extract_target_date,
    build_payload_from_parsed,
    parse_checkenergy_json,
    parse_checkenergy_outlook,
    parse_zoe_telegram_posts,
    parse_zoe_website_html,
)
from schedule import (
    calc_day_off_minutes,
    collect_timeline_intervals,
    compute_hours_diff,
    day_has_schedule_toggle,
    format_all_queues_status,
    format_day_schedule,
    format_now_status,
    format_places_overview,
    format_weekly_stats,
    inline_all_brief,
    inline_day_brief,
    inline_now_brief,
    normalize_queue,
)
from storage import DailyQueueStat, Storage


def _build_hours(overrides: dict[str, str] | None = None) -> dict[str, str]:
    hours = {str(i): "yes" for i in range(1, 25)}
    if overrides:
        hours.update(overrides)
    return hours


class ScheduleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.today_dt = datetime(2026, 11, 25, 0, 0, tzinfo=KYIV_TZ)
        self.tomorrow_dt = self.today_dt + timedelta(days=1)
        self.today_ts = str(int(self.today_dt.timestamp()))
        self.tomorrow_ts = str(int(self.tomorrow_dt.timestamp()))

        self.sample_data = {
            "regionId": "Zaporizhzhia",
            "lastUpdated": "2026-11-25T01:30:00+00:00",
            "fact": {
                "today": int(self.today_ts),
                "update": "25.11.2026 03:30",
                "data": {
                    self.today_ts: {
                        "GPV1.1": _build_hours(
                            {
                                "6": "second",  # 05:30 - 06:00 off
                                "7": "no",      # 06:00 - 07:00 off
                                "8": "first",   # 07:00 - 07:30 off
                                "24": "second", # 23:30 - 24:00 off
                            }
                        )
                    },
                    self.tomorrow_ts: {
                        "GPV1.1": _build_hours(
                            {
                                "1": "no",      # 00:00 - 01:00 off
                                "2": "first",   # 01:00 - 01:30 off
                            }
                        )
                    },
                },
            },
            "availability": {},
            "schedule_updates": {self.today_ts: "25.11.2026 03:30"},
        }

    def test_normalize_queue(self) -> None:
        self.assertEqual(normalize_queue("1.1"), "GPV1.1")
        self.assertEqual(normalize_queue("gpv6.2"), "GPV6.2")
        self.assertIsNone(normalize_queue("9.9"))

    def test_cross_midnight_merging(self) -> None:
        intervals = collect_timeline_intervals(self.sample_data, "GPV1.1", self.today_dt, days_ahead=2)
        off_intervals = [iv for iv in intervals if iv.state == "off"]
        self.assertEqual(len(off_intervals), 2)

        self.assertEqual(off_intervals[0].start.strftime("%H:%M"), "05:30")
        self.assertEqual(off_intervals[0].end.strftime("%H:%M"), "07:30")
        self.assertEqual(off_intervals[0].duration_minutes, 120)

        # 23:30 on Nov 25 merged with 00:00-01:30 on Nov 26
        self.assertEqual(off_intervals[1].start, datetime(2026, 11, 25, 23, 30, tzinfo=KYIV_TZ))
        self.assertEqual(off_intervals[1].end, datetime(2026, 11, 26, 1, 30, tzinfo=KYIV_TZ))
        self.assertEqual(off_intervals[1].duration_minutes, 120)

    def test_format_day_schedule_and_unpublished(self) -> None:
        # Default language is Ukrainian
        today_msg = format_day_schedule(self.sample_data, self.today_dt, "GPV1.1", "Сьогодні")
        self.assertIn("05:30 – 07:30", today_msg)
        self.assertIn("23:30 – 24:00", today_msg)
        self.assertIn("2.5 год", today_msg)

        # English formatting
        today_en = format_day_schedule(self.sample_data, self.today_dt, "GPV1.1", "Today", lang="en")
        self.assertIn("Total without power", today_en)
        self.assertIn("2.5 h", today_en)

        self.sample_data["availability"][self.tomorrow_ts] = "unpublished"
        tomorrow_msg = format_day_schedule(self.sample_data, self.tomorrow_dt, "GPV1.1", "Завтра")
        self.assertIn("ще не опубліковано", tomorrow_msg)

    def test_format_day_schedule_light_windows(self) -> None:
        self.assertTrue(day_has_schedule_toggle(self.sample_data, self.today_dt, "GPV1.1"))
        light_uk = format_day_schedule(self.sample_data, self.today_dt, "GPV1.1", "Сьогодні", mode="on")
        self.assertIn("00:00 – 05:30", light_uk)
        self.assertIn("07:30 – 23:30", light_uk)
        self.assertIn("21.5 год", light_uk)
        self.assertIn("найдовше вікно", light_uk)
        self.assertIn("16 год", light_uk)

    def test_compute_hours_diff_precise_slot_delta(self) -> None:
        old_hours = _build_hours({"10": "no", "11": "no"})  # 09:00 - 11:00 off
        # Extend by 1 hour (11:00 - 12:00) and cancel 09:00 - 09:30
        new_hours = _build_hours({"10": "second", "11": "no", "12": "no"})  # 09:30 - 12:00 off
        diff = compute_hours_diff(old_hours, new_hours, self.today_dt, lang="uk")
        self.assertIsNotNone(diff)
        assert diff is not None
        self.assertIn("➕ Додано: <b>11:00 – 12:00</b>", diff)
        self.assertIn("➖ Скасовано: <s>09:00 – 09:30</s>", diff)
        self.assertIsNone(compute_hours_diff(old_hours, old_hours, self.today_dt, lang="uk"))

    def test_format_now_status(self) -> None:
        before_outage = datetime(2026, 11, 25, 5, 15, tzinfo=KYIV_TZ)
        msg_on = format_now_status(self.sample_data, before_outage, "GPV1.1")
        self.assertIn("Світло зараз є", msg_on)
        self.assertIn("05:30 – 07:30", msg_on)
        self.assertIn("через <b>15 хв</b>", msg_on)
        self.assertIn("23:30 – 24:00", msg_on)
        self.assertIn("05:15", msg_on)

        during_outage = datetime(2026, 11, 25, 6, 40, tzinfo=KYIV_TZ)
        msg_off = format_now_status(self.sample_data, during_outage, "GPV1.1", lang="ru")
        self.assertIn("Света сейчас нет", msg_off)
        self.assertIn("05:30 – 07:30", msg_off)
        self.assertIn("07:30", msg_off)
        self.assertIn("50 мин", msg_off)
        self.assertIn("%)", msg_off)
        self.assertIn("Потом свет будет", msg_off)
        self.assertIn("16 ч", msg_off)
        self.assertIn("23:30 – 24:00", msg_off)

        # Cross-midnight outage check (23:45 on Nov 25 -> restore on Nov 26 at 01:30)
        late_before_midnight = datetime(2026, 11, 25, 23, 45, tzinfo=KYIV_TZ)
        msg_late = format_now_status(self.sample_data, late_before_midnight, "GPV1.1", lang="uk")
        self.assertIn("⏳ До включення: <b>1 год 45 хв</b>", msg_late)
        self.assertNotIn("До включення: 26.11", msg_late)
        self.assertIn("🔌 Включення за графіком: 26.11 о <b>01:30</b>", msg_late)

        # Ceiling rounding: 14m 59s before 05:30 should show 15 хв (matching pre-outage alerts)
        msg_ceil = format_now_status(self.sample_data, datetime(2026, 11, 25, 5, 15, 1, tzinfo=KYIV_TZ), "GPV1.1", lang="uk")
        self.assertIn("через <b>15 хв</b>", msg_ceil)

        # Cross-midnight outage check (00:45 on Nov 26 should see 23:30 - 01:30 full span)
        cross_midnight = datetime(2026, 11, 26, 0, 45, tzinfo=KYIV_TZ)
        msg_cross = format_now_status(self.sample_data, cross_midnight, "GPV1.1", lang="uk")
        self.assertIn("23:30 – 01:30", msg_cross)
        self.assertIn("45 хв", msg_cross)

    def test_dst_spring_and_fall_alerts_and_cards(self) -> None:
        # Spring forward in Europe/Kyiv: 2026-03-29 skips 03:00 -> 04:00
        spring_day = datetime(2026, 3, 29, 0, 0, tzinfo=KYIV_TZ)
        spring_ts = str(int(spring_day.timestamp()))
        dst_data = {
            "fact": {
                "today": int(spring_ts),
                "update": "29.03.2026 01:00",
                "data": {spring_ts: {"GPV1.1": _build_hours({"5": "no"})}},  # 04:00-05:00+03:00
            },
            "availability": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "dst.db")
            try:
                user = storage.set_queue(101, "GPV1.1")
                seed_user_snapshots(storage, dst_data, 101, "GPV1.1", datetime(2026, 3, 29, 1, 0, tzinfo=KYIV_TZ))
                # At 02:47+02:00, 04:00+03:00 is 13 REAL minutes away -> pre-outage alert MUST fire!
                alerts = evaluate_user_alerts(
                    user,
                    dst_data,
                    datetime(2026, 3, 29, 2, 47, tzinfo=KYIV_TZ),
                    storage,
                )
                self.assertEqual(len(alerts), 1)
                self.assertIn("04:00", alerts[0].text)
                self.assertIn("13 хв", alerts[0].text)
            finally:
                storage.close()

        # Cards must render cleanly on both 23h spring DST and 25h fall DST days
        png_spring = render_schedule_card_png(dst_data, spring_day, "GPV1.1", "Сьогодні", lang="uk")
        self.assertIsNotNone(png_spring)
        assert png_spring is not None
        self.assertTrue(png_spring.startswith(b"\x89PNG\r\n\x1a\n"))

        fall_day = datetime(2026, 10, 25, 0, 0, tzinfo=KYIV_TZ)
        fall_ts = str(int(fall_day.timestamp()))
        fall_data = {
            "fact": {
                "today": int(fall_ts),
                "update": "25.10.2026 01:00",
                "data": {fall_ts: {"GPV1.1": _build_hours({"4": "no", "5": "no"})}},
            },
            "availability": {},
        }
        png_fall = render_schedule_card_png(fall_data, fall_day, "GPV1.1", "Сьогодні", lang="uk")
        self.assertIsNotNone(png_fall)
        assert png_fall is not None
        self.assertTrue(png_fall.startswith(b"\x89PNG\r\n\x1a\n"))


class NotifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.storage = Storage(self.db_path)

        self.today_dt = datetime(2026, 11, 25, 0, 0, tzinfo=KYIV_TZ)
        self.tomorrow_dt = self.today_dt + timedelta(days=1)
        self.today_ts = str(int(self.today_dt.timestamp()))
        self.tomorrow_ts = str(int(self.tomorrow_dt.timestamp()))

        self.data = {
            "regionId": "Zaporizhzhia",
            "lastUpdated": "2026-11-25T01:30:00+00:00",
            "fact": {
                "today": int(self.today_ts),
                "data": {
                    self.today_ts: {
                        "GPV1.1": _build_hours({"10": "no", "11": "no"}),  # 09:00 - 11:00 off
                    }
                },
            },
            "availability": {self.tomorrow_ts: "unpublished"},
        }

    def tearDown(self) -> None:
        self.storage.close()
        self.tmp.cleanup()

    def test_pre_outage_and_restore_deduplication(self) -> None:
        user = self.storage.set_queue(12345, "GPV1.1")
        seed_user_snapshots(self.storage, self.data, 12345, "GPV1.1", datetime(2026, 11, 25, 8, 0, tzinfo=KYIV_TZ))

        # Too early (08:30, 30 min before outage, lead is 15 min)
        alerts = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 8, 30, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts, [])

        # Inside lead window (08:47 -> 13 min before 09:00)
        alerts = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 8, 47, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(len(alerts), 1)
        self.assertIn("09:00", alerts[0].text)
        self.assertIn("до <b>11:00</b>", alerts[0].text)

        # Second tick 30s later must NOT re-send
        alerts_dup = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 8, 47, 30, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts_dup, [])

        # Restoration at 11:01 (default Ukrainian)
        alerts_restore = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 11, 1, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(len(alerts_restore), 1)
        self.assertIn("Час включення світла", alerts_restore[0].text)

        # No duplicate restore
        alerts_restore_dup = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 11, 2, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts_restore_dup, [])

    def test_schedule_change_and_tomorrow_published_alerts(self) -> None:
        user = self.storage.set_queue(777, "GPV1.1")
        self.assertEqual(user.lang, "uk")
        user = self.storage.set_lang(777, "en")
        self.assertEqual(user.lang, "en")
        seed_user_snapshots(self.storage, self.data, 777, "GPV1.1", datetime(2026, 11, 25, 8, 0, tzinfo=KYIV_TZ))

        # Update today's schedule and publish tomorrow
        self.data["fact"]["data"][self.today_ts]["GPV1.1"]["15"] = "no"
        self.data["fact"]["data"][self.tomorrow_ts] = {"GPV1.1": _build_hours({"8": "no"})}
        self.data["availability"].pop(self.tomorrow_ts, None)

        alerts = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 12, 0, tzinfo=KYIV_TZ), self.storage)
        texts = "\n".join(a.text for a in alerts)
        self.assertIn("Outage schedule updated", texts)
        self.assertIn("➕ Added: <b>14:00 – 15:00</b>", texts)
        self.assertIn("Tomorrow's schedule published", texts)
        self.assertEqual(len(alerts), 2)
        self.assertEqual(alerts[0].card_day_dt, self.today_dt)
        self.assertEqual(alerts[0].card_queue, "GPV1.1")
        self.assertEqual(alerts[0].card_title, "Today")
        self.assertEqual(alerts[1].card_day_dt, self.tomorrow_dt)
        self.assertEqual(alerts[1].card_queue, "GPV1.1")
        self.assertEqual(alerts[1].card_title, "Tomorrow")

        # When show_schedule_card is enabled, _send_alert_safe sends a PNG photo card
        card_user = self.storage.toggle_field(777, "show_schedule_card")
        self.assertTrue(card_user.show_schedule_card)
        fake_photo_msg = SimpleNamespace(photo=[SimpleNamespace(file_id="fid_123")])
        fake_bot = SimpleNamespace(
            send_photo=AsyncMock(return_value=fake_photo_msg),
            send_message=AsyncMock(),
        )
        fake_app = SimpleNamespace(bot=fake_bot, bot_data={})
        asyncio.run(_send_alert_safe(fake_app, self.storage, card_user, alerts[0], self.data))
        fake_bot.send_photo.assert_awaited_once()
        fake_bot.send_message.assert_not_awaited()
        sent_photo = fake_bot.send_photo.await_args.kwargs["photo"]
        self.assertTrue(isinstance(sent_photo, bytes) and sent_photo.startswith(b"\x89PNG\r\n\x1a\n"))

        # When show_schedule_card is disabled, _send_alert_safe sends plain text
        text_user = self.storage.toggle_field(777, "show_schedule_card")
        self.assertFalse(text_user.show_schedule_card)
        fake_bot.send_photo.reset_mock()
        asyncio.run(_send_alert_safe(fake_app, self.storage, text_user, alerts[0], self.data))
        fake_bot.send_photo.assert_not_awaited()
        fake_bot.send_message.assert_awaited_once()

        # No duplicate alerts on next tick
        alerts_next = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 12, 1, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts_next, [])

        # Flap A -> B -> A must NEVER re-send A, and tomorrow published must NEVER fire twice
        self.data["fact"]["data"][self.today_ts]["GPV1.1"]["15"] = "yes"  # revert back to initial A
        alerts_flap = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 12, 2, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts_flap, [])

        # Metadata-only availability flicker (hours identical) must NOT send a duplicate schedule update
        self.data["availability"][self.today_ts] = "cached"
        alerts_meta = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 12, 3, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts_meta, [])

    def test_paused_user_gets_no_alerts(self) -> None:
        self.storage.set_queue(999, "GPV1.1")
        user = self.storage.toggle_field(999, "paused")
        alerts = evaluate_user_alerts(user, self.data, datetime(2026, 11, 25, 8, 50, tzinfo=KYIV_TZ), self.storage)
        self.assertEqual(alerts, [])

    def test_schedule_card_default_off_and_png_render(self) -> None:
        user = self.storage.ensure_user(555)
        self.assertFalse(user.show_schedule_card)
        toggled = self.storage.toggle_field(555, "show_schedule_card")
        self.assertTrue(toggled.show_schedule_card)

        png_bytes = render_schedule_card_png(self.data, self.today_dt, "GPV1.1", "Сьогодні", lang="uk")
        self.assertIsNotNone(png_bytes)
        assert png_bytes is not None
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png_bytes), 5000)

        # Unpublished day returns None
        self.assertIsNone(render_schedule_card_png(self.data, self.tomorrow_dt, "GPV1.1", "Завтра", lang="uk"))

    def test_saved_places_and_all_queues_overview(self) -> None:
        self.storage.ensure_user(888)
        p1 = self.storage.add_place(888, "Дім", "GPV1.1")
        p2 = self.storage.add_place(888, "Дівчина", "GPV2.1")
        places = self.storage.list_places(888)
        self.assertEqual([p.name for p in places], ["Дім", "Дівчина"])

        # Add GPV2.1 data at 09:00-11:00 as on while GPV1.1 is off
        self.data["fact"]["data"][self.today_ts]["GPV2.1"] = _build_hours({"15": "no"})
        at_10 = datetime(2026, 11, 25, 10, 0, tzinfo=KYIV_TZ)

        all_msg = format_all_queues_status(self.data, at_10, user_queue="GPV1.1", places=places, lang="ru")
        self.assertIn("Свет есть", all_msg)
        self.assertIn("Света нет", all_msg)
        self.assertIn("<b>1.1</b> <i>(Дім)</i>", all_msg)
        self.assertIn("<b>2.1</b> <i>(Дівчина)</i>", all_msg)

        places_msg = format_places_overview(self.data, at_10, places, user_queue="GPV1.1", lang="uk")
        self.assertIn("🔴 <b>Дім</b> (1.1) ⭐", places_msg)
        self.assertIn("🟢 <b>Дівчина</b> (2.1)", places_msg)

        now_place = format_now_status(self.data, at_10, "GPV2.1", lang="uk", place_name="Дівчина")
        self.assertTrue(now_place.startswith("📍 <b>Дівчина</b>\n"))

        self.assertTrue(self.storage.delete_place(888, p2.id))
        self.assertEqual(len(self.storage.list_places(888)), 1)
        self.assertEqual(self.storage.get_place(888, p1.id), p1)

    def test_username_persistence_and_back_button(self) -> None:
        u = self.storage.set_queue(321, "GPV1.1", username="@maksim")
        self.assertEqual(u.username, "@maksim")
        self.assertEqual(u.queue, "GPV1.1")
        p_friend = self.storage.add_place(321, "друзья", "GPV4.2")

        # When viewing main queue (active_place_id=None), no Back button needed
        kb_main = build_now_keyboard("GPV1.1", lang="ru", places=[p_friend], active_place_id=None, user_queue="GPV1.1")
        main_texts = [btn.text for row in kb_main.inline_keyboard for btn in row]
        self.assertFalse(any("Назад" in txt for txt in main_texts))

        # When viewing 'друзья (4.2)', Back button for main queue (1.1) appears
        kb_friend = build_now_keyboard("GPV4.2", lang="ru", places=[p_friend], active_place_id=p_friend.id, user_queue="GPV1.1")
        friend_texts = [btn.text for row in kb_friend.inline_keyboard for btn in row]
        self.assertIn("⬅️ Назад (1.1)", friend_texts)
        self.assertIn("✅ друзья (4.2)", friend_texts)

        # In schedule keyboard, Back button must request media refresh (:1) so PNG card switches back too
        sched_kb = build_schedule_keyboard(
            self.data,
            self.today_dt,
            "GPV4.2",
            mode="off",
            lang="ru",
            places=[p_friend],
            active_place_id=p_friend.id,
            user_queue="GPV1.1",
        )
        self.assertIsNotNone(sched_kb)
        assert sched_kb is not None
        back_btns = [btn for row in sched_kb.inline_keyboard for btn in row if "Назад" in btn.text]
        self.assertEqual(len(back_btns), 1)
        self.assertTrue(str(back_btns[0].callback_data).endswith(":GPV1.1:0:1"))


class ChannelMonitorTests(unittest.TestCase):
    def test_parse_channel_html(self) -> None:
        sample_html = """
        <div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="Zaporizhzhyaoblenergo_news/3690">
            <time datetime="2026-12-02T19:11:54+00:00"></time>
            <div class="tgme_widget_message_text js-message_text">3 грудня по Запорізькій області діятимуть ГПВ<br>1.1: 00:00 – 00:30</div>
          </div>
        </div>
        """
        posts = parse_channel_html("Zaporizhzhyaoblenergo_news", "@Zaporizhzhyaoblenergo_news", sample_html)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].numeric_id, 3690)
        self.assertIn("3 грудня", posts[0].text)
        self.assertEqual(posts[0].url, "https://t.me/Zaporizhzhyaoblenergo_news/3690")


class DirectZoeParserTests(unittest.TestCase):
    def test_zoe_website_newest_post_and_anti_rollback(self) -> None:
        sample_html = """
        <article id="post-393692">
          <h2>ОНОВЛЕНО ГПВ НА 3 ГРУДНЯ ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ (оновлено 01:53)</h2>
          <div class="content"><p>
            1.1: 00:00 &#8211; 02:00<br />
            1.2: 00:30 &#8211; 05:30<br />
            2.1: 05:00 &#8211; 10:00<br />
            2.2: не вимикається<br />
            3.1: 14:30 &#8211; 19:30<br />
            3.2: 16:00 &#8211; 21:00<br />
            4.1: 00:30 &#8211; 05:30, 10:00 &#8211; 15:00<br />
            4.2: 14:30 &#8211; 19:30<br />
            5.1: 10:00 &#8211; 15:00<br />
            5.2: 12:00 &#8211; 17:00<br />
            6.1: 07:30 &#8211; 12:30<br />
            6.2: 08:30 &#8211; 13:30
          </p></div>
        </article>
        <article id="post-393691">
          <h2>ОНОВЛЕНО ГПВ НА 3 ГРУДНЯ ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ (оновлено 01:12)</h2>
          <div class="content"><p>
            1.1: 00:00 &#8211; 03:00<br />
            1.2: 00:30 &#8211; 05:30<br />
            2.1: 05:00 &#8211; 10:00<br />
            2.2: 01:00 &#8211; 06:00<br />
            3.1: 14:30 &#8211; 19:30<br />
            3.2: 16:00 &#8211; 21:00<br />
            4.1: 00:30 &#8211; 05:30, 10:00 &#8211; 15:00<br />
            4.2: 02:30 &#8211; 07:30<br />
            5.1: 10:00 &#8211; 15:00<br />
            5.2: 12:00 &#8211; 17:00<br />
            6.1: 07:30 &#8211; 12:30<br />
            6.2: 08:30 &#8211; 13:30
          </p></div>
        </article>
        """
        now = datetime(2026, 12, 3, 2, 0, tzinfo=KYIV_TZ)
        days = parse_zoe_website_html(sample_html, now=now)
        day_ts = str(int(datetime(2026, 12, 3, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        self.assertIn(day_ts, days)
        parsed = days[day_ts]
        self.assertEqual(parsed.post_id, 393692)
        self.assertEqual(parsed.updated_label, "03.12.2026 01:53")
        # 1.1 is 00:00-02:00 (not stale 00:00-03:00)
        self.assertEqual(parsed.queues["GPV1.1"]["2"], "no")
        self.assertEqual(parsed.queues["GPV1.1"]["3"], "yes")
        # 2.2 is "не вимикається" -> all yes
        self.assertTrue(all(v == "yes" for v in parsed.queues["GPV2.2"].values()))
        # 4.1 starts at 00:30 -> hour 1 is 'second', ends 05:30 -> hour 6 is 'first'
        self.assertEqual(parsed.queues["GPV4.1"]["1"], "second")
        self.assertEqual(parsed.queues["GPV4.1"]["6"], "first")

        # Anti-rollback: stale GitHub JSON (01:12) must NOT overwrite fresher zoe_web (01:53)
        with tempfile.TemporaryDirectory() as tmp:
            fetcher = ScheduleFetcher("", "", Path(tmp) / "cache.json")
            merged1 = fetcher.merge_candidates([days], now=now)
            self.assertIsNotNone(merged1)
            stale_github = {
                "fact": {
                    "today": int(day_ts),
                    "update": "03.12.2026 01:12",
                    "data": {day_ts: {"GPV1.1": _build_hours({"1": "no", "2": "no", "3": "no"})}},
                },
                "schedule_updates": {day_ts: "03.12.2026 01:12"},
            }
            merged2 = fetcher.merge_candidates([extract_days_from_json(stale_github)], now=now)
            self.assertIsNotNone(merged2)
            assert merged2 is not None
            self.assertEqual(merged2["fact"]["data"][day_ts]["GPV1.1"]["3"], "yes")
            self.assertEqual(merged2["schedule_updates"][day_ts], "03.12.2026 01:53")

    def test_zoe_telegram_multiline_and_date_typo_guard(self) -> None:
        from channel_monitor import ChannelPost

        valid_post = ChannelPost(
            channel="Zaporizhzhyaoblenergo_news",
            channel_label="@Zaporizhzhyaoblenergo_news",
            post_id="Zaporizhzhyaoblenergo_news/3690",
            numeric_id=3690,
            published_at=datetime(2026, 12, 2, 19, 11, tzinfo=KYIV_TZ),
            text=(
                "3 грудня по Запорізькій області будуть застосовані ГПВ.\n"
                "⚡ Черга 1.1\nз 00:00 до 00:30\nз 11:30 до 16:30\n"
                "⚡ Черга 1.2\nз 10:00 до 15:00\n"
                "⚡ Черга 2.1\nз 05:30 до 10:30\n"
                "⚡ Черга 2.2\nз 04:00 до 09:00\n"
                "⚡ Черга 3.1\nз 00:00 до 00:30\n"
                "⚡ Черга 3.2\nз 16:00 до 21:00\n"
                "Також з 00:00 до 24:00 діятимуть ГОП."
            ),
            url="https://t.me/Zaporizhzhyaoblenergo_news/3690",
        )
        typo_post = ChannelPost(
            channel="Zaporizhzhyaoblenergo_news",
            channel_label="@Zaporizhzhyaoblenergo_news",
            post_id="Zaporizhzhyaoblenergo_news/3689",
            numeric_id=3689,
            published_at=datetime(2026, 12, 2, 15, 39, tzinfo=KYIV_TZ),
            text="Оновлено ГПВ на 02 листопада по Запорізькій області.\n1.1: 04:00 - 09:00\n1.2: 04:00 - 06:00\n2.1: 10:00 - 11:30\n2.2: 08:30 - 13:30\n3.1: 15:30 - 16:30\n3.2: 10:00 - 15:00",
            url="https://t.me/Zaporizhzhyaoblenergo_news/3689",
        )
        now = datetime(2026, 12, 2, 19, 15, tzinfo=KYIV_TZ)
        days = parse_zoe_telegram_posts([typo_post, valid_post], now=now)
        dec3_ts = str(int(datetime(2026, 12, 3, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        self.assertEqual(list(days.keys()), [dec3_ts])
        self.assertEqual(days[dec3_ts].queues["GPV1.1"]["1"], "first")
        self.assertEqual(days[dec3_ts].queues["GPV1.1"]["12"], "second")
        self.assertEqual(days[dec3_ts].queues["GPV1.1"]["17"], "first")
        # GOP footer 'з 00:00 до 24:00' must NOT leak into GPV3.2
        self.assertEqual(days[dec3_ts].queues["GPV3.2"]["1"], "yes")
        self.assertEqual(days[dec3_ts].queues["GPV3.2"]["17"], "no")

    def test_github_updates_never_freeze_or_rollback(self) -> None:
        now = datetime(2026, 12, 16, 6, 30, tzinfo=KYIV_TZ)
        day_ts = str(int(datetime(2026, 12, 16, 0, 0, tzinfo=KYIV_TZ).timestamp()))

        # 1) Initial zoe_web post WITHOUT '(оновлено HH:MM)' (updated_at=None)
        initial_web_html = """
        <article id="post-394070">
          <h2>16 ГРУДНЯ ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ ДІЯТИМУТЬ ГПВ</h2>
          <div class="content"><p>
            1.1: 00:00 – 05:00<br />1.2: 00:00 – 04:00<br />2.1: 05:00 – 10:00<br />
            2.2: 05:00 – 10:00<br />3.1: 04:00 – 09:00<br />3.2: 00:00 – 04:00<br />
            4.1: 00:00 – 05:00, 09:00 – 14:00<br />4.2: 00:00 – 03:30<br />
            5.1: 04:00 – 09:00<br />5.2: 10:00 – 15:00<br />6.1: 00:00 – 04:00<br />6.2: 06:30 – 10:30
          </p></div>
        </article>
        """
        web_initial = parse_zoe_website_html(initial_web_html, now=now)
        self.assertIsNone(web_initial[day_ts].updated_at)

        with tempfile.TemporaryDirectory() as tmp:
            fetcher = ScheduleFetcher("", "", Path(tmp) / "cache.json")
            fetcher.merge_candidates([web_initial], now=now)
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["10"], "no")

            # 2) Timestamped GitHub update (06:18) MUST replace the timestamp-less initial zoe_web post
            gh_0618 = {
                "lastUpdated": "2026-12-16T04:20:00+00:00",
                "fact": {
                    "today": int(day_ts),
                    "update": "16.12.2026 06:18",
                    "data": {day_ts: {"GPV4.1": _build_hours({"13": "no", "14": "no"})}},
                },
                "schedule_updates": {day_ts: "16.12.2026 06:18"},
            }
            fetcher.merge_candidates([extract_days_from_json(gh_0618)], now=now)
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["10"], "yes")
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["13"], "no")

            # 3) Timestamp-less initial zoe_web post MUST NOT roll back the 06:18 GitHub update
            fetcher.merge_candidates([web_initial], now=now)
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["10"], "yes")
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["13"], "no")

            # 4) Same-minute GitHub correction with newer lastUpdated MUST apply
            gh_0618_v2 = {
                "lastUpdated": "2026-12-16T04:30:00+00:00",
                "fact": {
                    "today": int(day_ts),
                    "update": "16.12.2026 06:18",
                    "data": {day_ts: {"GPV4.1": _build_hours({"13": "no", "14": "no", "15": "no"})}},
                },
                "schedule_updates": {day_ts: "16.12.2026 06:18"},
            }
            fetcher.merge_candidates([extract_days_from_json(gh_0618_v2, now=now)], now=now)
            self.assertEqual(fetcher.data["fact"]["data"][day_ts]["GPV4.1"]["15"], "no")

    def test_future_update_timestamp_and_fastly_cdn_rollback_regression(self) -> None:
        """Replays the exact Dec 21-22 incident: yaroslav future '22.12 23:45' and Fastly CDN ping-pong."""
        dec21_ts = str(int(datetime(2026, 12, 21, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        dec22_ts = str(int(datetime(2026, 12, 22, 0, 0, tzinfo=KYIV_TZ).timestamp()))

        yaro_2346 = {
            "lastUpdated": "2026-12-21T21:46:59Z",
            "fact": {
                "today": int(dec21_ts),
                "update": "22.12.2026 23:45",  # mirror glued Dec 22 date with 23:45 time
                "data": {dec22_ts: {"GPV4.1": _build_hours({"6": "second", "7": "no"})}},
            },
        }
        milk_2351_stale = {
            "lastUpdated": "2026-12-21T21:51:00Z",
            "fact": {
                "today": int(dec21_ts),
                "update": "21.12.2026 23:45",
                "data": {dec22_ts: {"GPV4.1": _build_hours({"5": "no", "6": "no", "7": "no"})}},
            },
            "schedule_updates": {dec21_ts: "21.12.2026 23:45"},
        }
        milk_0000_new = {
            "lastUpdated": "2026-12-21T22:00:02Z",
            "fact": {
                "today": int(dec22_ts),
                "update": "21.12.2026 23:45",
                "data": {dec22_ts: {"GPV4.1": _build_hours({"6": "second", "7": "no"})}},
            },
        }
        yaro_0005_future_bug = {
            "lastUpdated": "2026-12-21T22:05:29Z",
            "fact": {
                "today": int(dec22_ts),
                "update": "22.12.2026 23:45",  # 23.5h in the future at 00:05 Kyiv!
                "data": {dec22_ts: {"GPV4.1": _build_hours({"6": "second", "7": "no"})}},
            },
        }
        yaro_1416_real_update = {
            "lastUpdated": "2026-12-22T12:16:25Z",
            "fact": {
                "today": int(dec22_ts),
                "update": "22.12.2026 14:12",
                "data": {dec22_ts: {"GPV4.1": _build_hours({"17": "no", "18": "no"})}},
            },
        }

        with tempfile.TemporaryDirectory() as tmp:
            fetcher = ScheduleFetcher("", "", Path(tmp) / "cache.json")

            # 1) At 23:47 Kyiv, yaroslav has Dec 22 update (sanitized to 21.12 23:45)
            t1 = datetime(2026, 12, 21, 23, 47, tzinfo=KYIV_TZ)
            fetcher.merge_candidates([extract_days_from_json(yaro_2346, now=t1)], now=t1)
            self.assertEqual(fetcher.data["fact"]["data"][dec22_ts]["GPV4.1"]["5"], "yes")
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "21.12.2026 23:45")

            # 2) At 23:52 Kyiv, stale milkmann commit MUST NOT roll back Dec 22
            t2 = datetime(2026, 12, 21, 23, 52, tzinfo=KYIV_TZ)
            fetcher.merge_candidates([extract_days_from_json(milk_2351_stale, now=t2)], now=t2)
            self.assertEqual(fetcher.data["fact"]["data"][dec22_ts]["GPV4.1"]["5"], "yes")

            # 3) Per-URL CDN guard rejects stale response after newer commit
            url = "https://example.test/milkmann.json"
            accepted_new = fetcher._accept_json_for_url(url, milk_0000_new, etag="e2")
            accepted_stale = fetcher._accept_json_for_url(url, milk_2351_stale, etag="e1")
            self.assertIs(accepted_stale, accepted_new)

            # 4) At 00:07 Kyiv, yaroslav's future '22.12.2026 23:45' is sanitized to '21.12.2026 23:45'
            t3 = datetime(2026, 12, 22, 0, 7, tzinfo=KYIV_TZ)
            fetcher.merge_candidates([extract_days_from_json(yaro_0005_future_bug, now=t3)], now=t3)
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "21.12.2026 23:45")

            # 5) At 14:17 Kyiv, real 14:12 update MUST apply (NOT frozen by future timestamp!)
            t4 = datetime(2026, 12, 22, 14, 17, tzinfo=KYIV_TZ)
            fetcher.merge_candidates([extract_days_from_json(yaro_1416_real_update, now=t4)], now=t4)
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "22.12.2026 14:12")
            self.assertEqual(fetcher.data["fact"]["data"][dec22_ts]["GPV4.1"]["17"], "no")
            self.assertEqual(fetcher.data["fact"]["data"][dec22_ts]["GPV4.1"]["7"], "yes")

            # Atomic cache write leaves no stray .tmp file
            self.assertTrue((Path(tmp) / "cache.json").is_file())
            self.assertFalse((Path(tmp) / "cache.json.tmp").exists())

    def test_parser_dot_time_and_deterministic_payload_fallback(self) -> None:
        from datetime import date

        ref = date(2026, 12, 22)
        # Dot-formatted time '12.10' must NOT be misparsed as Oct 12 when Dec 22 is present
        self.assertEqual(_extract_target_date("Оновлено о 12.10 графік на 22 грудня", ref), date(2026, 12, 22))
        self.assertEqual(_extract_target_date("Станом на 14.12 графік на 22.12.2026", ref), date(2026, 12, 22))
        self.assertIsNone(_extract_target_date("Оновлено 12.10 без дати", ref))

        # Payload without updated_label uses payload_ts instead of volatile now_kyiv
        dec22_dt = datetime(2026, 12, 22, 0, 0, tzinfo=KYIV_TZ)
        dec22_ts = str(int(dec22_dt.timestamp()))
        from zoe_parser import ParsedDaySchedule

        day = ParsedDaySchedule(
            day_dt=dec22_dt,
            day_ts=dec22_ts,
            queues={"GPV1.1": _build_hours()},
            updated_at=None,
            updated_label=None,
            source="github",
            payload_ts=datetime(2026, 12, 21, 20, 45, tzinfo=KYIV_TZ),
        )
        p1 = build_payload_from_parsed({dec22_ts: day}, now=datetime(2026, 12, 22, 10, 0, tzinfo=KYIV_TZ))
        p2 = build_payload_from_parsed({dec22_ts: day}, now=datetime(2026, 12, 22, 10, 5, tzinfo=KYIV_TZ))
        assert p1 is not None and p2 is not None
        self.assertEqual(p1["fact"]["update"], "21.12.2026 20:45")
        self.assertEqual(p1["fact"]["update"], p2["fact"]["update"])
        self.assertEqual(p1["lastUpdated"], p2["lastUpdated"])

    def test_bot_helpers_and_storage_rollback(self) -> None:
        # Visible Telegram text length ignores HTML tags and counts UTF-16 code units (emoji = 2)
        self.assertEqual(_telegram_text_len("<b>1234</b> 🔴"), 7)
        self.assertEqual(_telegram_text_len("a &amp; b"), 5)

        # FIFO bounded cache evicts oldest entry instead of wiping all
        c: dict[str, int] = {}
        for i in range(4):
            _put_bounded(c, f"k{i}", i, max_size=3)
        self.assertEqual(list(c.keys()), ["k1", "k2", "k3"])

        # _edit_text_safe swallows benign BadRequest and re-raises others
        q_ok = SimpleNamespace(edit_message_text=AsyncMock(side_effect=BadRequest("Message is not modified")))
        asyncio.run(_edit_text_safe(q_ok, "hi"))
        q_err = SimpleNamespace(edit_message_text=AsyncMock(side_effect=BadRequest("Bad HTML tag")))
        with self.assertRaises(BadRequest):
            asyncio.run(_edit_text_safe(q_err, "<b>bad"))

        # Storage snapshot_with_hours and Postgres rollback safety
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "rb.db")
            try:
                hours = _build_hours({"10": "no"})
                storage.set_snapshot(42, "1797890400", "GPV4.1", "abc123", hours=hours)
                full = storage.get_snapshot_with_hours(42, "1797890400")
                self.assertEqual(full, ("GPV4.1", "abc123", hours))

                # Simulate Postgres transaction failure: rollback() MUST be called
                class _FakePgConn:
                    closed = False
                    rolled_back = False

                    def commit(self) -> None:
                        pass

                    def rollback(self) -> None:
                        self.rolled_back = True

                fake_conn = _FakePgConn()
                storage._is_pg = True
                storage._pg_conn = fake_conn
                with self.assertRaises(RuntimeError):
                    storage._run_tx(lambda _conn: (_ for _ in ()).throw(RuntimeError("boom")))
                self.assertTrue(fake_conn.rolled_back)
                storage._is_pg = False
                storage._pg_conn = None
            finally:
                storage.close()

    def test_parse_checkenergy_json_and_mirror_anti_ping_pong(self) -> None:
        now = datetime(2026, 12, 22, 15, 38, tzinfo=KYIV_TZ)
        dec22_ts = str(int(datetime(2026, 12, 22, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        dec23_ts = str(int(datetime(2026, 12, 23, 0, 0, tzinfo=KYIV_TZ).timestamp()))

        ce_payload = {
            "days": {
                "2026-12-22": {
                    "date": "22 грудня 2026",
                    "updated_time": "15:35",
                    "status": "gpv",
                    "queues": {
                        "1.1": "17:00 – 19:30",
                        "1.2": "17:00 – 19:30, 23:30 – 24:00",
                        "2.1": "не вимикається",
                        "2.2": "07:30 – 10:30",
                        "3.1": "19:00 – 24:00",
                        "3.2": "",
                        "4.1": "23:30 – 24:00",
                        "4.2": "19:00 – 24:00",
                        "5.1": "17:00 – 20:30",
                        "5.2": "17:00 – 21:30",
                        "6.1": "21:00 – 24:00",
                        "6.2": "10:00 – 12:30",
                    },
                },
                "2026-12-23": {
                    "date": "23 грудня 2026",
                    "updated_time": None,
                    "status": "no_gpv",
                    "queues": {},
                },
                "2026-12-24": {
                    "date": "24 грудня 2026",
                    "status": "unpublished",
                    "queues": {},
                },
            },
            "changed_at": "2026-12-22T15:37+02:00",
        }

        days = parse_checkenergy_json(ce_payload, now=now)
        self.assertIn(dec22_ts, days)
        self.assertIn(dec23_ts, days)
        self.assertEqual(len(days), 2)  # unpublished Dec 24 skipped

        d22 = days[dec22_ts]
        self.assertEqual(d22.source, "checkenergy")
        self.assertEqual(d22.updated_label, "22.12.2026 15:35")
        self.assertEqual(d22.queues["GPV1.1"]["18"], "no")
        self.assertEqual(d22.queues["GPV1.1"]["20"], "first")
        self.assertTrue(all(v == "yes" for v in d22.queues["GPV2.1"].values()))
        self.assertTrue(all(v == "yes" for v in d22.queues["GPV3.2"].values()))

        d23 = days[dec23_ts]
        self.assertTrue(d23.no_gpv)
        self.assertTrue(all(v == "yes" for v in d23.queues["GPV1.1"].values()))

        # Corrupt numeric string must reject that day rather than turning outage into all-day light
        corrupt = {
            "days": {
                "2026-12-22": {
                    "status": "gpv",
                    "queues": {
                        "1.1": "17??99",
                        "1.2": "17:00 – 19:30",
                        "2.1": "17:00 – 19:30",
                        "2.2": "17:00 – 19:30",
                        "3.1": "17:00 – 19:30",
                        "3.2": "17:00 – 19:30",
                    },
                }
            }
        }
        self.assertEqual(parse_checkenergy_json(corrupt, now=now), {})

        # Anti-ping-pong between checkenergy and GitHub mirrors:
        with tempfile.TemporaryDirectory() as tmp:
            fetcher = ScheduleFetcher("", "", Path(tmp) / "cache.json", checkenergy_url="")
            # 1) checkenergy delivers 15:35 at 15:37
            fetcher.merge_candidates([days], now=now)
            v1 = fetcher.content_version
            self.assertEqual(fetcher._day_cache[dec22_ts].source, "checkenergy")
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "22.12.2026 15:35")

            # 2) Same 15:35 from GitHub arriving later (15:45) MUST NOT replace checkenergy (source_pref 1 > 0)
            gh_same_1535 = {
                "lastUpdated": "2026-12-22T13:45:01Z",
                "fact": {
                    "today": int(dec22_ts),
                    "update": "22.12.2026 15:35",
                    "data": {dec22_ts: {"GPV1.1": _build_hours({"18": "no", "19": "no", "20": "first"})}},
                },
                "schedule_updates": {dec22_ts: "22.12.2026 15:35"},
            }
            fetcher.merge_candidates([extract_days_from_json(gh_same_1535, now=now)], now=now)
            self.assertEqual(fetcher._day_cache[dec22_ts].source, "checkenergy")
            self.assertEqual(fetcher.content_version, v1)

            # 3) Newer GitHub update (16:10) MUST replace checkenergy (15:35) immediately
            t_later = datetime(2026, 12, 22, 16, 15, tzinfo=KYIV_TZ)
            gh_newer_1610 = {
                "lastUpdated": "2026-12-22T14:13:00Z",
                "fact": {
                    "today": int(dec22_ts),
                    "update": "22.12.2026 16:10",
                    "data": {dec22_ts: {"GPV1.1": _build_hours({"21": "no"})}},
                },
                "schedule_updates": {dec22_ts: "22.12.2026 16:10"},
            }
            fetcher.merge_candidates([extract_days_from_json(gh_newer_1610, now=t_later)], now=t_later)
            self.assertEqual(fetcher._day_cache[dec22_ts].source, "github")
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "22.12.2026 16:10")
            self.assertNotEqual(fetcher.content_version, v1)

            # 4) Stale checkenergy (15:35) MUST NOT roll back GitHub (16:10)
            fetcher.merge_candidates([days], now=t_later)
            self.assertEqual(fetcher._day_cache[dec22_ts].source, "github")
            self.assertEqual(fetcher.data["schedule_updates"][dec22_ts], "22.12.2026 16:10")

    def test_github_info_refs_sha_and_zero_cdn_fetch(self) -> None:
        self.assertEqual(
            parse_github_raw_url("https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/main/data/Zaporizhzhiaoblenergo.json"),
            ("milkmann/gpv-zoe-zaporizhzhia", "main", "data/Zaporizhzhiaoblenergo.json"),
        )
        self.assertEqual(
            parse_github_raw_url("https://raw.githubusercontent.com/org/repo/refs/heads/main/a/b.json"),
            ("org/repo", "main", "a/b.json"),
        )
        self.assertIsNone(parse_github_raw_url("https://example.com/data.json"))

        sha1 = "a" * 40
        sha2 = "b" * 40
        pkt_standard = (
            "001e# service=git-upload-pack\n"
            f"00000155{sha1} HEAD\x00multi_ack thin-pack\n"
            f"003f{sha1} refs/heads/main\n"
            f"0046{sha2} refs/heads/main-backup\n"
            "0000"
        )
        self.assertEqual(extract_git_ref_sha(pkt_standard, "main"), sha1)
        self.assertEqual(extract_git_ref_sha(pkt_standard, "main-backup"), sha2)
        self.assertIsNone(extract_git_ref_sha(pkt_standard, "dev"))

        # First-line pkt after flush packet (0000 + 4-hex len + 40-hex sha + \x00 capabilities)
        pkt_first = f"001e# service=git-upload-pack\n00000120{sha2} refs/heads/main\x00side-band\n0000"
        self.assertEqual(extract_git_ref_sha(pkt_first, "main"), sha2)

        # End-to-end mocked _fetch_json: SHA unchanged skips raw download; new SHA fetches raw@sha; 429 falls back
        raw_url = "https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/main/data/Zaporizhzhiaoblenergo.json"
        info_url = "https://github.com/milkmann/gpv-zoe-zaporizhzhia.git/info/refs?service=git-upload-pack"
        dec22_ts = str(int(datetime(2026, 12, 22, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        payload_v1 = {
            "lastUpdated": "2026-12-22T12:15:00Z",
            "fact": {"today": int(dec22_ts), "update": "22.12.2026 14:12", "data": {dec22_ts: {"GPV1.1": _build_hours({"18": "no"})}}},
        }
        payload_v2 = {
            "lastUpdated": "2026-12-22T13:45:00Z",
            "fact": {"today": int(dec22_ts), "update": "22.12.2026 15:35", "data": {dec22_ts: {"GPV1.1": _build_hours({"19": "no"})}}},
        }

        class _FakeResp:
            def __init__(self, status_code: int, text: str = "", json_data: dict | None = None, headers: dict | None = None) -> None:
                self.status_code = status_code
                self.text = text
                self._json = json_data
                self.headers = headers or {}
                self.content = text.encode("utf-8")

            def raise_for_status(self) -> None:
                if self.status_code >= 400:
                    raise RuntimeError(f"HTTP {self.status_code}")

            def json(self) -> dict:
                assert self._json is not None
                return self._json

        async def _run_scenario() -> None:
            calls: list[str] = []
            state = {"sha": sha1, "rate_limited": False}

            class _FakeClient:
                is_closed = False

                async def get(self, url: str, **_kwargs: object) -> _FakeResp:
                    calls.append(url)
                    if url == info_url:
                        if state["rate_limited"]:
                            return _FakeResp(429, headers={"retry-after": "60"})
                        return _FakeResp(200, text=f"001e# service=git-upload-pack\n0000003f{state['sha']} refs/heads/main\n0000")
                    if url == f"https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/{sha1}/data/Zaporizhzhiaoblenergo.json":
                        return _FakeResp(200, json_data=payload_v1, headers={"etag": "e1"})
                    if url == f"https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/{sha2}/data/Zaporizhzhiaoblenergo.json":
                        return _FakeResp(200, json_data=payload_v2, headers={"etag": "e2"})
                    if url == raw_url:
                        return _FakeResp(304)
                    raise AssertionError(f"Unexpected URL: {url}")

            with tempfile.TemporaryDirectory() as tmp:
                fetcher = ScheduleFetcher(raw_url, "", Path(tmp) / "cache.json", zoe_schedule_url="", zoe_tg_url="", checkenergy_url="")
                fetcher._client = _FakeClient()  # type: ignore[assignment]

                # 1) First call: info/refs + raw@sha1
                p1, fresh1 = await fetcher._fetch_json(raw_url)
                self.assertTrue(fresh1)
                self.assertEqual(p1, payload_v1)
                self.assertEqual(len(calls), 2)

                # 2) Same SHA: ONLY info/refs, NO raw fetch!
                p1_cached, fresh1_cached = await fetcher._fetch_json(raw_url)
                self.assertFalse(fresh1_cached)
                self.assertEqual(p1_cached, payload_v1)
                self.assertEqual(len(calls), 3)
                self.assertEqual(calls[-1], info_url)

                # 3) New SHA: info/refs + raw@sha2 immediately (0s CDN delay)
                state["sha"] = sha2
                p2, fresh2 = await fetcher._fetch_json(raw_url)
                self.assertTrue(fresh2)
                self.assertEqual(p2, payload_v2)
                self.assertEqual(calls[-1], f"https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/{sha2}/data/Zaporizhzhiaoblenergo.json")

                # 4) On 429 from info/refs: transparently falls back to direct raw_url (304 cache hit)
                state["rate_limited"] = True
                p2_fb, fresh2_fb = await fetcher._fetch_json(raw_url)
                self.assertFalse(fresh2_fb)
                self.assertEqual(p2_fb, payload_v2)
                self.assertEqual(calls[-1], raw_url)

        asyncio.run(_run_scenario())

    def test_checkenergy_unchanged_bytes_fast_skip(self) -> None:
        raw_json = (
            '{"days":{"2026-12-22":{"updated_time":"15:35","status":"gpv","queues":{'
            '"1.1":"17:00 – 19:30","1.2":"17:00 – 19:30","2.1":"22:00 – 24:00",'
            '"2.2":"07:30 – 10:30","3.1":"19:00 – 24:00","3.2":"19:00 – 24:00"'
            '}}},"changed_at":"2026-12-22T15:37+02:00"}'
        )

        class _FakeResp:
            status_code = 200
            headers: dict[str, str] = {}
            content = raw_json.encode("utf-8")

            def raise_for_status(self) -> None:
                pass

            def json(self) -> dict:
                import json

                return json.loads(raw_json)

        async def _run() -> None:
            json_calls = 0

            class _TrackedResp(_FakeResp):
                def json(self) -> dict:
                    nonlocal json_calls
                    json_calls += 1
                    return super().json()

            class _FakeClient:
                is_closed = False

                async def get(self, _url: str, **_kwargs: object) -> _TrackedResp:
                    return _TrackedResp()

            with tempfile.TemporaryDirectory() as tmp:
                fetcher = ScheduleFetcher(
                    "", "", Path(tmp) / "cache.json",
                    zoe_schedule_url="", zoe_tg_url="",
                    checkenergy_url="https://checkenergy.zp.ua/api/schedule",
                )
                fetcher._client = _FakeClient()  # type: ignore[assignment]
                now = datetime(2026, 12, 22, 15, 38, tzinfo=KYIV_TZ)

                d1, fresh1, ok1, _ = await fetcher._fetch_checkenergy(now)
                self.assertTrue(ok1 and fresh1 and d1)
                self.assertEqual(json_calls, 1)

                # Identical bytes on second tick -> zero JSON parsing!
                d2, fresh2, ok2, _ = await fetcher._fetch_checkenergy(now)
                self.assertTrue(ok2 and not fresh2 and d2 == d1)
                self.assertEqual(json_calls, 1)

        asyncio.run(_run())

    def test_partial_queues_under_six_and_missing_queue_backfill(self) -> None:
        """Replays Dec 26-27: 1-queue ZOE/checkenergy updates and yaroslav omitting no-outage queues."""
        now26 = datetime(2026, 12, 26, 17, 45, tzinfo=KYIV_TZ)
        dec26_ts = str(int(datetime(2026, 12, 26, 0, 0, tzinfo=KYIV_TZ).timestamp()))

        # 1) checkenergy with only 1 active queue (1.1: 21:00-24:00) MUST parse and backfill other 11 queues as 'yes'
        ce_one_queue = {
            "days": {
                "2026-12-26": {
                    "date": "26 грудня 2026",
                    "updated_time": "17:39",
                    "status": "gpv",
                    "queues": {"1.1": "21:00 – 24:00"},
                }
            },
            "changed_at": "2026-12-26T17:40+02:00",
        }
        ce_days = parse_checkenergy_json(ce_one_queue, now=now26)
        self.assertIn(dec26_ts, ce_days)
        self.assertEqual(len(ce_days[dec26_ts].queues), 12)
        self.assertEqual(ce_days[dec26_ts].queues["GPV1.1"]["22"], "no")
        self.assertTrue(all(v == "yes" for v in ce_days[dec26_ts].queues["GPV2.1"].values()))
        self.assertTrue(all(v == "yes" for v in ce_days[dec26_ts].queues["GPV4.1"].values()))

        # 2) zoe.com.ua HTML with 1-queue newest post (post-394379, 17:39) MUST beat older 12-queue post (07:25)
        zoe_html = """
        <article id="post-394379">
          <h2>ОНОВЛЕНО ГПВ НА 26 ГРУДНЯ ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ (оновлено 17:39)</h2>
          <div class="content"><p>
            Години відсутності електропостачання по чергам (підчергам):<br />
            1.1: 21:00 – 24:00
          </p></div>
        </article>
        <article id="post-394370">
          <h2>ОНОВЛЕНО ГПВ НА 26 ГРУДНЯ ПО ЗАПОРІЗЬКІЙ ОБЛАСТІ (оновлено 07:25)</h2>
          <div class="content"><p>
            1.1: 21:00 – 24:00<br />1.2: 07:30 – 12:30<br />4.1: 12:00 – 17:00<br />
            4.2: 12:00 – 17:00<br />5.1: 07:30 – 12:30<br />6.1: 16:30 – 20:30
          </p></div>
        </article>
        """
        web_days = parse_zoe_website_html(zoe_html, now=now26)
        self.assertIn(dec26_ts, web_days)
        self.assertEqual(web_days[dec26_ts].post_id, 394379)
        self.assertEqual(web_days[dec26_ts].updated_label, "26.12.2026 17:39")
        self.assertEqual(web_days[dec26_ts].queues["GPV1.1"]["22"], "no")
        self.assertTrue(all(v == "yes" for v in web_days[dec26_ts].queues["GPV4.1"].values()))

        # 3) extract_days_from_json MUST backfill omitted queues (e.g. yaroslav2901 Dec 27 omitting 2.1..5.2)
        now27 = datetime(2026, 12, 27, 0, 25, tzinfo=KYIV_TZ)
        dec27_ts = str(int(datetime(2026, 12, 27, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        dec28_ts = str(int(datetime(2026, 12, 28, 0, 0, tzinfo=KYIV_TZ).timestamp()))
        yaro_partial = {
            "lastUpdated": "2026-12-26T22:02:00Z",
            "fact": {
                "today": int(dec27_ts),
                "update": "27.12.2026 00:02",
                "data": {
                    dec27_ts: {
                        "GPV1.1": _build_hours({"22": "no", "23": "no", "24": "no"}),
                        "GPV4.1": _build_hours({"13": "no", "14": "no", "15": "no", "16": "no", "17": "no"}),
                    },
                    dec28_ts: {"GPV1.1": _build_hours()},
                },
            },
            "availability": {dec28_ts: "unpublished"},
        }
        gh_days = extract_days_from_json(yaro_partial, source="github", now=now27)
        self.assertIn(dec27_ts, gh_days)
        self.assertNotIn(dec28_ts, gh_days)  # unpublished day must NOT be fabricated
        self.assertEqual(len(gh_days[dec27_ts].queues), 12)
        self.assertTrue(all(v == "yes" for v in gh_days[dec27_ts].queues["GPV2.1"].values()))
        built = build_payload_from_parsed(gh_days, now=now27)
        assert built is not None
        msg_21 = format_day_schedule(built, now27, "GPV2.1", "Сьогодні", lang="ru")
        self.assertNotIn("пока нет", msg_21)
        self.assertIn("отключений по графику на этот день нет", msg_21.lower())

    def test_checkenergy_outlook_and_tomorrow_forecast_formatting(self) -> None:
        now = datetime(2027, 1, 1, 13, 30, tzinfo=KYIV_TZ)
        tomorrow_dt = datetime(2027, 1, 2, 0, 0, tzinfo=KYIV_TZ)
        tomorrow_ts = str(int(tomorrow_dt.timestamp()))
        today_ts = str(int(datetime(2027, 1, 1, 0, 0, tzinfo=KYIV_TZ).timestamp()))

        hourly = [
            0.20, 0.14, 0.12, 0.13, 0.15, 0.18, 0.22, 0.28,
            0.31, 0.30, 0.35, 0.32, 0.30, 0.35, 0.34, 0.33,
            0.37, 0.40, 0.35, 0.41, 0.34, 0.32, 0.31, 0.29,
        ]
        ce_payload = {
            "outlook": {
                "date": "2 січня",
                "today_has_gpv": True,
                "chance": 0.9,
                "samples": 86,
                "hourly": hourly,
                "peak": [10, 24],
                "publish": ["19:30", "22:00"],
            }
        }
        parsed = parse_checkenergy_outlook(ce_payload, now=now)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["date_iso"], "2027-01-02")
        self.assertEqual(parsed["chance"], 0.9)
        self.assertEqual(parsed["samples"], 86)
        self.assertEqual(parsed["peak"], [10, 24])
        self.assertEqual(parsed["publish"], ["19:30", "22:00"])
        self.assertEqual(parsed["quiet_window"], [1, 5])  # lowest 4h avg at hours 1..4

        data = {
            "fact": {"today": int(today_ts), "data": {today_ts: {"GPV4.1": _build_hours()}}},
            "availability": {tomorrow_ts: "unpublished"},
            "outlook": parsed,
        }
        msg_uk = format_day_schedule(data, tomorrow_dt, "GPV4.1", "Завтра", lang="uk")
        self.assertIn("19:30 – 22:00", msg_uk)
        self.assertIn("~90%", msg_uk)
        self.assertIn("10:00 – 24:00", msg_uk)
        self.assertIn("01:00 – 05:00", msg_uk)

        msg_ru = format_day_schedule(data, tomorrow_dt, "GPV4.1", "Завтра", lang="ru")
        self.assertIn("Прогноз по истории (86 дн.)", msg_ru)
        self.assertIn("высокая", msg_ru)

        msg_en = format_day_schedule(data, tomorrow_dt, "GPV4.1", "Tomorrow", lang="en")
        self.assertIn("Historical outlook (86 days)", msg_en)
        self.assertIn("high", msg_en)

        # Unpublished tomorrow keyboard includes a Refresh button
        kb = build_schedule_keyboard(data, tomorrow_dt, "GPV4.1", mode="off", lang="uk")
        self.assertIsNotNone(kb)
        assert kb is not None
        cb_datas = [b.callback_data for row in kb.inline_keyboard for b in row]
        self.assertIn("sched:2027-01-02:off:GPV4.1:0:0", cb_datas)

        # Stale outlook date MUST NOT leak onto another day
        data_wrong_date = dict(data, outlook=dict(parsed, date_iso="2027-01-01"))
        msg_stale = format_day_schedule(data_wrong_date, tomorrow_dt, "GPV4.1", "Завтра", lang="uk")
        self.assertNotIn("~90%", msg_stale)

        # None outlook returns None
        self.assertIsNone(parse_checkenergy_outlook({"outlook": None}, now=now))

    def test_daily_outage_stats_storage_backfill_and_weekly_formatting(self) -> None:
        self.assertEqual(calc_day_off_minutes(_build_hours({"1": "first", "2": "no", "3": "second"})), 120)

        now = datetime(2027, 1, 1, 13, 30, tzinfo=KYIV_TZ)
        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "stats.db")
            try:
                # 1) upsert overwrite=False preserves existing values; overwrite=True updates them
                storage.upsert_daily_stats([("2026-12-26", "GPV4.1", 120, 0, 100)], overwrite=True)
                storage.upsert_daily_stats([("2026-12-26", "GPV4.1", 999, 0, 200)], overwrite=False)
                rows = storage.get_daily_stats("2026-12-26", "2026-12-26")
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0].off_minutes, 120)

                storage.upsert_daily_stats([("2026-12-26", "GPV4.1", 180, 0, 300)], overwrite=True)
                rows2 = storage.get_daily_stats("2026-12-26", "2026-12-26")
                self.assertEqual(rows2[0].off_minutes, 180)

                # Cleanup removes old rows only
                storage.upsert_daily_stats([("2026-11-01", "GPV4.1", 60, 0, 50)], overwrite=True)
                storage.cleanup_old_daily_stats("2026-11-27")
                self.assertEqual(storage.get_daily_stats("2026-11-01", "2026-11-26"), [])
                self.assertEqual(len(storage.get_daily_stats("2026-12-26", "2026-12-26")), 1)

                # 2) Fetcher backfills 7-day history from milkmann & avoids redundant writes on repeat tick
                fetcher = ScheduleFetcher("", "", Path(tmp) / "cache.json", checkenergy_url="")
                fact_data = {}
                for d_off, hrs_off in enumerate([0, 0, 2, 4, 6, 5, 3]):  # Dec 26 .. Jan 1
                    day_dt = datetime(2026, 12, 26, 0, 0, tzinfo=KYIV_TZ) + timedelta(days=d_off)
                    ts_k = str(int(day_dt.timestamp()))
                    fact_data[ts_k] = {
                        "GPV1.1": _build_hours({str(i): "no" for i in range(1, hrs_off + 2)}),
                        "GPV4.1": _build_hours({str(i): "no" for i in range(1, hrs_off + 1)}),
                    }
                gh_payload = {
                    "lastUpdated": "2027-01-01T11:00:00Z",
                    "fact": {"today": int(datetime(2027, 1, 1, 0, 0, tzinfo=KYIV_TZ).timestamp()), "data": fact_data},
                }
                gh_days = extract_days_from_json(gh_payload, source="github", now=now)
                fetcher._queue_history_from_days(gh_days, now, live=False)
                fetcher.merge_candidates([gh_days], now=now)

                written1 = fetcher.sync_pending_stats(storage, now=now)
                self.assertGreaterEqual(written1, 84)  # 7 days * 12 canonical queues
                # Re-running with unchanged data writes 0 rows!
                fetcher._queue_history_from_days(gh_days, now, live=False)
                fetcher.merge_candidates([gh_days], now=now)
                self.assertEqual(fetcher.sync_pending_stats(storage, now=now), 0)

                # 3) Format weekly summary & 12-queue ranking
                week_stats = storage.get_daily_stats("2026-12-26", "2027-01-01")
                summary_ru = format_weekly_stats(week_stats, "GPV4.1", now, lang="ru", view="summary")
                self.assertIn("Статистика за 7 дн.", summary_ru)
                self.assertIn("26.12 – 01.01", summary_ru)
                self.assertIn("(сегодня)", summary_ru)
                self.assertIn("Сравнение очередей", summary_ru)

                ranking_uk = format_weekly_stats(week_stats, "GPV4.1", now, lang="uk", view="ranking")
                self.assertIn("Рейтинг усіх 12 черг", ranking_uk)
                self.assertIn("🥇", ranking_uk)
                self.assertIn("4.1", ranking_uk)

                # Empty stats fallback
                self.assertIn("ще збирається", format_weekly_stats([], "GPV4.1", now, lang="uk"))

                # Keyboards for /all and /stats (with 7d / 30d switcher)
                all_kb = build_all_keyboard("uk", user_queue="GPV4.1")
                self.assertTrue(any(b.callback_data == "stats:summary:GPV4.1:0:7" for r in all_kb.inline_keyboard for b in r))
                stats_kb = build_stats_keyboard("GPV4.1", "summary", lang="uk", user_queue="GPV4.1", days=7)
                stats_cbs = [b.callback_data for r in stats_kb.inline_keyboard for b in r]
                self.assertIn("stats:summary:GPV4.1:0:7", stats_cbs)
                self.assertIn("stats:summary:GPV4.1:0:30", stats_cbs)
                self.assertIn("stats:ranking:GPV4.1:0:7", stats_cbs)

                # PNG weekly stats cards (summary + 12-queue ranking) + empty fallback
                png_sum = render_weekly_stats_card_png(week_stats, "GPV4.1", now, lang="uk", view="summary", days=7)
                self.assertIsNotNone(png_sum)
                assert png_sum is not None
                self.assertTrue(png_sum.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(png_sum), 8000)

                png_rank = render_weekly_stats_card_png(week_stats, "GPV4.1", now, lang="ru", view="ranking", days=7)
                self.assertIsNotNone(png_rank)
                assert png_rank is not None
                self.assertTrue(png_rank.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(png_rank), 8000)

                # 30-day (monthly) text grouping stays under Telegram 1024-char caption limit & renders dense PNG
                month_stats: list[DailyQueueStat] = []
                for offset in range(30):
                    d_iso = (now.date() - timedelta(days=29 - offset)).isoformat()
                    for q_idx, q_code in enumerate(["GPV1.1", "GPV1.2", "GPV2.1", "GPV2.2", "GPV3.1", "GPV3.2", "GPV4.1", "GPV4.2", "GPV5.1", "GPV5.2", "GPV6.1", "GPV6.2"]):
                        mins = ((offset * 3 + q_idx) % 11) * 60
                        month_stats.append(DailyQueueStat(day_iso=d_iso, queue=q_code, off_minutes=mins))

                month_txt = format_weekly_stats(month_stats, "GPV4.1", now, lang="ru", view="summary", days=30)
                self.assertIn("По неделям:", month_txt)
                self.assertIn("Статистика за 30 дн.", month_txt)
                self.assertLessEqual(_telegram_text_len(month_txt), 1024)

                # Partial accumulation note when fewer than 30 days exist
                partial_30_txt = format_weekly_stats(week_stats, "GPV4.1", now, lang="uk", view="summary", days=30)
                self.assertIn("7 з 30 дн.", partial_30_txt)

                png_month = render_weekly_stats_card_png(month_stats, "GPV4.1", now, lang="uk", view="summary", days=30)
                self.assertIsNotNone(png_month)
                assert png_month is not None
                self.assertTrue(png_month.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertGreater(len(png_month), 8000)

                png_month_rank = render_weekly_stats_card_png(month_stats, "GPV4.1", now, lang="ru", view="ranking", days=30)
                self.assertIsNotNone(png_month_rank)
                assert png_month_rank is not None
                self.assertTrue(png_month_rank.startswith(b"\x89PNG\r\n\x1a\n"))

                self.assertIsNone(render_weekly_stats_card_png([], "GPV4.1", now, lang="uk"))
            finally:
                storage.close()

    def test_i18n_key_parity_across_all_languages(self) -> None:
        uk_keys = set(STRINGS["uk"].keys())
        self.assertEqual(uk_keys, set(STRINGS["ru"].keys()))
        self.assertEqual(uk_keys, set(STRINGS["en"].keys()))

    def test_inline_mode_queries_and_live_refresh_callbacks(self) -> None:
        # Flexible queue query parser
        self.assertEqual(_parse_inline_queue("4.2"), "GPV4.2")
        self.assertEqual(_parse_inline_queue("4,2"), "GPV4.2")
        self.assertEqual(_parse_inline_queue("4 2"), "GPV4.2")
        self.assertEqual(_parse_inline_queue("42"), "GPV4.2")
        self.assertEqual(_parse_inline_queue("черга 1.1"), "GPV1.1")
        self.assertIsNone(_parse_inline_queue("9.9"))

        now = datetime.now(KYIV_TZ)
        today_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_dt = today_dt + timedelta(days=1)
        today_ts = str(int(today_dt.timestamp()))
        tomorrow_ts = str(int(tomorrow_dt.timestamp()))
        all_queues = {
            q: _build_hours({"13": "no", "14": "no"} if q in ("GPV4.1", "GPV4.2") else {})
            for q in ("GPV1.1", "GPV1.2", "GPV2.1", "GPV2.2", "GPV3.1", "GPV3.2", "GPV4.1", "GPV4.2", "GPV5.1", "GPV5.2", "GPV6.1", "GPV6.2")
        }
        sample_data = {
            "fact": {"today": int(today_ts), "update": now.strftime("%d.%m.%Y %H:%M"), "data": {today_ts: all_queues}},
            "availability": {tomorrow_ts: "unpublished"},
            "outlook": {"date_iso": tomorrow_dt.date().isoformat(), "chance": 0.9, "samples": 80},
        }

        # Brief helpers produce clean plain text without HTML tags
        b_now = inline_now_brief(sample_data, today_dt.replace(hour=10), "GPV4.1", lang="uk")
        self.assertNotIn("<b>", b_now)
        self.assertIn("Світло є", b_now)
        b_today = inline_day_brief(sample_data, today_dt, "GPV4.1", lang="uk")
        self.assertIn("12:00 – 14:00", b_today)
        b_tom = inline_day_brief(sample_data, tomorrow_dt, "GPV4.1", lang="ru")
        self.assertIn("~90%", b_tom)
        b_all = inline_all_brief(sample_data, today_dt.replace(hour=13), lang="en")
        self.assertIn("Power ON: 10", b_all)
        self.assertIn("Power OFF: 2", b_all)

        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                storage = Storage(Path(tmp) / "inl.db")
                try:
                    storage.set_queue(101, "GPV4.1")
                    storage.set_lang(101, "ru")
                    storage.add_place(101, "Друзья", "GPV4.2")
                    storage.upsert_daily_stats(
                        [(today_dt.date().isoformat(), "GPV4.1", 120, 0, int(now.timestamp()))],
                        overwrite=True,
                    )

                    fake_fetcher = SimpleNamespace(
                        data=sample_data,
                        sync_pending_stats=lambda _s: 0,
                    )
                    fake_app = SimpleNamespace(
                        bot_data={
                            "storage": storage,
                            "fetcher": fake_fetcher,
                            "bot_username": "svitlovszaporishia_bot",
                        }
                    )
                    ctx = SimpleNamespace(application=fake_app, bot=SimpleNamespace(username="svitlovszaporishia_bot"))

                    # 1) Empty query -> sender's queue (now/today/tomorrow/stats) + all + saved place 'Друзья'
                    ans1 = AsyncMock()
                    upd1 = SimpleNamespace(inline_query=SimpleNamespace(query="", from_user=SimpleNamespace(id=101), answer=ans1))
                    await on_inline_query(upd1, ctx)  # type: ignore[arg-type]
                    ans1.assert_awaited_once()
                    res1 = ans1.await_args.args[0]
                    titles1 = [r.title for r in res1]
                    self.assertTrue(any("4.1" in ti and "Сейчас" in ti for ti in titles1))
                    self.assertTrue(any("Сегодня" in ti for ti in titles1))
                    self.assertTrue(any("Завтра" in ti for ti in titles1))
                    self.assertTrue(any("Статистика" in ti for ti in titles1))
                    self.assertTrue(any("Все 12" in ti for ti in titles1))
                    self.assertTrue(any("Друзья" in ti for ti in titles1))
                    self.assertIsNone(ans1.await_args.kwargs["button"])

                    # 2) Place-name search ('друз') -> targets saved place Друзья (4.2)
                    ans2 = AsyncMock()
                    upd2 = SimpleNamespace(inline_query=SimpleNamespace(query="друз", from_user=SimpleNamespace(id=101), answer=ans2))
                    await on_inline_query(upd2, ctx)  # type: ignore[arg-type]
                    res2 = ans2.await_args.args[0]
                    self.assertIn("Друзья (4.2)", res2[0].title)

                    # 3) Unknown user without queue -> gets 'all' + InlineQueryResultsButton to pick queue
                    ans3 = AsyncMock()
                    upd3 = SimpleNamespace(inline_query=SimpleNamespace(query="", from_user=SimpleNamespace(id=999), answer=ans3))
                    await on_inline_query(upd3, ctx)  # type: ignore[arg-type]
                    self.assertIsNotNone(ans3.await_args.kwargs["button"])

                    # 4) Inline callback (query.message is None!) refreshes & toggles live in external chat
                    edit_mock = AsyncMock()
                    q_cb = SimpleNamespace(
                        data="inl:today:GPV4.1:ru:on",
                        message=None,
                        inline_message_id="inline_msg_42",
                        answer=AsyncMock(),
                        edit_message_text=edit_mock,
                    )
                    await on_callback(SimpleNamespace(callback_query=q_cb, effective_user=SimpleNamespace(id=999)), ctx)  # type: ignore[arg-type]
                    edit_mock.assert_awaited_once()
                    edited_text = edit_mock.await_args.args[0]
                    self.assertIn("4.1", edited_text)
                    self.assertIn("Всего со светом", edited_text)
                finally:
                    storage.close()

        asyncio.run(_run())

    def test_air_defense_game_auth_storage_and_http_api(self) -> None:
        import hashlib
        import hmac
        import json
        import time
        from urllib.parse import urlencode
        import httpx

        bot_token = "123456:TEST_BOT_TOKEN_SECRET"
        now_ts = int(time.time())

        def _sign_init_data(user_dict: dict, auth_date: int) -> str:
            fields = {
                "auth_date": str(auth_date),
                "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
                "user": json.dumps(user_dict, separators=(",", ":")),
            }
            check_str = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
            secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
            sig = hmac.new(secret, check_str.encode("utf-8"), hashlib.sha256).hexdigest()
            fields["hash"] = sig
            return urlencode(fields)

        valid_init = _sign_init_data({"id": 7001, "username": "maksim_zp", "first_name": "Maksim"}, now_ts)
        verified = verify_telegram_webapp_init_data(valid_init, bot_token, now_ts=now_ts)
        self.assertIsNotNone(verified)
        assert verified is not None
        self.assertEqual(verified["id"], 7001)

        # Tampered signature or expired auth_date must fail
        self.assertIsNone(verify_telegram_webapp_init_data(valid_init + "tamper", bot_token, now_ts=now_ts))
        expired_init = _sign_init_data({"id": 7001, "first_name": "Old"}, now_ts - 100000)
        self.assertIsNone(verify_telegram_webapp_init_data(expired_init, bot_token, now_ts=now_ts))

        # Anti-cheat score plausibility (must allow high x6 combo + multi-kill runs, reject impossible scores)
        self.assertTrue(_is_plausible_score(3400, 4, 22))
        self.assertTrue(_is_plausible_score(42000, 4, 25))
        self.assertTrue(_is_plausible_score(180000, 10, 95))
        self.assertFalse(_is_plausible_score(999999, 1, 5))
        self.assertFalse(_is_plausible_score(50000, 1, 0))

        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "game.db")
            srv = GameWebServer(storage, bot_token, port=0, host="127.0.0.1")
            srv.start()
            try:
                assert srv._server is not None
                port = srv._server.server_address[1]
                base = f"http://127.0.0.1:{port}"

                # Health & HTML page served cleanly
                r_health = httpx.get(f"{base}/health", timeout=5.0)
                self.assertEqual(r_health.status_code, 200)
                r_html = httpx.get(f"{base}/game?lang=uk", timeout=5.0)
                self.assertEqual(r_html.status_code, 200)
                self.assertIn("gameCanvas", r_html.text)

                # Unauthorized score rejected
                r_unauth = httpx.post(f"{base}/api/game/score", json={"initData": "bad", "score": 500, "wave": 2, "kills": 5}, timeout=5.0)
                self.assertEqual(r_unauth.status_code, 401)

                # Valid signed run saved & ranked #1
                r_ok = httpx.post(
                    f"{base}/api/game/score",
                    json={"initData": valid_init, "score": 3250, "wave": 4, "kills": 24},
                    timeout=5.0,
                )
                self.assertEqual(r_ok.status_code, 200)
                j_ok = r_ok.json()
                self.assertTrue(j_ok["ok"] and j_ok["is_new_record"])
                self.assertEqual(j_ok["rank"], 1)
                self.assertEqual(j_ok["leaderboard"][0]["name"], "@maksim_zp")

                # Lower second run keeps personal best (is_new_record=False)
                r_low = httpx.post(
                    f"{base}/api/game/score",
                    json={"initData": valid_init, "score": 900, "wave": 2, "kills": 8},
                    timeout=5.0,
                )
                self.assertFalse(r_low.json()["is_new_record"])
                self.assertEqual(r_low.json()["best_score"], 3250)

                # Hub text & WebApp keyboard
                hub_txt = format_game_hub_text(storage, 7001, "ru", "https://bot.example.up.railway.app/game")
                self.assertIn("3 250", hub_txt)
                self.assertIn("@maksim_zp", hub_txt)
                kb = build_game_keyboard("https://bot.example.up.railway.app/game", lang="ru")
                self.assertEqual(kb.inline_keyboard[0][0].web_app.url, "https://bot.example.up.railway.app/game?lang=ru")
            finally:
                srv.stop()
                storage.close()

    def test_bot_tone_standard_and_lively_persistence_and_messages(self) -> None:
        from bot import build_settings_keyboard, format_settings_text

        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "tone.db")
            try:
                user = storage.set_queue(505, "GPV1.1")
                user = storage.set_lang(505, "ru")
                self.assertEqual(user.tone, "standard")
                self.assertIn("Стандартный", format_settings_text(user))

                # Switch to lively tone and verify persistence + keyboard checkmark
                user = storage.set_tone(505, "lively")
                self.assertEqual(user.tone, "lively")
                reloaded = storage.get_user(505)
                assert reloaded is not None
                self.assertEqual(reloaded.tone, "lively")
                self.assertIn("Живой", format_settings_text(reloaded))
                kb = build_settings_keyboard(reloaded)
                flat_buttons = [btn.text for row in kb.inline_keyboard for btn in row]
                self.assertTrue(any("✅" in b and "Живой" in b for b in flat_buttons))

                # Lively /now and pre-outage/restore alerts use lively copy
                day_dt = datetime(2026, 12, 22, 0, 0, tzinfo=KYIV_TZ)
                day_ts = str(int(day_dt.timestamp()))
                data = {
                    "lastUpdated": "2026-12-22T08:00:00Z",
                    "fact": {
                        "today": int(day_ts),
                        "update": "22.12.2026 08:00",
                        "data": {day_ts: {"GPV1.1": _build_hours({"11": "no", "12": "no"})}},
                    },
                }
                now_on = format_now_status(data, datetime(2026, 12, 22, 9, 30, tzinfo=KYIV_TZ), "GPV1.1", lang="ru", tone="lively")
                self.assertIn("лови момент", now_on)
                now_off = format_now_status(data, datetime(2026, 12, 22, 10, 30, tzinfo=KYIV_TZ), "GPV1.1", lang="ru", tone="lively")
                self.assertIn("Сидим в темноте", now_off)

                alerts_pre = evaluate_user_alerts(reloaded, data, datetime(2026, 12, 22, 9, 50, tzinfo=KYIV_TZ), storage)
                self.assertTrue(any("рубят свет" in a.text for a in alerts_pre))
                alerts_res = evaluate_user_alerts(reloaded, data, datetime(2026, 12, 22, 12, 1, tzinfo=KYIV_TZ), storage)
                self.assertTrue(any("павербанка" in a.text for a in alerts_res))

                # Personalized meme tone for chat_id 5954878430 works regardless of lang
                gordey = storage.set_queue(5954878430, "GPV1.1")
                from i18n import effective_tone_for_chat

                g_tone = effective_tone_for_chat(gordey.chat_id, gordey.tone)
                self.assertEqual(g_tone, "gordey")
                g_now_on = format_now_status(data, datetime(2026, 12, 22, 9, 30, tzinfo=KYIV_TZ), "GPV1.1", lang="uk", tone=g_tone)
                self.assertIn("Гордей", g_now_on)
                self.assertIn("кондициях", g_now_on)
                g_alerts = evaluate_user_alerts(gordey, data, datetime(2026, 12, 22, 9, 50, tzinfo=KYIV_TZ), storage)
                self.assertTrue(any("Гордей" in a.text and "SSD" in a.text for a in g_alerts))
            finally:
                storage.close()

    def test_admin_score_management_and_access_guard(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot import cmd_admin_delscore, cmd_admin_resetlb, cmd_admin_scores, cmd_admin_setscore
        from config import Config

        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                storage = Storage(Path(tmp) / "admin.db")
                try:
                    storage.ensure_user(7947384146, username="@admin_owner")
                    storage.ensure_user(12345, username="@friend_player")
                    storage.record_game_score(12345, "@friend_player", 5000, 3, 28)

                    # Admin can lower OR raise a score by @username or chat_id
                    res = storage.admin_set_game_score("@friend_player", 1200, wave=2)
                    self.assertIsNotNone(res)
                    assert res is not None
                    self.assertEqual(res[0].best_score, 1200)
                    self.assertEqual(res[0].best_wave, 2)
                    self.assertEqual(res[0].best_kills, 28)

                    # Admin can also set score for a bot user who hasn't played yet
                    res2 = storage.admin_set_game_score("admin_owner", 9999, wave=7, kills=55)
                    self.assertIsNotNone(res2)
                    assert res2 is not None
                    self.assertEqual(res2[1], 1)

                    cfg = Config(
                        bot_token="t",
                        db_path=Path(tmp) / "admin.db",
                        cache_path=Path(tmp) / "c.json",
                        primary_url="",
                        fallback_url="",
                        fetch_interval_seconds=5,
                        alert_tick_seconds=5,
                        log_level="INFO",
                        admin_chat_ids=frozenset({7947384146}),
                    )
                    app = SimpleNamespace(bot_data={"storage": storage, "config": cfg})

                    # Non-admin MUST be silently ignored
                    reply_non = AsyncMock()
                    upd_non = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=12345),
                        effective_user=SimpleNamespace(id=12345),
                        message=SimpleNamespace(reply_text=reply_non),
                    )
                    ctx_non = SimpleNamespace(application=app, args=["@friend_player", "999999"])
                    await cmd_admin_setscore(upd_non, ctx_non)  # type: ignore[arg-type]
                    reply_non.assert_not_awaited()
                    self.assertEqual(storage.find_game_score("12345").best_score, 1200)  # type: ignore[union-attr]

                    # Authorized admin can view /scores, /setscore, /delscore, /resetlb
                    reply_adm = AsyncMock()
                    upd_adm = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=7947384146),
                        effective_user=SimpleNamespace(id=7947384146),
                        message=SimpleNamespace(reply_text=reply_adm),
                    )
                    await cmd_admin_scores(upd_adm, SimpleNamespace(application=app, args=[]))  # type: ignore[arg-type]
                    self.assertIn("7947384146", reply_adm.await_args.args[0])

                    await cmd_admin_setscore(upd_adm, SimpleNamespace(application=app, args=["@friend_player", "15000", "6", "70"]))  # type: ignore[arg-type]
                    self.assertEqual(storage.find_game_score("@friend_player").best_score, 15000)  # type: ignore[union-attr]

                    await cmd_admin_delscore(upd_adm, SimpleNamespace(application=app, args=["@friend_player"]))  # type: ignore[arg-type]
                    self.assertIsNone(storage.find_game_score("@friend_player"))

                    # /resetlb without confirm does NOT wipe
                    await cmd_admin_resetlb(upd_adm, SimpleNamespace(application=app, args=[]))  # type: ignore[arg-type]
                    self.assertEqual(len(storage.get_game_leaderboard(10)), 1)

                    await cmd_admin_resetlb(upd_adm, SimpleNamespace(application=app, args=["confirm"]))  # type: ignore[arg-type]
                    self.assertEqual(len(storage.get_game_leaderboard(10)), 0)

                    # Admin /send text, voice relay, reply relay, /cancel, and non-admin block
                    from bot import cmd_admin_cancel, cmd_admin_send, on_admin_media_relay

                    storage.ensure_user(5954878430, username="@pradaprime")
                    fake_bot = SimpleNamespace(send_message=AsyncMock(), copy_message=AsyncMock())

                    # Non-admin cannot use /send
                    upd_non_send = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=12345),
                        effective_user=SimpleNamespace(id=12345),
                        message=SimpleNamespace(text="/send 5954878430 hi", reply_text=AsyncMock(), reply_to_message=None),
                    )
                    await cmd_admin_send(upd_non_send, SimpleNamespace(application=app, bot=fake_bot, args=["5954878430", "hi"], user_data={}))  # type: ignore[arg-type]
                    fake_bot.send_message.assert_not_awaited()

                    # Admin /send @pradaprime <text> resolves chat_id and sends text
                    adm_ud: dict = {}
                    upd_send_txt = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=7947384146),
                        effective_user=SimpleNamespace(id=7947384146),
                        message=SimpleNamespace(text="/send @pradaprime Привет, Гордей!", reply_text=AsyncMock(), reply_to_message=None),
                    )
                    await cmd_admin_send(upd_send_txt, SimpleNamespace(application=app, bot=fake_bot, args=["@pradaprime", "Привет,", "Гордей!"], user_data=adm_ud))  # type: ignore[arg-type]
                    fake_bot.send_message.assert_awaited_once_with(chat_id=5954878430, text="Привет, Гордей!")

                    # Admin /send 5954878430 interactive mode -> voice message relayed via copy_message
                    upd_wait = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=7947384146),
                        effective_user=SimpleNamespace(id=7947384146),
                        message=SimpleNamespace(text="/send 5954878430", reply_text=AsyncMock(), reply_to_message=None),
                    )
                    await cmd_admin_send(upd_wait, SimpleNamespace(application=app, bot=fake_bot, args=["5954878430"], user_data=adm_ud))  # type: ignore[arg-type]
                    self.assertEqual(adm_ud.get("awaiting_send_target"), (5954878430, "@pradaprime"))

                    upd_voice = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=7947384146),
                        effective_user=SimpleNamespace(id=7947384146),
                        message=SimpleNamespace(message_id=777, reply_text=AsyncMock()),
                    )
                    await on_admin_media_relay(upd_voice, SimpleNamespace(application=app, bot=fake_bot, user_data=adm_ud))  # type: ignore[arg-type]
                    fake_bot.copy_message.assert_awaited_once_with(chat_id=5954878430, from_chat_id=7947384146, message_id=777)
                    self.assertNotIn("awaiting_send_target", adm_ud)

                    # Admin /cancel clears pending send mode
                    adm_ud["awaiting_send_target"] = (5954878430, "@pradaprime")
                    upd_cancel = SimpleNamespace(
                        effective_chat=SimpleNamespace(id=7947384146),
                        effective_user=SimpleNamespace(id=7947384146),
                        message=SimpleNamespace(reply_text=AsyncMock()),
                    )
                    await cmd_admin_cancel(upd_cancel, SimpleNamespace(application=app, user_data=adm_ud))  # type: ignore[arg-type]
                    self.assertNotIn("awaiting_send_target", adm_ud)
                finally:
                    storage.close()

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
