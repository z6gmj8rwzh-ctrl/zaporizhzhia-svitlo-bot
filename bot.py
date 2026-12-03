"""Telegram bot entrypoint for Zaporizhzhia power outage warnings."""

from __future__ import annotations

import asyncio
import contextlib
import html
import logging
from datetime import datetime, timedelta
from typing import Any

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from card_renderer import render_schedule_card_png
from channel_monitor import (
    ChannelMonitor,
    ChannelPost,
    format_emergency_alert,
    is_emergency_power_post,
)
from config import KYIV_TZ, ZOE_OUTAGE_URL, ZOE_TELEGRAM_URL, Config, load_config
from fetcher import ScheduleFetcher
from i18n import (
    DEFAULT_LANG,
    LANG_BUTTONS,
    LANG_DISPLAY_NAMES,
    SUPPORTED_LANGS,
    t,
)
from notifier import PendingAlert, evaluate_user_alerts, seed_user_snapshots
from schedule import (
    QUEUES,
    day_has_schedule_toggle,
    day_timestamp_for,
    format_all_queues_status,
    format_day_schedule,
    format_now_status,
    format_places_overview,
    format_queue,
    normalize_queue,
    schedule_signature,
)
from storage import Storage, UserConfig, UserPlace

logger = logging.getLogger(__name__)

LEAD_OPTIONS = (5, 10, 15, 30, 60)

NOW_BUTTON_LABELS = {t(code, "btn_now") for code in SUPPORTED_LANGS}
TODAY_BUTTON_LABELS = {t(code, "btn_today") for code in SUPPORTED_LANGS}
TOMORROW_BUTTON_LABELS = {t(code, "btn_tomorrow") for code in SUPPORTED_LANGS}
SETTINGS_BUTTON_LABELS = {t(code, "btn_settings") for code in SUPPORTED_LANGS}


def build_main_keyboard(lang: str = DEFAULT_LANG) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [t(lang, "btn_now"), t(lang, "btn_today")],
            [t(lang, "btn_tomorrow"), t(lang, "btn_settings")],
        ],
        resize_keyboard=True,
    )


def build_queue_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(QUEUES), 4):
        row = [
            InlineKeyboardButton(
                t(lang, "queue_btn", q=format_queue(q)),
                callback_data=f"q:{q}",
            )
            for q in QUEUES[i : i + 4]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(t(lang, "queue_lookup_btn"), url=ZOE_OUTAGE_URL)])
    return InlineKeyboardMarkup(rows)


def _place_switcher_rows(
    places: list[UserPlace],
    active_place_id: int | None,
    user_queue: str | None,
    lang: str,
    callback_builder: Any,
    back_callback_builder: Any,
) -> list[list[InlineKeyboardButton]]:
    if not places:
        return []
    buttons: list[InlineKeyboardButton] = []
    if active_place_id is not None and user_queue and not any(p.queue == user_queue for p in places):
        buttons.append(
            InlineKeyboardButton(
                t(lang, "btn_back_queue", q=format_queue(user_queue)),
                callback_data=back_callback_builder(user_queue),
            )
        )
    for p in places:
        buttons.append(
            InlineKeyboardButton(
                f"{'✅ ' if active_place_id == p.id else '📍 '}{p.name} ({format_queue(p.queue)})",
                callback_data=callback_builder(p),
            )
        )
    return [buttons[i : i + 2] for i in range(0, len(buttons), 2)]


def build_now_keyboard(
    queue: str,
    lang: str = DEFAULT_LANG,
    places: list[UserPlace] | None = None,
    active_place_id: int | None = None,
    user_queue: str | None = None,
) -> InlineKeyboardMarkup:
    pid = active_place_id or 0
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"now:refresh:{queue}:{pid}"),
            InlineKeyboardButton(t(lang, "btn_now_today"), callback_data=f"now:today:{queue}:{pid}"),
        ]
    ]
    rows.extend(
        _place_switcher_rows(
            places or [],
            active_place_id,
            user_queue,
            lang,
            lambda p: f"now:refresh:{p.queue}:{p.id}",
            lambda q: f"now:refresh:{q}:0",
        )
    )
    return InlineKeyboardMarkup(rows)


def build_schedule_keyboard(
    data: dict,
    day_dt: datetime,
    queue: str,
    mode: str,
    lang: str = DEFAULT_LANG,
    places: list[UserPlace] | None = None,
    active_place_id: int | None = None,
    user_queue: str | None = None,
) -> InlineKeyboardMarkup | None:
    date_iso = day_dt.astimezone(KYIV_TZ).strftime("%Y-%m-%d")
    pid = active_place_id or 0
    rows: list[list[InlineKeyboardButton]] = []
    if day_has_schedule_toggle(data, day_dt, queue):
        if mode == "on":
            label = t(lang, "btn_show_outages")
            next_mode = "off"
        else:
            label = t(lang, "btn_show_light")
            next_mode = "on"
        rows.append([InlineKeyboardButton(label, callback_data=f"sched:{date_iso}:{next_mode}:{queue}:{pid}:0")])
    rows.extend(
        _place_switcher_rows(
            places or [],
            active_place_id,
            user_queue,
            lang,
            lambda p: f"sched:{date_iso}:{mode}:{p.queue}:{p.id}:1",
            lambda q: f"sched:{date_iso}:{mode}:{q}:0:1",
        )
    )
    return InlineKeyboardMarkup(rows) if rows else None


def build_all_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data="all:refresh")]]
    )


def build_places_keyboard(places: list[UserPlace], lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for p in places:
        rows.append(
            [
                InlineKeyboardButton(
                    f"⚡ {p.name} ({format_queue(p.queue)})",
                    callback_data=f"place:now:{p.id}",
                ),
                InlineKeyboardButton("🗑", callback_data=f"place:del:{p.id}"),
            ]
        )
    if len(places) < 8:
        rows.append([InlineKeyboardButton(t(lang, "btn_add_place"), callback_data="place:add")])
    rows.append([InlineKeyboardButton(t(lang, "btn_back_settings"), callback_data="place:settings")])
    return InlineKeyboardMarkup(rows)


def build_place_queue_keyboard(lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(QUEUES), 4):
        rows.append(
            [
                InlineKeyboardButton(t(lang, "queue_btn", q=format_queue(q)), callback_data=f"place_q:{q}")
                for q in QUEUES[i : i + 4]
            ]
        )
    rows.append([InlineKeyboardButton(t(lang, "btn_cancel"), callback_data="place:cancel")])
    return InlineKeyboardMarkup(rows)


def build_settings_keyboard(user: UserConfig) -> InlineKeyboardMarkup:
    lang = user.lang
    min_unit = t(lang, "min_short")
    lead_row = [
        InlineKeyboardButton(
            f"{'✅ ' if user.lead_minutes == m else ''}{m} {min_unit}",
            callback_data=f"lead:{m}",
        )
        for m in LEAD_OPTIONS
    ]
    lang_row = [
        InlineKeyboardButton(
            f"{'✅ ' if lang == code else ''}{label}",
            callback_data=f"lang:{code}",
        )
        for code, label in LANG_BUTTONS
    ]
    card_label = t(lang, "toggle_card_on" if user.show_schedule_card else "toggle_card_off")

    return InlineKeyboardMarkup(
        [
            lead_row,
            lang_row,
            [InlineKeyboardButton(card_label, callback_data="toggle:show_schedule_card")],
            [InlineKeyboardButton(t(lang, "btn_places"), callback_data="place:list")],
            [InlineKeyboardButton(t(lang, "btn_change_queue"), callback_data="action:choose_queue")],
        ]
    )


def format_settings_text(user: UserConfig) -> str:
    lang = user.lang
    q_label = format_queue(user.queue) if user.queue else t(lang, "not_selected")
    status = t(lang, "status_paused" if user.paused else "status_active")
    return t(
        lang,
        "settings_text",
        q=q_label,
        status=status,
        lead=user.lead_minutes,
        restore=t(lang, "yes" if user.notify_on_restore else "no"),
        change=t(lang, "yes" if user.notify_on_change else "no"),
        emergency=t(lang, "yes" if user.notify_on_emergency else "no"),
        lang_name=LANG_DISPLAY_NAMES.get(lang, lang),
    )


def _tg_username(update: Update) -> str | None:
    tg_user = update.effective_user
    if not tg_user:
        return None
    if tg_user.username:
        return f"@{tg_user.username}"
    return (tg_user.full_name or "").strip() or None


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    user = storage.ensure_user(update.effective_chat.id, username=_tg_username(update))
    lang = user.lang

    text = t(lang, "start_intro")
    if user.queue:
        text += t(lang, "start_has_queue", q=format_queue(user.queue))
    else:
        text += t(lang, "start_pick_queue")

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=build_queue_keyboard(lang),
    )
    await update.message.reply_text(
        t(lang, "menu_hint"),
        reply_markup=build_main_keyboard(lang),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    user = storage.ensure_user(update.effective_chat.id)
    await update.message.reply_text(
        t(user.lang, "help_text", zoe_url=ZOE_OUTAGE_URL, zoe_tg=ZOE_TELEGRAM_URL),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=build_main_keyboard(user.lang),
    )


async def cmd_queue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = storage.ensure_user(update.effective_chat.id)

    if context.args:
        parsed = normalize_queue(context.args[0])
        if parsed:
            user = storage.set_queue(update.effective_chat.id, parsed, username=_tg_username(update))
            seed_user_snapshots(storage, fetcher.data, user.chat_id, parsed, datetime.now(KYIV_TZ))
            await update.message.reply_text(
                t(user.lang, "queue_set", q=format_queue(parsed)),
                parse_mode=ParseMode.HTML,
                reply_markup=build_main_keyboard(user.lang),
            )
            return

    await update.message.reply_text(
        t(user.lang, "choose_queue"),
        reply_markup=build_queue_keyboard(user.lang),
    )


async def _require_queue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> UserConfig | None:
    if not update.effective_chat or not update.message:
        return None
    storage: Storage = context.application.bot_data["storage"]
    user = storage.ensure_user(update.effective_chat.id, username=_tg_username(update))
    if not user.queue:
        await update.message.reply_text(
            t(user.lang, "need_queue"),
            reply_markup=build_queue_keyboard(user.lang),
        )
        return None
    return user


async def _ensure_data(fetcher: ScheduleFetcher) -> dict | None:
    if fetcher.data is not None:
        return fetcher.data
    return await fetcher.refresh()


def _find_matching_place(places: list[UserPlace], queue: str, place_id: int | None = None) -> UserPlace | None:
    if place_id:
        for p in places:
            if p.id == place_id:
                return p
    for p in places:
        if p.queue == queue:
            return p
    return None


async def cmd_now(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _require_queue(update, context)
    if not user or not update.message:
        return
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    storage: Storage = context.application.bot_data["storage"]
    data = await _ensure_data(fetcher)
    if not data:
        await update.message.reply_text(t(user.lang, "fetch_error"))
        return
    queue = user.queue or ""
    places = storage.list_places(user.chat_id)
    matched = _find_matching_place(places, queue)
    msg = format_now_status(
        data,
        datetime.now(KYIV_TZ),
        queue,
        lang=user.lang,
        place_name=matched.name if matched else None,
    )
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=build_now_keyboard(
            queue,
            lang=user.lang,
            places=places,
            active_place_id=matched.id if matched else None,
            user_queue=user.queue,
        ),
    )


async def cmd_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = storage.ensure_user(update.effective_chat.id)
    data = await _ensure_data(fetcher)
    if not data:
        await update.message.reply_text(t(user.lang, "fetch_error"))
        return
    places = storage.list_places(user.chat_id)
    msg = format_all_queues_status(
        data,
        datetime.now(KYIV_TZ),
        user_queue=user.queue,
        places=places,
        lang=user.lang,
    )
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=build_all_keyboard(user.lang),
    )


async def cmd_places(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = storage.ensure_user(update.effective_chat.id)
    data = fetcher.data or await _ensure_data(fetcher)
    places = storage.list_places(user.chat_id)
    msg = format_places_overview(
        data,
        datetime.now(KYIV_TZ),
        places,
        user_queue=user.queue,
        lang=user.lang,
    )
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=build_places_keyboard(places, lang=user.lang),
    )


def _card_cache_key(
    data: dict,
    day_dt: datetime,
    queue: str,
    title: str,
    lang: str,
) -> tuple[str, str, str, str, str, str] | None:
    day_ts = day_timestamp_for(day_dt)
    sig = schedule_signature(data, day_ts, queue)
    if not sig:
        return None
    updated_tag = str(data.get("schedule_updates", {}).get(day_ts) or data.get("fact", {}).get("update") or "")
    return (day_ts, queue, title, lang, sig, updated_tag)


async def _get_or_render_card_bytes(
    app: Application,
    data: dict,
    day_dt: datetime,
    queue: str,
    title: str,
    lang: str,
) -> tuple[tuple[str, str, str, str, str, str], bytes] | None:
    key = _card_cache_key(data, day_dt, queue, title, lang)
    if not key:
        return None
    bytes_cache: dict[tuple[str, str, str, str, str, str], bytes] = app.bot_data.setdefault("card_bytes", {})
    cached = bytes_cache.get(key)
    if cached is not None:
        return key, cached
    png_bytes = await asyncio.to_thread(
        render_schedule_card_png, data, day_dt, queue, title, lang=lang
    )
    if not png_bytes:
        return None
    if len(bytes_cache) > 128:
        bytes_cache.clear()
    bytes_cache[key] = png_bytes
    return key, png_bytes


async def _prewarm_cards_for_user(app: Application, user: UserConfig) -> None:
    if not user.show_schedule_card or not user.queue:
        return
    fetcher: ScheduleFetcher = app.bot_data["fetcher"]
    storage: Storage = app.bot_data["storage"]
    data = fetcher.data
    if not data:
        return
    today = datetime.now(KYIV_TZ)
    tomorrow = today + timedelta(days=1)
    places = storage.list_places(user.chat_id)
    targets: list[tuple[str, str | None]] = [(user.queue, None)]
    matched = _find_matching_place(places, user.queue)
    if matched:
        targets = [(user.queue, matched.name)]
    for p in places:
        if (p.queue, p.name) not in targets:
            targets.append((p.queue, p.name))

    for q, p_name in targets:
        for dt, title_key in ((today, "today_title"), (tomorrow, "tomorrow_title")):
            base_title = t(user.lang, title_key)
            card_title = f"{p_name} · {base_title}" if p_name else base_title
            await _get_or_render_card_bytes(app, data, dt, q, card_title, user.lang)


async def _prewarm_active_cards(app: Application) -> None:
    storage: Storage = app.bot_data["storage"]
    for user in storage.list_active_users():
        if user.show_schedule_card:
            await _prewarm_cards_for_user(app, user)


async def _send_card_photo_to_chat(
    app: Application,
    chat_id: int,
    data: dict,
    target_dt: datetime,
    queue: str,
    card_title: str,
    lang: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    if len(caption) > 1024:
        return False
    key = _card_cache_key(data, target_dt, queue, card_title, lang)
    if not key:
        return False
    card_cache: dict[tuple[str, str, str, str, str, str], str] = app.bot_data.setdefault("card_file_ids", {})
    cached_file_id = card_cache.get(key)
    if cached_file_id:
        try:
            await app.bot.send_photo(
                chat_id=chat_id,
                photo=cached_file_id,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return True
        except Forbidden:
            raise
        except TelegramError:
            card_cache.pop(key, None)

    rendered = await _get_or_render_card_bytes(app, data, target_dt, queue, card_title, lang)
    if not rendered:
        return False
    _, png_bytes = rendered
    try:
        sent = await app.bot.send_photo(
            chat_id=chat_id,
            photo=png_bytes,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
        )
    except Forbidden:
        raise
    except TelegramError as exc:
        logger.warning("Failed to send schedule card to %s; falling back to text: %s", chat_id, exc)
        return False
    if sent.photo:
        if len(card_cache) > 128:
            card_cache.clear()
        card_cache[key] = sent.photo[-1].file_id
    return True


async def _reply_day_schedule(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    data: dict,
    target_dt: datetime,
    user: UserConfig,
    title: str,
) -> None:
    if not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    queue = user.queue or ""
    places = storage.list_places(user.chat_id)
    matched = _find_matching_place(places, queue)
    full_title = f"{html.escape(matched.name)} · {title}" if matched else title
    card_title = f"{matched.name} · {title}" if matched else title
    msg = format_day_schedule(data, target_dt, queue, full_title, lang=user.lang)
    markup = build_schedule_keyboard(
        data,
        target_dt,
        queue,
        mode="off",
        lang=user.lang,
        places=places,
        active_place_id=matched.id if matched else None,
        user_queue=user.queue,
    )
    if user.show_schedule_card:
        sent = await _send_card_photo_to_chat(
            context.application,
            user.chat_id,
            data,
            target_dt,
            queue,
            card_title,
            user.lang,
            msg,
            reply_markup=markup,
        )
        if sent:
            return
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML, reply_markup=markup)


async def cmd_today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _require_queue(update, context)
    if not user or not update.message:
        return
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    data = await _ensure_data(fetcher)
    if not data:
        await update.message.reply_text(t(user.lang, "fetch_error"))
        return
    today = datetime.now(KYIV_TZ)
    await _reply_day_schedule(update, context, data, today, user, t(user.lang, "today_title"))


async def cmd_tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await _require_queue(update, context)
    if not user or not update.message:
        return
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    data = await _ensure_data(fetcher)
    if not data:
        await update.message.reply_text(t(user.lang, "fetch_error"))
        return
    tomorrow = datetime.now(KYIV_TZ) + timedelta(days=1)
    await _reply_day_schedule(update, context, data, tomorrow, user, t(user.lang, "tomorrow_title"))


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    user = storage.ensure_user(update.effective_chat.id)
    await update.message.reply_text(
        format_settings_text(user),
        parse_mode=ParseMode.HTML,
        reply_markup=build_settings_keyboard(user),
    )


async def cmd_incidents(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    user = storage.ensure_user(update.effective_chat.id)
    lang = user.lang
    monitor: ChannelMonitor = context.application.bot_data["channel_monitor"]
    all_posts_map = await monitor.fetch_all()
    cutoff = datetime.now(KYIV_TZ) - timedelta(hours=24)
    matched: list[ChannelPost] = []
    for posts in all_posts_map.values():
        for post in posts:
            if post.published_at.astimezone(KYIV_TZ) >= cutoff and is_emergency_power_post(post.text):
                matched.append(post)

    matched.sort(key=lambda p: p.published_at, reverse=True)
    if not matched:
        await update.message.reply_text(
            t(lang, "incidents_empty"),
            reply_markup=build_main_keyboard(lang),
        )
        return

    lines = [t(lang, "incidents_header")]
    link_label = t(lang, "incidents_link")
    for post in matched[:5]:
        local_t = post.published_at.astimezone(KYIV_TZ).strftime("%d.%m %H:%M")
        snippet = post.text.replace("\n", " ")
        if len(snippet) > 220:
            snippet = snippet[:217] + "..."
        lines.append(f"• <b>{post.channel_label}</b> ({local_t}): {snippet} <a href='{post.url}'>{link_label}</a>")

    await update.message.reply_text(
        "\n\n".join(lines),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=build_main_keyboard(lang),
    )


async def _answer_query_safe(query: Any) -> None:
    try:
        await query.answer()
    except TelegramError:
        pass


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.message:
        return

    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    chat_id = query.message.chat.id
    action, _, payload = query.data.partition(":")

    if action == "place" and payload == "add":
        user = storage.ensure_user(chat_id)
        places = storage.list_places(chat_id)
        if len(places) >= 8:
            await query.answer(t(user.lang, "place_limit_reached"), show_alert=True)
            return
        asyncio.create_task(_answer_query_safe(query))
        context.user_data["awaiting_place_name"] = True
        await query.edit_message_text(
            t(user.lang, "place_ask_name"),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(t(user.lang, "btn_cancel"), callback_data="place:cancel")]]
            ),
        )
        return

    # Acknowledge callback concurrently so message edits are not delayed by an extra round-trip.
    asyncio.create_task(_answer_query_safe(query))

    if action == "q":
        normalized = normalize_queue(payload)
        if not normalized:
            return
        user = storage.set_queue(chat_id, normalized, username=_tg_username(update))
        data = await _ensure_data(fetcher)
        seed_user_snapshots(storage, data, chat_id, normalized, datetime.now(KYIV_TZ))
        extra = ""
        if data:
            extra = "\n\n" + format_now_status(data, datetime.now(KYIV_TZ), normalized, lang=user.lang)
        await query.edit_message_text(
            t(user.lang, "queue_selected", q=format_queue(normalized), mins=user.lead_minutes) + extra,
            parse_mode=ParseMode.HTML,
        )
        return

    if action == "lead":
        try:
            minutes = int(payload)
        except ValueError:
            return
        if minutes not in LEAD_OPTIONS:
            return
        user = storage.set_lead_minutes(chat_id, minutes)
        await query.edit_message_text(
            format_settings_text(user),
            parse_mode=ParseMode.HTML,
            reply_markup=build_settings_keyboard(user),
        )
        return

    if action == "lang":
        if payload not in SUPPORTED_LANGS:
            return
        prev = storage.ensure_user(chat_id)
        if prev.lang == payload:
            return
        user = storage.set_lang(chat_id, payload)
        await query.edit_message_text(
            format_settings_text(user),
            parse_mode=ParseMode.HTML,
            reply_markup=build_settings_keyboard(user),
        )
        await context.bot.send_message(
            chat_id=chat_id,
            text=t(user.lang, "lang_updated"),
            reply_markup=build_main_keyboard(user.lang),
        )
        return

    if action == "toggle":
        if payload not in ("notify_on_restore", "notify_on_change", "notify_on_emergency", "paused", "show_schedule_card"):
            return
        user = storage.toggle_field(chat_id, payload)
        await query.edit_message_text(
            format_settings_text(user),
            parse_mode=ParseMode.HTML,
            reply_markup=build_settings_keyboard(user),
        )
        if payload == "show_schedule_card" and user.show_schedule_card:
            asyncio.create_task(_prewarm_cards_for_user(context.application, user))
        return

    if action == "action" and payload == "choose_queue":
        user = storage.ensure_user(chat_id)
        await query.edit_message_text(
            t(user.lang, "choose_queue"),
            reply_markup=build_queue_keyboard(user.lang),
        )
        return

    if action == "sched":
        parts = payload.split(":")
        if len(parts) < 3:
            return
        date_iso, mode, cb_queue = parts[0], parts[1], parts[2]
        place_id = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 0
        refresh_media = (len(parts) >= 5 and parts[4] == "1") or (len(parts) == 4 and place_id != 0)
        normalized_q = normalize_queue(cb_queue)
        if mode not in ("on", "off") or not normalized_q:
            return
        try:
            target_dt = datetime.strptime(date_iso, "%Y-%m-%d").replace(tzinfo=KYIV_TZ)
        except ValueError:
            return
        user = storage.ensure_user(chat_id)
        data = await _ensure_data(fetcher)
        if not data:
            return
        places = storage.list_places(chat_id)
        matched = _find_matching_place(places, normalized_q, place_id or None)
        today_date = datetime.now(KYIV_TZ).date()
        if target_dt.date() == today_date:
            base_title = t(user.lang, "today_title")
        elif target_dt.date() == today_date + timedelta(days=1):
            base_title = t(user.lang, "tomorrow_title")
        else:
            base_title = target_dt.strftime("%d.%m")
        full_title = f"{html.escape(matched.name)} · {base_title}" if matched else base_title
        card_title = f"{matched.name} · {base_title}" if matched else base_title
        msg = format_day_schedule(data, target_dt, normalized_q, full_title, lang=user.lang, mode=mode)
        markup = build_schedule_keyboard(
            data,
            target_dt,
            normalized_q,
            mode=mode,
            lang=user.lang,
            places=places,
            active_place_id=matched.id if matched else None,
            user_queue=user.queue,
        )
        if getattr(query.message, "photo", None) and len(msg) <= 1024:
            if refresh_media:
                key = _card_cache_key(data, target_dt, normalized_q, card_title, user.lang)
                card_cache: dict[tuple[str, str, str, str, str, str], str] = context.application.bot_data.setdefault(
                    "card_file_ids", {}
                )
                cached_file_id = card_cache.get(key) if key else None
                if cached_file_id:
                    try:
                        await query.edit_message_media(
                            media=InputMediaPhoto(media=cached_file_id, caption=msg, parse_mode=ParseMode.HTML),
                            reply_markup=markup,
                        )
                        return
                    except BadRequest as exc:
                        if "message is not modified" in str(exc).lower():
                            return
                        if key:
                            card_cache.pop(key, None)
                    except TelegramError:
                        if key:
                            card_cache.pop(key, None)

                rendered = await _get_or_render_card_bytes(
                    context.application, data, target_dt, normalized_q, card_title, user.lang
                )
                if rendered:
                    try:
                        edited = await query.edit_message_media(
                            media=InputMediaPhoto(media=rendered[1], caption=msg, parse_mode=ParseMode.HTML),
                            reply_markup=markup,
                        )
                        if key and getattr(edited, "photo", None):
                            if len(card_cache) > 128:
                                card_cache.clear()
                            card_cache[key] = edited.photo[-1].file_id
                        return
                    except BadRequest as exc:
                        if "message is not modified" in str(exc).lower():
                            return
            try:
                await query.edit_message_caption(
                    caption=msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            except BadRequest as exc:
                if "message is not modified" not in str(exc).lower():
                    raise
        else:
            try:
                await query.edit_message_text(
                    msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
            except BadRequest as exc:
                if "message is not modified" not in str(exc).lower():
                    raise
        return

    if action == "now":
        parts = payload.split(":")
        if len(parts) < 2:
            return
        subaction, cb_queue = parts[0], parts[1]
        place_id = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
        normalized_q = normalize_queue(cb_queue)
        if not normalized_q:
            return
        user = storage.ensure_user(chat_id)
        data = await _ensure_data(fetcher)
        if not data:
            return
        now_dt = datetime.now(KYIV_TZ)
        places = storage.list_places(chat_id)
        matched = _find_matching_place(places, normalized_q, place_id or None)
        if subaction == "refresh":
            msg = format_now_status(
                data,
                now_dt,
                normalized_q,
                lang=user.lang,
                place_name=matched.name if matched else None,
            )
            try:
                await query.edit_message_text(
                    msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=build_now_keyboard(
                        normalized_q,
                        lang=user.lang,
                        places=places,
                        active_place_id=matched.id if matched else None,
                        user_queue=user.queue,
                    ),
                )
            except BadRequest as exc:
                if "message is not modified" not in str(exc).lower():
                    raise
        elif subaction == "today":
            base_title = t(user.lang, "today_title")
            full_title = f"{html.escape(matched.name)} · {base_title}" if matched else base_title
            card_title = f"{matched.name} · {base_title}" if matched else base_title
            msg = format_day_schedule(
                data, now_dt, normalized_q, full_title, lang=user.lang, mode="off"
            )
            markup = build_schedule_keyboard(
                data,
                now_dt,
                normalized_q,
                mode="off",
                lang=user.lang,
                places=places,
                active_place_id=matched.id if matched else None,
                user_queue=user.queue,
            )
            if user.show_schedule_card:
                sent = await _send_card_photo_to_chat(
                    context.application,
                    chat_id,
                    data,
                    now_dt,
                    normalized_q,
                    card_title,
                    user.lang,
                    msg,
                    reply_markup=markup,
                )
                if sent:
                    return
            await query.edit_message_text(
                msg,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
        return

    if action == "all" and payload == "refresh":
        user = storage.ensure_user(chat_id)
        data = await _ensure_data(fetcher)
        if not data:
            return
        places = storage.list_places(chat_id)
        msg = format_all_queues_status(
            data,
            datetime.now(KYIV_TZ),
            user_queue=user.queue,
            places=places,
            lang=user.lang,
        )
        try:
            await query.edit_message_text(
                msg,
                parse_mode=ParseMode.HTML,
                reply_markup=build_all_keyboard(user.lang),
            )
        except BadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                raise
        return

    if action == "place":
        user = storage.ensure_user(chat_id)
        subaction, _, sub_id = payload.partition(":")
        if subaction == "settings":
            await query.edit_message_text(
                format_settings_text(user),
                parse_mode=ParseMode.HTML,
                reply_markup=build_settings_keyboard(user),
            )
            return
        if subaction == "cancel":
            context.user_data.pop("awaiting_place_name", None)
            context.user_data.pop("pending_place_name", None)
        elif subaction == "del" and sub_id.isdigit():
            storage.delete_place(chat_id, int(sub_id))
        elif subaction == "now" and sub_id.isdigit():
            place = storage.get_place(chat_id, int(sub_id))
            if place:
                data = await _ensure_data(fetcher)
                if not data:
                    return
                places = storage.list_places(chat_id)
                msg = format_now_status(
                    data,
                    datetime.now(KYIV_TZ),
                    place.queue,
                    lang=user.lang,
                    place_name=place.name,
                )
                await query.edit_message_text(
                    msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=build_now_keyboard(
                        place.queue,
                        lang=user.lang,
                        places=places,
                        active_place_id=place.id,
                        user_queue=user.queue,
                    ),
                )
            return

        data = fetcher.data or await _ensure_data(fetcher)
        places = storage.list_places(chat_id)
        msg = format_places_overview(
            data,
            datetime.now(KYIV_TZ),
            places,
            user_queue=user.queue,
            lang=user.lang,
        )
        await query.edit_message_text(
            msg,
            parse_mode=ParseMode.HTML,
            reply_markup=build_places_keyboard(places, lang=user.lang),
        )
        return

    if action == "place_q":
        normalized_q = normalize_queue(payload)
        pending_name = context.user_data.pop("pending_place_name", None)
        user = storage.ensure_user(chat_id)
        if not normalized_q or not pending_name:
            places = storage.list_places(chat_id)
            data = fetcher.data
            await query.edit_message_text(
                format_places_overview(data, datetime.now(KYIV_TZ), places, user_queue=user.queue, lang=user.lang),
                parse_mode=ParseMode.HTML,
                reply_markup=build_places_keyboard(places, lang=user.lang),
            )
            return
        new_place = storage.add_place(chat_id, str(pending_name), normalized_q)
        data = fetcher.data or await _ensure_data(fetcher)
        if not user.queue:
            user = storage.set_queue(chat_id, normalized_q)
            seed_user_snapshots(storage, data, chat_id, normalized_q, datetime.now(KYIV_TZ))
        places = storage.list_places(chat_id)
        banner = t(user.lang, "place_added", name=html.escape(new_place.name), q=format_queue(normalized_q))
        overview = format_places_overview(data, datetime.now(KYIV_TZ), places, user_queue=user.queue, lang=user.lang)
        await query.edit_message_text(
            f"{banner}\n\n{overview}",
            parse_mode=ParseMode.HTML,
            reply_markup=build_places_keyboard(places, lang=user.lang),
        )


async def on_text_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if text in NOW_BUTTON_LABELS:
        context.user_data.pop("awaiting_place_name", None)
        await cmd_now(update, context)
    elif text in TODAY_BUTTON_LABELS:
        context.user_data.pop("awaiting_place_name", None)
        await cmd_today(update, context)
    elif text in TOMORROW_BUTTON_LABELS:
        context.user_data.pop("awaiting_place_name", None)
        await cmd_tomorrow(update, context)
    elif text in SETTINGS_BUTTON_LABELS:
        context.user_data.pop("awaiting_place_name", None)
        await cmd_settings(update, context)
    elif context.user_data.pop("awaiting_place_name", False) and update.effective_chat:
        storage: Storage = context.application.bot_data["storage"]
        user = storage.ensure_user(update.effective_chat.id)
        cleaned = " ".join(text.split())[:24]
        if not cleaned:
            context.user_data["awaiting_place_name"] = True
            await update.message.reply_text(
                t(user.lang, "place_ask_name"),
                parse_mode=ParseMode.HTML,
            )
            return
        context.user_data["pending_place_name"] = cleaned
        await update.message.reply_text(
            t(user.lang, "place_pick_queue", name=html.escape(cleaned)),
            parse_mode=ParseMode.HTML,
            reply_markup=build_place_queue_keyboard(user.lang),
        )


async def _run_alert_pass(app: Application) -> None:
    fetcher: ScheduleFetcher = app.bot_data["fetcher"]
    storage: Storage = app.bot_data["storage"]
    data = fetcher.data
    if data is None:
        return
    now = datetime.now(KYIV_TZ)
    pending: list[tuple[UserConfig, PendingAlert]] = []
    for user in storage.list_active_users():
        for alert in evaluate_user_alerts(user, data, now, storage):
            pending.append((user, alert))
    if not pending:
        return
    if len(pending) == 1:
        user, alert = pending[0]
        await _send_alert_safe(app, storage, user, alert, data)
        return
    sem = asyncio.Semaphore(10)

    async def _dispatch(u: UserConfig, a: PendingAlert) -> None:
        async with sem:
            await _send_alert_safe(app, storage, u, a, data)

    await asyncio.gather(*(_dispatch(u, a) for u, a in pending), return_exceptions=True)


async def _fetch_loop(app: Application, config: Config) -> None:
    fetcher: ScheduleFetcher = app.bot_data["fetcher"]
    storage: Storage = app.bot_data["storage"]
    while True:
        try:
            prev_version = fetcher.content_version
            new_data = await fetcher.refresh()
            if new_data is not None and fetcher.content_version != prev_version:
                await _run_alert_pass(app)
                await _prewarm_active_cards(app)
            cutoff = int((datetime.now(KYIV_TZ) - timedelta(days=3)).timestamp())
            storage.cleanup_old_notifications(cutoff)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error in fetch loop: %s", exc)
        await asyncio.sleep(config.fetch_interval_seconds)


async def _send_alert_safe(
    app: Application,
    storage: Storage,
    user: UserConfig,
    alert: PendingAlert,
    data: dict,
) -> None:
    if user.show_schedule_card and alert.card_day_dt and alert.card_queue and alert.card_title:
        places = storage.list_places(user.chat_id)
        matched = _find_matching_place(places, alert.card_queue)
        card_title = f"{matched.name} · {alert.card_title}" if matched else alert.card_title
        try:
            sent = await _send_card_photo_to_chat(
                app,
                user.chat_id,
                data,
                alert.card_day_dt,
                alert.card_queue,
                card_title,
                user.lang,
                alert.text,
            )
            if sent:
                return
        except Forbidden:
            logger.info("User %s blocked the bot; pausing notifications.", user.chat_id)
            if not user.paused:
                storage.toggle_field(user.chat_id, "paused")
            return
    await _send_safe(app, storage, user, alert.text)


async def _send_safe(app: Application, storage: Storage, user: UserConfig, text: str) -> None:
    try:
        await app.bot.send_message(
            chat_id=user.chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Forbidden:
        logger.info("User %s blocked the bot; pausing notifications.", user.chat_id)
        if not user.paused:
            storage.toggle_field(user.chat_id, "paused")
    except TelegramError as exc:
        logger.warning("Failed to send alert to %s: %s", user.chat_id, exc)


async def _alert_loop(app: Application, config: Config) -> None:
    while True:
        try:
            await _run_alert_pass(app)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error in alert loop: %s", exc)
        await asyncio.sleep(config.alert_tick_seconds)


async def _process_channel_updates(app: Application, seed_only: bool = False) -> None:
    monitor: ChannelMonitor = app.bot_data["channel_monitor"]
    storage: Storage = app.bot_data["storage"]
    posts_by_channel = await monitor.fetch_all()
    for channel, posts in posts_by_channel.items():
        if not posts:
            continue
        latest_id = max(p.numeric_id for p in posts)
        watermark = storage.get_channel_watermark(channel)
        if watermark is None:
            storage.set_channel_watermark(channel, latest_id)
            continue

        new_posts = [p for p in posts if p.numeric_id > watermark]
        if not new_posts:
            continue
        storage.set_channel_watermark(channel, latest_id)

        if seed_only:
            continue

        emergency_posts = [p for p in new_posts if is_emergency_power_post(p.text)]
        if not emergency_posts:
            continue

        users = storage.list_emergency_users()
        for post in emergency_posts:
            for user in users:
                event_key = f"chan:{post.post_id}"
                if storage.was_notified(user.chat_id, event_key):
                    continue
                msg = format_emergency_alert(post, lang=user.lang)
                await _send_safe(app, storage, user, msg)
                storage.mark_notified(user.chat_id, event_key, int(datetime.now(KYIV_TZ).timestamp()))


async def _channel_loop(app: Application, config: Config) -> None:
    while True:
        try:
            await _process_channel_updates(app, seed_only=False)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error in channel loop: %s", exc)
        await asyncio.sleep(config.channel_check_interval_seconds)


async def _register_bot_commands(app: Application) -> None:
    commands_by_lang: dict[str | None, list[tuple[str, str]]] = {
        None: [
            ("now", "Статус світла зараз"),
            ("today", "Графік на сьогодні"),
            ("tomorrow", "Графік на завтра"),
            ("all", "Стан усіх 12 черг зараз"),
            ("places", "Мої місця (Дім, Друзі…)"),
            ("incidents", "Термінові перебої/обстріли"),
            ("queue", "Обрати або змінити чергу"),
            ("settings", "Налаштування сповіщень"),
            ("help", "Довідка та команди"),
            ("start", "Перезапустити бота"),
        ],
        "uk": [
            ("now", "Статус світла зараз"),
            ("today", "Графік на сьогодні"),
            ("tomorrow", "Графік на завтра"),
            ("all", "Стан усіх 12 черг зараз"),
            ("places", "Мої місця (Дім, Друзі…)"),
            ("incidents", "Термінові перебої/обстріли"),
            ("queue", "Обрати або змінити чергу"),
            ("settings", "Налаштування сповіщень"),
            ("help", "Довідка та команди"),
            ("start", "Перезапустити бота"),
        ],
        "ru": [
            ("now", "Статус света сейчас"),
            ("today", "График на сегодня"),
            ("tomorrow", "График на завтра"),
            ("all", "Статус всех 12 очередей сейчас"),
            ("places", "Мои места (Дом, Друзья…)"),
            ("incidents", "Срочные перебои/обстрелы"),
            ("queue", "Выбрать или сменить очередь"),
            ("settings", "Настройки уведомлений"),
            ("help", "Справка и команды"),
            ("start", "Перезапустить бота"),
        ],
        "en": [
            ("now", "Current power status"),
            ("today", "Today's outage schedule"),
            ("tomorrow", "Tomorrow's outage schedule"),
            ("all", "All 12 queues status now"),
            ("places", "My places (Home, Friends…)"),
            ("incidents", "Recent urgent power reports"),
            ("queue", "Choose or change queue"),
            ("settings", "Notification settings"),
            ("help", "Help & commands"),
            ("start", "Restart bot"),
        ],
    }
    for lang_code, items in commands_by_lang.items():
        bot_cmds = [BotCommand(cmd, desc) for cmd, desc in items]
        try:
            await app.bot.set_my_commands(bot_cmds, language_code=lang_code)
        except TelegramError as exc:
            logger.warning("Failed to set bot commands (lang=%s): %s", lang_code, exc)


async def post_init(app: Application) -> None:
    config: Config = app.bot_data["config"]
    fetcher: ScheduleFetcher = app.bot_data["fetcher"]
    await _register_bot_commands(app)
    await fetcher.refresh()
    await _process_channel_updates(app, seed_only=True)
    app.bot_data["tasks"] = [
        asyncio.create_task(_prewarm_active_cards(app), name="prewarm_cards"),
        asyncio.create_task(_fetch_loop(app, config), name="fetch_loop"),
        asyncio.create_task(_alert_loop(app, config), name="alert_loop"),
        asyncio.create_task(_channel_loop(app, config), name="channel_loop"),
    ]
    logger.info(
        "Background tasks started (fetch=%ss, alert=%ss, channels=%ss)",
        config.fetch_interval_seconds,
        config.alert_tick_seconds,
        config.channel_check_interval_seconds,
    )


async def post_shutdown(app: Application) -> None:
    for task in app.bot_data.get("tasks", []):
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    fetcher: ScheduleFetcher = app.bot_data["fetcher"]
    await fetcher.close()
    storage: Storage = app.bot_data["storage"]
    storage.close()
    logger.info("Bot shut down cleanly.")


def build_application(config: Config) -> Application:
    storage = Storage(config.db_path, database_url=config.database_url)
    logger.info("Storage backend: %s", "PostgreSQL" if config.database_url else f"SQLite ({config.db_path})")
    fetcher = ScheduleFetcher(
        config.primary_url,
        config.fallback_url,
        config.cache_path,
        zoe_schedule_url=config.zoe_schedule_url,
        zoe_tg_url=config.zoe_tg_url,
    )
    channel_monitor = ChannelMonitor()

    app = (
        Application.builder()
        .token(config.bot_token)
        .concurrent_updates(True)
        .connection_pool_size(20)
        .get_updates_connection_pool_size(4)
        .pool_timeout(10.0)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.bot_data["config"] = config
    app.bot_data["storage"] = storage
    app.bot_data["fetcher"] = fetcher
    app.bot_data["channel_monitor"] = channel_monitor

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CommandHandler("now", cmd_now))
    app.add_handler(CommandHandler("today", cmd_today))
    app.add_handler(CommandHandler("tomorrow", cmd_tomorrow))
    app.add_handler(CommandHandler("all", cmd_all))
    app.add_handler(CommandHandler("places", cmd_places))
    app.add_handler(CommandHandler("incidents", cmd_incidents))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text_button))
    return app


def main() -> None:
    config = load_config()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if not config.bot_token:
        raise SystemExit(
            "Помилка: не задано BOT_TOKEN.\n"
            "Створіть файл .env на основі .env.example та вставте токен від @BotFather."
        )
    app = build_application(config)
    logger.info("Starting Zaporizhzhia Svitlo Bot...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
