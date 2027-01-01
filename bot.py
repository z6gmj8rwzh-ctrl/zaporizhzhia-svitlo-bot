"""Telegram bot entrypoint for Zaporizhzhia power outage warnings."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import html
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputMediaPhoto,
    InputTextMessageContent,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, NetworkError, TelegramError, TimedOut
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    InlineQueryHandler,
    MessageHandler,
    filters,
)

from card_renderer import render_schedule_card_png, render_weekly_stats_card_png
from config import KYIV_TZ, ZOE_OUTAGE_URL, ZOE_TELEGRAM_URL, Config, load_config
from fetcher import ScheduleFetcher
from game_server import GameWebServer
from i18n import (
    DEFAULT_LANG,
    DEFAULT_TONE,
    LANG_BUTTONS,
    LANG_DISPLAY_NAMES,
    SUPPORTED_LANGS,
    SUPPORTED_TONES,
    effective_tone_for_chat,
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
    format_weekly_stats,
    inline_all_brief,
    inline_day_brief,
    inline_now_brief,
    normalize_queue,
    schedule_signature,
)
from storage import Storage, UserConfig, UserPlace

logger = logging.getLogger(__name__)

LEAD_OPTIONS = (5, 10, 15, 30, 60)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_BENIGN_EDIT_ERRORS = (
    "message is not modified",
    "message to edit not found",
    "message can't be edited",
)


def _telegram_text_len(html_text: str) -> int:
    """Return visible Telegram text length in UTF-16 code units (excluding HTML markup)."""
    plain = html.unescape(_HTML_TAG_RE.sub("", html_text))
    return len(plain.encode("utf-16-le")) // 2


def _put_bounded(cache: dict[Any, Any], key: Any, value: Any, max_size: int = 128) -> None:
    if key in cache:
        cache.pop(key, None)
    while len(cache) >= max_size:
        cache.pop(next(iter(cache)), None)
    cache[key] = value


def _spawn_bg(app: Application, coro: Any, *, name: str | None = None) -> asyncio.Task[Any]:
    """Launch a background task while retaining a strong reference until completion."""
    bg_tasks: set[asyncio.Task[Any]] = app.bot_data.setdefault("bg_tasks", set())
    task = asyncio.create_task(coro, name=name)
    bg_tasks.add(task)

    def _on_done(t_obj: asyncio.Task[Any]) -> None:
        bg_tasks.discard(t_obj)
        if t_obj.cancelled():
            return
        exc = t_obj.exception()
        if exc is not None:
            logger.warning("Background task %s failed: %s", t_obj.get_name(), exc)

    task.add_done_callback(_on_done)
    return task


async def _db(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Run synchronous storage operations off the asyncio event loop."""
    return await asyncio.to_thread(fn, *args, **kwargs)


def _clear_place_input(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("awaiting_place_name", None)
    context.user_data.pop("awaiting_send_target", None)


async def _edit_text_safe(
    query: Any,
    text: str,
    *,
    parse_mode: str | None = ParseMode.HTML,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    try:
        await query.edit_message_text(
            text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )
    except BadRequest as exc:
        low = str(exc).lower()
        if not any(msg in low for msg in _BENIGN_EDIT_ERRORS):
            raise


async def _edit_caption_safe(
    query: Any,
    caption: str,
    *,
    parse_mode: str | None = ParseMode.HTML,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    try:
        await query.edit_message_caption(
            caption=caption,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )
    except BadRequest as exc:
        low = str(exc).lower()
        if not any(msg in low for msg in _BENIGN_EDIT_ERRORS):
            raise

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
    elif data.get("availability", {}).get(day_timestamp_for(day_dt)) == "unpublished":
        rows.append(
            [InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"sched:{date_iso}:off:{queue}:{pid}:0")]
        )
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


def build_all_keyboard(lang: str = DEFAULT_LANG, user_queue: str | None = None) -> InlineKeyboardMarkup:
    stats_cb = f"stats:summary:{user_queue}:0:7" if user_queue else "stats:ranking:GPV1.1:0:7"
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data="all:refresh"),
                InlineKeyboardButton(t(lang, "btn_stats"), callback_data=stats_cb),
            ]
        ]
    )


def build_stats_keyboard(
    queue: str | None,
    view: str,
    lang: str = DEFAULT_LANG,
    places: list[UserPlace] | None = None,
    active_place_id: int | None = None,
    user_queue: str | None = None,
    days: int = 7,
) -> InlineKeyboardMarkup:
    pid = active_place_id or 0
    q_cb = queue or user_queue or "GPV1.1"
    period = 30 if days >= 30 else 7
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"{'✅ ' if period == 7 else ''}{t(lang, 'btn_stats_7d')}",
                callback_data=f"stats:{view}:{q_cb}:{pid}:7",
            ),
            InlineKeyboardButton(
                f"{'✅ ' if period == 30 else ''}{t(lang, 'btn_stats_30d')}",
                callback_data=f"stats:{view}:{q_cb}:{pid}:30",
            ),
        ]
    ]
    if view == "ranking":
        action_row: list[InlineKeyboardButton] = []
        if queue or user_queue:
            action_row.append(
                InlineKeyboardButton(
                    t(lang, "btn_stats_details"), callback_data=f"stats:summary:{q_cb}:{pid}:{period}"
                )
            )
        action_row.append(
            InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"stats:ranking:{q_cb}:{pid}:{period}")
        )
        rows.append(action_row)
    else:
        rows.append(
            [
                InlineKeyboardButton(
                    t(lang, "btn_stats_ranking"), callback_data=f"stats:ranking:{q_cb}:{pid}:{period}"
                ),
                InlineKeyboardButton(
                    t(lang, "btn_now_refresh"), callback_data=f"stats:summary:{q_cb}:{pid}:{period}"
                ),
            ]
        )
    if view != "ranking":
        rows.extend(
            _place_switcher_rows(
                places or [],
                active_place_id,
                user_queue,
                lang,
                lambda p: f"stats:summary:{p.queue}:{p.id}:{period}",
                lambda q: f"stats:summary:{q}:0:{period}",
            )
        )
    return InlineKeyboardMarkup(rows)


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
    tone_row = [
        InlineKeyboardButton(
            f"{'✅ ' if user.tone == code else ''}{t(lang, f'btn_tone_{code}')}",
            callback_data=f"tone:{code}",
        )
        for code in SUPPORTED_TONES
    ]
    card_label = t(lang, "toggle_card_on" if user.show_schedule_card else "toggle_card_off")

    return InlineKeyboardMarkup(
        [
            lead_row,
            lang_row,
            tone_row,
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
        lang_name=LANG_DISPLAY_NAMES.get(lang, lang),
        tone_name=t(lang, f"tone_{user.tone}"),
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
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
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
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    await update.message.reply_text(
        t(user.lang, "help_text", zoe_url=ZOE_OUTAGE_URL, zoe_tg=ZOE_TELEGRAM_URL),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=build_main_keyboard(user.lang),
    )


async def cmd_queue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))

    if context.args:
        parsed = normalize_queue(context.args[0])
        if parsed:
            user = await _db(storage.set_queue, update.effective_chat.id, parsed, username=_tg_username(update))
            data = await _ensure_data(fetcher)
            await _db(seed_user_snapshots, storage, data, user.chat_id, parsed, datetime.now(KYIV_TZ))
            if user.show_schedule_card:
                _spawn_bg(context.application, _prewarm_cards_for_user(context.application, user), name="prewarm_user")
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
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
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
    places = await _db(storage.list_places, user.chat_id)
    matched = _find_matching_place(places, queue)
    msg = format_now_status(
        data,
        datetime.now(KYIV_TZ),
        queue,
        lang=user.lang,
        place_name=matched.name if matched else None,
        tone=effective_tone_for_chat(user.chat_id, user.tone),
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
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    data = await _ensure_data(fetcher)
    if not data:
        await update.message.reply_text(t(user.lang, "fetch_error"))
        return
    places = await _db(storage.list_places, user.chat_id)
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
        reply_markup=build_all_keyboard(user.lang, user_queue=user.queue),
    )


def _stats_card_cache_key(
    stats: list[Any],
    queue: str | None,
    view: str,
    place_name: str | None,
    places: list[Any] | None,
    lang: str,
    today_iso: str,
    days: int = 7,
) -> tuple[str, str, str, str, str, str, int] | None:
    if not stats:
        return None
    period = 30 if days >= 30 else 7
    raw_sig = "|".join(f"{r.day_iso}:{r.queue}:{r.off_minutes}" for r in stats)
    if view == "ranking" and places:
        raw_sig += "#" + "|".join(f"{p.queue}:{p.name}" for p in places)
    digest = hashlib.sha256(raw_sig.encode("utf-8")).hexdigest()[:16]
    return (today_iso, queue or "", view, place_name or "", lang, digest, period)


async def _get_or_render_stats_card_bytes(
    app: Application,
    stats: list[Any],
    queue: str | None,
    now_dt: datetime,
    view: str,
    place_name: str | None,
    places: list[Any] | None,
    lang: str,
    days: int = 7,
) -> tuple[tuple[str, str, str, str, str, str, int], bytes] | None:
    today_iso = now_dt.astimezone(KYIV_TZ).date().isoformat()
    key = _stats_card_cache_key(stats, queue, view, place_name, places, lang, today_iso, days=days)
    if not key:
        return None
    bytes_cache: dict[tuple[str, str, str, str, str, str, int], bytes] = app.bot_data.setdefault("stats_card_bytes", {})
    cached = bytes_cache.get(key)
    if cached is not None:
        return key, cached
    png_bytes = await asyncio.to_thread(
        render_weekly_stats_card_png,
        stats,
        queue,
        now_dt,
        lang=lang,
        place_name=place_name,
        places=places,
        view=view,
        days=days,
    )
    if not png_bytes:
        return None
    _put_bounded(bytes_cache, key, png_bytes, max_size=64)
    return key, png_bytes


async def _send_stats_card_photo_to_chat(
    app: Application,
    chat_id: int,
    stats: list[Any],
    queue: str | None,
    now_dt: datetime,
    view: str,
    place_name: str | None,
    places: list[Any] | None,
    lang: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    days: int = 7,
) -> bool:
    if _telegram_text_len(caption) > 1024:
        return False
    today_iso = now_dt.astimezone(KYIV_TZ).date().isoformat()
    key = _stats_card_cache_key(stats, queue, view, place_name, places, lang, today_iso, days=days)
    if not key:
        return False
    card_cache: dict[tuple[str, str, str, str, str, str, int], str] = app.bot_data.setdefault("stats_card_file_ids", {})

    async def _try_send_cached(file_id: str) -> bool:
        try:
            await app.bot.send_photo(
                chat_id=chat_id,
                photo=file_id,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return True
        except Forbidden:
            raise
        except TelegramError:
            card_cache.pop(key, None)
            return False

    cached_file_id = card_cache.get(key)
    if cached_file_id and await _try_send_cached(cached_file_id):
        return True

    upload_locks: dict[tuple[str, str, str, str, str, str, int], asyncio.Lock] = app.bot_data.setdefault(
        "stats_card_upload_locks", {}
    )
    key_lock = upload_locks.get(key)
    if key_lock is None:
        key_lock = asyncio.Lock()
        _put_bounded(upload_locks, key, key_lock, max_size=64)

    async with key_lock:
        cached_file_id = card_cache.get(key)
        if cached_file_id and await _try_send_cached(cached_file_id):
            return True

        rendered = await _get_or_render_stats_card_bytes(
            app, stats, queue, now_dt, view, place_name, places, lang, days=days
        )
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
            logger.warning("Failed to send stats card to %s; falling back to text: %s", chat_id, exc)
            return False
        if sent.photo:
            _put_bounded(card_cache, key, sent.photo[-1].file_id, max_size=64)
        return True


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    await _ensure_data(fetcher)
    await asyncio.to_thread(fetcher.sync_pending_stats, storage)

    period_days = 7
    if context.args:
        arg = context.args[0].strip().lower()
        if arg in ("30", "30d", "month", "m", "місяць", "месяц"):
            period_days = 30

    now_dt = datetime.now(KYIV_TZ)
    start_iso = (now_dt.date() - timedelta(days=period_days - 1)).isoformat()
    end_iso = now_dt.date().isoformat()
    stats = await _db(storage.get_daily_stats, start_iso, end_iso)
    places = await _db(storage.list_places, user.chat_id)
    queue = user.queue
    view = "summary" if queue else "ranking"
    matched = _find_matching_place(places, queue) if queue else None
    place_name = matched.name if matched else None
    msg = format_weekly_stats(
        stats,
        queue,
        now_dt,
        lang=user.lang,
        place_name=place_name,
        places=places,
        view=view,
        days=period_days,
    )
    markup = build_stats_keyboard(
        queue,
        view,
        lang=user.lang,
        places=places,
        active_place_id=matched.id if matched else None,
        user_queue=user.queue,
        days=period_days,
    )
    if user.show_schedule_card and stats:
        sent = await _send_stats_card_photo_to_chat(
            context.application,
            user.chat_id,
            stats,
            queue,
            now_dt,
            view,
            place_name,
            places,
            user.lang,
            msg,
            reply_markup=markup,
            days=period_days,
        )
        if sent:
            return
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )


def build_game_keyboard(webapp_url: str, lang: str = DEFAULT_LANG) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if webapp_url.startswith("https://"):
        sep = "&" if "?" in webapp_url else "?"
        launch_url = f"{webapp_url}{sep}lang={lang}"
        rows.append([InlineKeyboardButton(t(lang, "game_btn_play"), web_app=WebAppInfo(url=launch_url))])
    rows.append([InlineKeyboardButton(t(lang, "game_btn_refresh"), callback_data="game:refresh")])
    return InlineKeyboardMarkup(rows)


def format_game_hub_text(
    storage: Storage,
    chat_id: int,
    lang: str,
    webapp_url: str,
) -> str:
    lines = [t(lang, "game_title"), "", t(lang, "game_desc"), ""]
    me = storage.get_user_game_rank(chat_id)
    if me:
        rec, rank = me
        lines.append(
            t(
                lang,
                "game_your_best",
                score=f"{rec.best_score:,}".replace(",", " "),
                wave=rec.best_wave,
                kills=rec.best_kills,
                rank=rank,
            )
        )
    else:
        lines.append(t(lang, "game_no_best"))

    board = storage.get_game_leaderboard(limit=10)
    lines.append("")
    lines.append(t(lang, "game_lb_header"))
    if not board:
        lines.append(t(lang, "game_lb_empty"))
    else:
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        for idx, item in enumerate(board, start=1):
            prefix = medals.get(idx, f"{idx}.")
            name_safe = html.escape(item.display_name)
            score_fmt = f"{item.best_score:,}".replace(",", " ")
            me_tag = " <b>←</b>" if item.chat_id == chat_id else ""
            lines.append(f"{prefix} <b>{name_safe}</b> — <code>{score_fmt}</code> (W{item.best_wave}){me_tag}")

    if not webapp_url.startswith("https://"):
        lines.append("")
        lines.append(t(lang, "game_no_domain"))
    return "\n".join(lines)


async def cmd_game(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    config: Config = context.application.bot_data["config"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    msg = await _db(format_game_hub_text, storage, user.chat_id, user.lang, config.webapp_url)
    await update.message.reply_text(
        msg,
        parse_mode=ParseMode.HTML,
        reply_markup=build_game_keyboard(config.webapp_url, lang=user.lang),
    )


def _is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    config: Config | None = context.application.bot_data.get("config")
    if not config or not config.admin_chat_ids:
        return False
    chat = update.effective_chat
    user = update.effective_user
    if not chat or chat.id not in config.admin_chat_ids:
        return False
    if user is not None and user.id not in config.admin_chat_ids:
        return False
    return True


async def cmd_admin_scores(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: inspect leaderboard with chat_ids and command cheatsheet."""
    if not _is_admin(update, context) or not update.message:
        return
    storage: Storage = context.application.bot_data["storage"]
    board = await _db(storage.get_game_leaderboard, 30)
    lines = ["🛠 <b>Админ-панель рекордов ПВО</b>\n"]
    if not board:
        lines.append("<i>Таблица рекордов пуста.</i>")
    else:
        for idx, rec in enumerate(board, start=1):
            name_safe = html.escape(rec.display_name)
            score_fmt = f"{rec.best_score:,}".replace(",", " ")
            lines.append(
                f"{idx}. <b>{name_safe}</b> (<code>{rec.chat_id}</code>) — "
                f"<b>{score_fmt}</b> · W{rec.best_wave} · {rec.best_kills} зб."
            )
    lines.append(
        "\n<b>Команды:</b>\n"
        "• <code>/setscore @ник 15000 6 80</code> — изменить очки [волна] [сбито]\n"
        "• <code>/setscore 7947384146 15000</code> — по chat_id\n"
        "• <code>/delscore @ник</code> — удалить игрока из топа\n"
        "• <code>/resetlb confirm</code> — очистить весь рейтинг\n"
        "• <code>/send 5954878430 текст</code> — отправить текст от бота\n"
        "• <code>/send 5954878430</code> — затем отправь голосовое/фото/кружок"
    )
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cmd_admin_setscore(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: directly set a player's score, wave, and kills."""
    if not _is_admin(update, context) or not update.message:
        return
    args = context.args or []
    if len(args) < 2:
        await update.message.reply_text(
            "Использование: <code>/setscore &lt;@ник или chat_id&gt; &lt;очки&gt; [волна] [сбито]</code>\n"
            "Пример: <code>/setscore @helmoftheoverIord 25000 8 110</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    identifier = args[0]
    try:
        score = int(args[1])
        wave = int(args[2]) if len(args) >= 3 else None
        kills = int(args[3]) if len(args) >= 4 else None
    except ValueError:
        await update.message.reply_text("❌ Очки, волна и сбито должны быть целыми числами.")
        return

    storage: Storage = context.application.bot_data["storage"]
    result = await _db(storage.admin_set_game_score, identifier, score, wave, kills)
    if result is None:
        await update.message.reply_text(
            f"❌ Игрок <code>{html.escape(identifier)}</code> не найден в базе. "
            "Посмотри список через /scores или укажи его числовой <code>chat_id</code>.",
            parse_mode=ParseMode.HTML,
        )
        return
    rec, rank = result
    score_fmt = f"{rec.best_score:,}".replace(",", " ")
    await update.message.reply_text(
        f"✅ Рекорд обновлён!\n"
        f"• Игрок: <b>{html.escape(rec.display_name)}</b> (<code>{rec.chat_id}</code>)\n"
        f"• Счёт: <b>{score_fmt}</b> · Волна: <b>W{rec.best_wave}</b> · Сбито: <b>{rec.best_kills}</b>\n"
        f"• Место в рейтинге: <b>#{rank}</b>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_admin_delscore(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: remove a player from the game leaderboard."""
    if not _is_admin(update, context) or not update.message:
        return
    args = context.args or []
    if not args:
        await update.message.reply_text(
            "Использование: <code>/delscore &lt;@ник или chat_id&gt;</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    identifier = " ".join(args)
    storage: Storage = context.application.bot_data["storage"]
    deleted = await _db(storage.admin_delete_game_score, identifier)
    if deleted is None:
        await update.message.reply_text(
            f"❌ Игрок <code>{html.escape(identifier)}</code> не найден в таблице рекордов.",
            parse_mode=ParseMode.HTML,
        )
        return
    await update.message.reply_text(
        f"🗑 Удалён из рейтинга: <b>{html.escape(deleted.display_name)}</b> "
        f"(<code>{deleted.chat_id}</code>, было {deleted.best_score}).",
        parse_mode=ParseMode.HTML,
    )


async def cmd_admin_resetlb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: wipe the entire game leaderboard (requires 'confirm')."""
    if not _is_admin(update, context) or not update.message:
        return
    args = context.args or []
    if not args or args[0].lower() != "confirm":
        await update.message.reply_text(
            "⚠️ Это полностью очистит всю таблицу рекордов.\n"
            "Для подтверждения отправь: <code>/resetlb confirm</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    storage: Storage = context.application.bot_data["storage"]
    removed = await _db(storage.admin_reset_leaderboard)
    await update.message.reply_text(f"🧹 Таблица рекордов очищена (удалено записей: <b>{removed}</b>).", parse_mode=ParseMode.HTML)


async def _relay_copy_to_target(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    from_chat_id: int,
    message_id: int,
    target_id: int,
    target_label: str,
) -> None:
    if not update.message:
        return
    try:
        await context.bot.copy_message(
            chat_id=target_id,
            from_chat_id=from_chat_id,
            message_id=message_id,
        )
        await update.message.reply_text(
            f"✅ Отправлено пользователю <b>{html.escape(target_label)}</b> (<code>{target_id}</code>).",
            parse_mode=ParseMode.HTML,
        )
    except Forbidden:
        await update.message.reply_text(
            f"❌ Не удалось отправить: пользователь <code>{target_id}</code> заблокировал бота или ещё не запускал его.",
            parse_mode=ParseMode.HTML,
        )
    except TelegramError as exc:
        await update.message.reply_text(
            f"❌ Ошибка Telegram при отправке: <code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )


async def cmd_admin_send(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: send text or any media (voice, photo, video note, sticker) from the bot."""
    if not _is_admin(update, context) or not update.message or not update.effective_chat:
        return
    args = context.args or []
    if not args:
        await update.message.reply_text(
            "<b>Отправка от лица бота:</b>\n"
            "• <code>/send 5954878430 Привет!</code> — отправить текст сразу\n"
            "• <code>/send 5954878430</code> — потом отправь голосовое, кружок, фото или текст\n"
            "• Или ответь (Reply) на голосовое/фото командой <code>/send 5954878430</code>\n"
            "• Можно указывать <code>@username</code> вместо ID",
            parse_mode=ParseMode.HTML,
        )
        return

    storage: Storage = context.application.bot_data["storage"]
    resolved = await _db(storage.resolve_user_target, args[0])
    if resolved is None:
        await update.message.reply_text(
            f"❌ Пользователь <code>{html.escape(args[0])}</code> не найден в базе. Укажи числовой <code>chat_id</code>.",
            parse_mode=ParseMode.HTML,
        )
        return
    target_id, target_label = resolved

    # Case 1: Inline text provided after `/send <target> <text...>`
    if len(args) >= 2:
        raw_full = update.message.text or ""
        parts = raw_full.split(None, 2)
        body = parts[2] if len(parts) >= 3 else " ".join(args[1:])
        context.user_data.pop("awaiting_send_target", None)
        try:
            await context.bot.send_message(chat_id=target_id, text=body)
            await update.message.reply_text(
                f"✅ Текст отправлен пользователю <b>{html.escape(target_label)}</b> (<code>{target_id}</code>).",
                parse_mode=ParseMode.HTML,
            )
        except Forbidden:
            await update.message.reply_text(
                f"❌ Не удалось отправить: пользователь <code>{target_id}</code> заблокировал бота или ещё не запускал его.",
                parse_mode=ParseMode.HTML,
            )
        except TelegramError as exc:
            await update.message.reply_text(
                f"❌ Ошибка Telegram: <code>{html.escape(str(exc))}</code>",
                parse_mode=ParseMode.HTML,
            )
        return

    # Case 2: Used as Reply to an existing voice / photo / video note / text message
    replied = update.message.reply_to_message
    if replied is not None:
        context.user_data.pop("awaiting_send_target", None)
        await _relay_copy_to_target(
            update,
            context,
            from_chat_id=update.effective_chat.id,
            message_id=replied.message_id,
            target_id=target_id,
            target_label=target_label,
        )
        return

    # Case 3: Interactive wait mode — next voice/photo/video note/sticker/text will be relayed
    context.user_data.pop("awaiting_place_name", None)
    context.user_data["awaiting_send_target"] = (target_id, target_label)
    await update.message.reply_text(
        f"🎤 Готов отправить для <b>{html.escape(target_label)}</b> (<code>{target_id}</code>).\n"
        "Отправь следующим сообщением <b>голосовое, кружок, фото, стикер или текст</b> — бот сразу перешлёт от своего имени.\n"
        "Для отмены: /cancel",
        parse_mode=ParseMode.HTML,
    )


async def cmd_admin_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Hidden admin command: cancel pending /send relay."""
    if not _is_admin(update, context) or not update.message:
        return
    had = context.user_data.pop("awaiting_send_target", None)
    context.user_data.pop("awaiting_place_name", None)
    if had:
        await update.message.reply_text("✖️ Отправка отменена.")
    else:
        await update.message.reply_text("Нет активной отправки.")


async def on_admin_media_relay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Relay admin voice/photo/video_note/sticker/audio/document when /send wait mode is active."""
    if not _is_admin(update, context) or not update.message or not update.effective_chat:
        return
    pending = context.user_data.pop("awaiting_send_target", None)
    if not pending:
        return
    target_id, target_label = pending
    await _relay_copy_to_target(
        update,
        context,
        from_chat_id=update.effective_chat.id,
        message_id=update.message.message_id,
        target_id=target_id,
        target_label=target_label,
    )


async def cmd_places(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_chat or not update.message:
        return
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    data = fetcher.data or await _ensure_data(fetcher)
    places = await _db(storage.list_places, user.chat_id)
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
    _put_bounded(bytes_cache, key, png_bytes, max_size=128)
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
    places = await _db(storage.list_places, user.chat_id)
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
    users = await _db(storage.list_active_users)
    for user in users:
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
    if _telegram_text_len(caption) > 1024:
        return False
    key = _card_cache_key(data, target_dt, queue, card_title, lang)
    if not key:
        return False
    card_cache: dict[tuple[str, str, str, str, str, str], str] = app.bot_data.setdefault("card_file_ids", {})

    async def _try_send_cached(file_id: str) -> bool:
        try:
            await app.bot.send_photo(
                chat_id=chat_id,
                photo=file_id,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
            return True
        except Forbidden:
            raise
        except TelegramError:
            card_cache.pop(key, None)
            return False

    cached_file_id = card_cache.get(key)
    if cached_file_id and await _try_send_cached(cached_file_id):
        return True

    # Serialize initial upload per card key so alert fanout uploads PNG once and reuses file_id
    upload_locks: dict[tuple[str, str, str, str, str, str], asyncio.Lock] = app.bot_data.setdefault(
        "card_upload_locks", {}
    )
    key_lock = upload_locks.get(key)
    if key_lock is None:
        key_lock = asyncio.Lock()
        _put_bounded(upload_locks, key, key_lock, max_size=128)

    async with key_lock:
        cached_file_id = card_cache.get(key)
        if cached_file_id and await _try_send_cached(cached_file_id):
            return True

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
            _put_bounded(card_cache, key, sent.photo[-1].file_id, max_size=128)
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
    places = await _db(storage.list_places, user.chat_id)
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
    _clear_place_input(context)
    storage: Storage = context.application.bot_data["storage"]
    user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
    await update.message.reply_text(
        format_settings_text(user),
        parse_mode=ParseMode.HTML,
        reply_markup=build_settings_keyboard(user),
    )


async def _answer_query_safe(query: Any, text: str | None = None) -> None:
    try:
        if text:
            await query.answer(text)
        else:
            await query.answer()
    except TelegramError:
        pass


def build_inline_message_keyboard(
    kind: str,
    lang: str,
    bot_username: str,
    *,
    queue: str | None = None,
    mode: str = "off",
    days: int = 7,
    data: dict[str, Any] | None = None,
    day_dt: datetime | None = None,
) -> InlineKeyboardMarkup:
    """Build live refresh + open-bot inline keyboard attached to shared inline messages."""
    row: list[InlineKeyboardButton] = []
    if kind == "now" and queue:
        row.append(InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"inl:now:{queue}:{lang}"))
    elif kind == "today" and queue:
        row.append(InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"inl:today:{queue}:{lang}:{mode}"))
        if data and day_dt and day_has_schedule_toggle(data, day_dt, queue):
            next_mode = "off" if mode == "on" else "on"
            toggle_lbl = t(lang, "btn_show_outages" if mode == "on" else "btn_show_light")
            row.append(InlineKeyboardButton(toggle_lbl, callback_data=f"inl:today:{queue}:{lang}:{next_mode}"))
    elif kind == "tomorrow" and queue:
        row.append(InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"inl:tomorrow:{queue}:{lang}:{mode}"))
        if data and day_dt and day_has_schedule_toggle(data, day_dt, queue):
            next_mode = "off" if mode == "on" else "on"
            toggle_lbl = t(lang, "btn_show_outages" if mode == "on" else "btn_show_light")
            row.append(InlineKeyboardButton(toggle_lbl, callback_data=f"inl:tomorrow:{queue}:{lang}:{next_mode}"))
    elif kind == "all":
        row.append(InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"inl:all:{lang}"))
    elif kind == "stats" and queue:
        period = 30 if days >= 30 else 7
        next_period = 30 if period == 7 else 7
        row.append(InlineKeyboardButton(t(lang, "btn_now_refresh"), callback_data=f"inl:stats:{queue}:{lang}:{period}"))
        row.append(
            InlineKeyboardButton(
                t(lang, "btn_stats_30d" if next_period == 30 else "btn_stats_7d"),
                callback_data=f"inl:stats:{queue}:{lang}:{next_period}",
            )
        )

    rows: list[list[InlineKeyboardButton]] = []
    if row:
        rows.append(row)
    bot_url = f"https://t.me/{bot_username.lstrip('@')}"
    rows.append([InlineKeyboardButton(t(lang, "inl_btn_open_bot"), url=bot_url)])
    return InlineKeyboardMarkup(rows)


def _parse_inline_queue(raw: str) -> str | None:
    cleaned = raw.strip().lower().replace(",", ".").replace(" ", "")
    cleaned = re.sub(r"^(?:черга|очередь|queue|ч|q)", "", cleaned)
    if re.fullmatch(r"[1-6][12]", cleaned):
        cleaned = f"{cleaned[0]}.{cleaned[1]}"
    return normalize_queue(cleaned)


async def on_inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    inline_q = update.inline_query
    if not inline_q:
        return

    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    bot_username: str = str(
        context.application.bot_data.get("bot_username")
        or getattr(context.bot, "username", None)
        or "svitlovszaporishia_bot"
    )
    tg_user = inline_q.from_user
    user = await _db(storage.get_user, tg_user.id) if tg_user else None
    lang = user.lang if user else DEFAULT_LANG
    places = await _db(storage.list_places, tg_user.id) if (tg_user and user) else []

    data = await _ensure_data(fetcher)
    if not data:
        await inline_q.answer([], cache_time=5, is_personal=True)
        return

    now_dt = datetime.now(KYIV_TZ)
    tomorrow_dt = now_dt + timedelta(days=1)
    raw_query = (inline_q.query or "").strip()
    low_query = raw_query.lower()

    target_queue: str | None = None
    target_place: UserPlace | None = None
    prefer_all = low_query in ("all", "всі", "усі", "все")
    prefer_stats = low_query in ("stats", "stat", "стат", "статистика")

    if raw_query and not prefer_all and not prefer_stats:
        parsed_q = _parse_inline_queue(raw_query)
        if parsed_q:
            target_queue = parsed_q
        else:
            for p in places:
                if low_query in p.name.lower():
                    target_place = p
                    target_queue = p.queue
                    break
            if not target_queue:
                m_q = re.search(r"([1-6])[.,\s]([12])", raw_query)
                if m_q:
                    target_queue = normalize_queue(f"{m_q.group(1)}.{m_q.group(2)}")

    if not target_queue and user and user.queue:
        target_queue = user.queue
        target_place = _find_matching_place(places, target_queue)

    results: list[InlineQueryResultArticle] = []
    seen_ids: set[str] = set()

    def _add_article(
        art_id: str,
        title: str,
        description: str,
        text: str,
        markup: InlineKeyboardMarkup,
    ) -> None:
        if art_id in seen_ids:
            return
        seen_ids.add(art_id)
        results.append(
            InlineQueryResultArticle(
                id=art_id,
                title=title,
                description=description,
                input_message_content=InputTextMessageContent(
                    message_text=text,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                ),
                reply_markup=markup,
            )
        )

    def _add_all_article() -> None:
        all_msg = format_all_queues_status(
            data,
            now_dt,
            user_queue=user.queue if user else None,
            places=places,
            lang=lang,
        )
        _add_article(
            f"all:{lang}:{now_dt.strftime('%H%M')}",
            t(lang, "inl_all_title"),
            inline_all_brief(data, now_dt, lang=lang),
            all_msg,
            build_inline_message_keyboard("all", lang, bot_username),
        )

    async def _add_stats_article(q_code: str, p_name: str | None) -> None:
        await asyncio.to_thread(fetcher.sync_pending_stats, storage)
        start_iso = (now_dt.date() - timedelta(days=6)).isoformat()
        end_iso = now_dt.date().isoformat()
        stats_rows = await _db(storage.get_daily_stats, start_iso, end_iso)
        if not stats_rows:
            return
        stats_msg = format_weekly_stats(
            stats_rows,
            q_code,
            now_dt,
            lang=lang,
            place_name=p_name,
            places=places,
            view="summary",
            days=7,
        )
        _add_article(
            f"stats:{q_code}:{lang}",
            t(lang, "inl_stats_title", q=format_queue(q_code)),
            t(lang, "inl_stats_desc"),
            stats_msg,
            build_inline_message_keyboard("stats", lang, bot_username, queue=q_code, days=7),
        )

    if prefer_all:
        _add_all_article()

    if prefer_stats and target_queue:
        await _add_stats_article(target_queue, target_place.name if target_place else None)

    if target_queue:
        q_lbl = format_queue(target_queue)
        p_name = target_place.name if target_place else None
        today_base = t(lang, "today_title")
        tom_base = t(lang, "tomorrow_title")
        today_full = f"{html.escape(p_name)} · {today_base}" if p_name else today_base
        tom_full = f"{html.escape(p_name)} · {tom_base}" if p_name else tom_base

        now_title = (
            t(lang, "inl_place_now_title", name=p_name, q=q_lbl)
            if p_name
            else t(lang, "inl_now_title", q=q_lbl)
        )
        now_msg = format_now_status(
            data,
            now_dt,
            target_queue,
            lang=lang,
            place_name=p_name,
            tone=effective_tone_for_chat(user.chat_id, user.tone) if user else DEFAULT_TONE,
        )
        _add_article(
            f"now:{target_queue}:{lang}",
            now_title,
            inline_now_brief(data, now_dt, target_queue, lang=lang),
            now_msg,
            build_inline_message_keyboard("now", lang, bot_username, queue=target_queue),
        )

        today_msg = format_day_schedule(data, now_dt, target_queue, today_full, lang=lang, mode="off")
        _add_article(
            f"today:{target_queue}:{lang}",
            t(lang, "inl_today_title", date=now_dt.strftime("%d.%m"), q=q_lbl),
            inline_day_brief(data, now_dt, target_queue, lang=lang),
            today_msg,
            build_inline_message_keyboard(
                "today", lang, bot_username, queue=target_queue, mode="off", data=data, day_dt=now_dt
            ),
        )

        tom_msg = format_day_schedule(data, tomorrow_dt, target_queue, tom_full, lang=lang, mode="off")
        _add_article(
            f"tomorrow:{target_queue}:{lang}",
            t(lang, "inl_tomorrow_title", date=tomorrow_dt.strftime("%d.%m"), q=q_lbl),
            inline_day_brief(data, tomorrow_dt, target_queue, lang=lang),
            tom_msg,
            build_inline_message_keyboard(
                "tomorrow", lang, bot_username, queue=target_queue, mode="off", data=data, day_dt=tomorrow_dt
            ),
        )

        if not prefer_stats:
            await _add_stats_article(target_queue, p_name)

    if not prefer_all:
        _add_all_article()

    # On empty query, also offer quick live status cards for user's other saved places
    if not raw_query and places:
        for p in places[:5]:
            if target_place and p.id == target_place.id:
                continue
            p_msg = format_now_status(
                data,
                now_dt,
                p.queue,
                lang=lang,
                place_name=p.name,
                tone=effective_tone_for_chat(user.chat_id, user.tone) if user else DEFAULT_TONE,
            )
            _add_article(
                f"place:{p.id}:{p.queue}:{lang}",
                t(lang, "inl_place_now_title", name=p.name, q=format_queue(p.queue)),
                inline_now_brief(data, now_dt, p.queue, lang=lang),
                p_msg,
                build_inline_message_keyboard("now", lang, bot_username, queue=p.queue),
            )

    button = (
        InlineQueryResultsButton(text=t(lang, "inl_pick_queue_btn"), start_parameter="inline")
        if not (user and user.queue)
        else None
    )
    try:
        await inline_q.answer(results[:15], cache_time=15, is_personal=True, button=button)
    except TelegramError as exc:
        logger.warning("Failed to answer inline query: %s", exc)


async def _handle_inline_callback(
    query: Any,
    payload: str,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Refresh or toggle a message shared via Telegram inline mode (uses inline_message_id)."""
    _spawn_bg(context.application, _answer_query_safe(query), name="answer_inl_cb")
    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    bot_username: str = str(
        context.application.bot_data.get("bot_username")
        or getattr(context.bot, "username", None)
        or "svitlovszaporishia_bot"
    )
    data = await _ensure_data(fetcher)
    if not data:
        return

    parts = payload.split(":")
    if not parts:
        return
    kind = parts[0]
    now_dt = datetime.now(KYIV_TZ)

    if kind == "all":
        lang = parts[1] if len(parts) >= 2 and parts[1] in SUPPORTED_LANGS else DEFAULT_LANG
        msg = format_all_queues_status(data, now_dt, lang=lang)
        markup = build_inline_message_keyboard("all", lang, bot_username)
        await _edit_text_safe(query, msg, reply_markup=markup)
        return

    if len(parts) < 3:
        return
    normalized_q = normalize_queue(parts[1])
    lang = parts[2] if parts[2] in SUPPORTED_LANGS else DEFAULT_LANG
    if not normalized_q:
        return

    if kind == "now":
        msg = format_now_status(data, now_dt, normalized_q, lang=lang)
        markup = build_inline_message_keyboard("now", lang, bot_username, queue=normalized_q)
        await _edit_text_safe(query, msg, reply_markup=markup)
        return

    if kind in ("today", "tomorrow"):
        mode = parts[3] if len(parts) >= 4 and parts[3] in ("on", "off") else "off"
        target_dt = now_dt if kind == "today" else now_dt + timedelta(days=1)
        title = t(lang, "today_title" if kind == "today" else "tomorrow_title")
        msg = format_day_schedule(data, target_dt, normalized_q, title, lang=lang, mode=mode)
        markup = build_inline_message_keyboard(
            kind, lang, bot_username, queue=normalized_q, mode=mode, data=data, day_dt=target_dt
        )
        await _edit_text_safe(query, msg, reply_markup=markup)
        return

    if kind == "stats":
        period_days = 30 if (len(parts) >= 4 and parts[3] == "30") else 7
        await asyncio.to_thread(fetcher.sync_pending_stats, storage)
        start_iso = (now_dt.date() - timedelta(days=period_days - 1)).isoformat()
        end_iso = now_dt.date().isoformat()
        stats_rows = await _db(storage.get_daily_stats, start_iso, end_iso)
        msg = format_weekly_stats(stats_rows, normalized_q, now_dt, lang=lang, view="summary", days=period_days)
        markup = build_inline_message_keyboard("stats", lang, bot_username, queue=normalized_q, days=period_days)
        await _edit_text_safe(query, msg, reply_markup=markup)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return

    action, _, payload = query.data.partition(":")
    if action == "inl":
        await _handle_inline_callback(query, payload, context)
        return

    if not query.message:
        return

    storage: Storage = context.application.bot_data["storage"]
    fetcher: ScheduleFetcher = context.application.bot_data["fetcher"]
    chat_id = query.message.chat.id
    username = _tg_username(update)

    if action == "place" and payload == "add":
        user = await _db(storage.ensure_user, chat_id, username=username)
        places = await _db(storage.list_places, chat_id)
        if len(places) >= 8:
            await query.answer(t(user.lang, "place_limit_reached"), show_alert=True)
            return
        _spawn_bg(context.application, _answer_query_safe(query), name="answer_cb")
        context.user_data["awaiting_place_name"] = True
        await _edit_text_safe(
            query,
            t(user.lang, "place_ask_name"),
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(t(user.lang, "btn_cancel"), callback_data="place:cancel")]]
            ),
        )
        return

    if action == "tone":
        if payload not in SUPPORTED_TONES:
            _spawn_bg(context.application, _answer_query_safe(query), name="answer_cb")
            return
        prev = await _db(storage.ensure_user, chat_id, username=username)
        if prev.tone == payload:
            _spawn_bg(context.application, _answer_query_safe(query), name="answer_cb")
            return
        user = await _db(storage.set_tone, chat_id, payload)
        _spawn_bg(
            context.application,
            _answer_query_safe(query, t(user.lang, f"tone_updated_{user.tone}")),
            name="answer_tone_cb",
        )
        await _edit_text_safe(
            query,
            format_settings_text(user),
            reply_markup=build_settings_keyboard(user),
        )
        return

    # Acknowledge callback concurrently so message edits are not delayed by an extra round-trip.
    _spawn_bg(context.application, _answer_query_safe(query), name="answer_cb")

    if action == "q":
        normalized = normalize_queue(payload)
        if not normalized:
            return
        user = await _db(storage.set_queue, chat_id, normalized, username=username)
        data = await _ensure_data(fetcher)
        await _db(seed_user_snapshots, storage, data, chat_id, normalized, datetime.now(KYIV_TZ))
        if user.show_schedule_card:
            _spawn_bg(context.application, _prewarm_cards_for_user(context.application, user), name="prewarm_user")
        extra = ""
        if data:
            extra = "\n\n" + format_now_status(
                data,
                datetime.now(KYIV_TZ),
                normalized,
                lang=user.lang,
                tone=effective_tone_for_chat(user.chat_id, user.tone),
            )
        await _edit_text_safe(
            query,
            t(user.lang, "queue_selected", q=format_queue(normalized), mins=user.lead_minutes) + extra,
        )
        return

    if action == "lead":
        try:
            minutes = int(payload)
        except ValueError:
            return
        if minutes not in LEAD_OPTIONS:
            return
        prev = await _db(storage.ensure_user, chat_id, username=username)
        if prev.lead_minutes == minutes:
            return
        user = await _db(storage.set_lead_minutes, chat_id, minutes)
        await _edit_text_safe(
            query,
            format_settings_text(user),
            reply_markup=build_settings_keyboard(user),
        )
        return

    if action == "lang":
        if payload not in SUPPORTED_LANGS:
            return
        prev = await _db(storage.ensure_user, chat_id, username=username)
        if prev.lang == payload:
            return
        user = await _db(storage.set_lang, chat_id, payload)
        await _edit_text_safe(
            query,
            format_settings_text(user),
            reply_markup=build_settings_keyboard(user),
        )
        await context.bot.send_message(
            chat_id=chat_id,
            text=t(user.lang, "lang_updated"),
            reply_markup=build_main_keyboard(user.lang),
        )
        return

    if action == "toggle":
        if payload not in ("notify_on_restore", "notify_on_change", "paused", "show_schedule_card"):
            return
        await _db(storage.ensure_user, chat_id, username=username)
        user = await _db(storage.toggle_field, chat_id, payload)
        await _edit_text_safe(
            query,
            format_settings_text(user),
            reply_markup=build_settings_keyboard(user),
        )
        if payload == "show_schedule_card" and user.show_schedule_card:
            _spawn_bg(context.application, _prewarm_cards_for_user(context.application, user), name="prewarm_user")
        return

    if action == "action" and payload == "choose_queue":
        user = await _db(storage.ensure_user, chat_id, username=username)
        await _edit_text_safe(
            query,
            t(user.lang, "choose_queue"),
            parse_mode=None,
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
        user = await _db(storage.ensure_user, chat_id, username=username)
        data = await _ensure_data(fetcher)
        if not data:
            return
        places = await _db(storage.list_places, chat_id)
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
        is_photo_msg = bool(getattr(query.message, "photo", None))
        if is_photo_msg:
            if _telegram_text_len(msg) > 1024:
                # Never call edit_message_text on a photo message; send a fresh text message instead.
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
                return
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
                        if any(m in str(exc).lower() for m in _BENIGN_EDIT_ERRORS):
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
                            _put_bounded(card_cache, key, edited.photo[-1].file_id, max_size=128)
                        return
                    except BadRequest as exc:
                        if any(m in str(exc).lower() for m in _BENIGN_EDIT_ERRORS):
                            return
            await _edit_caption_safe(query, msg, reply_markup=markup)
        else:
            await _edit_text_safe(query, msg, reply_markup=markup)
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
        user = await _db(storage.ensure_user, chat_id, username=username)
        data = await _ensure_data(fetcher)
        if not data:
            return
        now_dt = datetime.now(KYIV_TZ)
        places = await _db(storage.list_places, chat_id)
        matched = _find_matching_place(places, normalized_q, place_id or None)
        if subaction == "refresh":
            msg = format_now_status(
                data,
                now_dt,
                normalized_q,
                lang=user.lang,
                place_name=matched.name if matched else None,
                tone=effective_tone_for_chat(user.chat_id, user.tone),
            )
            await _edit_text_safe(
                query,
                msg,
                reply_markup=build_now_keyboard(
                    normalized_q,
                    lang=user.lang,
                    places=places,
                    active_place_id=matched.id if matched else None,
                    user_queue=user.queue,
                ),
            )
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
            await _edit_text_safe(query, msg, reply_markup=markup)
        return

    if action == "all" and payload == "refresh":
        user = await _db(storage.ensure_user, chat_id, username=username)
        data = await _ensure_data(fetcher)
        if not data:
            return
        places = await _db(storage.list_places, chat_id)
        msg = format_all_queues_status(
            data,
            datetime.now(KYIV_TZ),
            user_queue=user.queue,
            places=places,
            lang=user.lang,
        )
        await _edit_text_safe(query, msg, reply_markup=build_all_keyboard(user.lang, user_queue=user.queue))
        return

    if action == "game" and payload == "refresh":
        user = await _db(storage.ensure_user, chat_id, username=username)
        config: Config = context.application.bot_data["config"]
        msg = await _db(format_game_hub_text, storage, chat_id, user.lang, config.webapp_url)
        await _edit_text_safe(query, msg, reply_markup=build_game_keyboard(config.webapp_url, lang=user.lang))
        return

    if action == "stats":
        parts = payload.split(":")
        if len(parts) < 2:
            return
        view, cb_queue = parts[0], parts[1]
        place_id = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
        period_days = 30 if (len(parts) >= 4 and parts[3] == "30") else 7
        if view not in ("summary", "ranking"):
            return
        user = await _db(storage.ensure_user, chat_id, username=username)
        await _ensure_data(fetcher)
        await asyncio.to_thread(fetcher.sync_pending_stats, storage)
        normalized_q = normalize_queue(cb_queue) or user.queue
        effective_view = view if (view == "ranking" or normalized_q) else "ranking"
        now_dt = datetime.now(KYIV_TZ)
        start_iso = (now_dt.date() - timedelta(days=period_days - 1)).isoformat()
        end_iso = now_dt.date().isoformat()
        stats = await _db(storage.get_daily_stats, start_iso, end_iso)
        places = await _db(storage.list_places, chat_id)
        matched = _find_matching_place(places, normalized_q, place_id or None) if normalized_q else None
        place_name = matched.name if matched else None
        msg = format_weekly_stats(
            stats,
            normalized_q,
            now_dt,
            lang=user.lang,
            place_name=place_name,
            places=places,
            view=effective_view,
            days=period_days,
        )
        markup = build_stats_keyboard(
            normalized_q,
            effective_view,
            lang=user.lang,
            places=places,
            active_place_id=matched.id if matched else None,
            user_queue=user.queue,
            days=period_days,
        )
        is_photo_msg = bool(getattr(query.message, "photo", None))
        if is_photo_msg:
            if _telegram_text_len(msg) > 1024 or not stats:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=msg,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
                return
            today_iso = now_dt.astimezone(KYIV_TZ).date().isoformat()
            key = _stats_card_cache_key(
                stats, normalized_q, effective_view, place_name, places, user.lang, today_iso, days=period_days
            )
            card_cache: dict[tuple[str, str, str, str, str, str, int], str] = context.application.bot_data.setdefault(
                "stats_card_file_ids", {}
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
                    if any(m in str(exc).lower() for m in _BENIGN_EDIT_ERRORS):
                        return
                    if key:
                        card_cache.pop(key, None)
                except TelegramError:
                    if key:
                        card_cache.pop(key, None)

            rendered = await _get_or_render_stats_card_bytes(
                context.application,
                stats,
                normalized_q,
                now_dt,
                effective_view,
                place_name,
                places,
                user.lang,
                days=period_days,
            )
            if rendered:
                try:
                    edited = await query.edit_message_media(
                        media=InputMediaPhoto(media=rendered[1], caption=msg, parse_mode=ParseMode.HTML),
                        reply_markup=markup,
                    )
                    if key and getattr(edited, "photo", None):
                        _put_bounded(card_cache, key, edited.photo[-1].file_id, max_size=64)
                    return
                except BadRequest as exc:
                    if any(m in str(exc).lower() for m in _BENIGN_EDIT_ERRORS):
                        return
            await _edit_caption_safe(query, msg, reply_markup=markup)
        else:
            if user.show_schedule_card and stats:
                sent = await _send_stats_card_photo_to_chat(
                    context.application,
                    chat_id,
                    stats,
                    normalized_q,
                    now_dt,
                    effective_view,
                    place_name,
                    places,
                    user.lang,
                    msg,
                    reply_markup=markup,
                    days=period_days,
                )
                if sent:
                    return
            await _edit_text_safe(query, msg, reply_markup=markup)
        return

    if action == "place":
        user = await _db(storage.ensure_user, chat_id, username=username)
        subaction, _, sub_id = payload.partition(":")
        if subaction == "settings":
            await _edit_text_safe(
                query,
                format_settings_text(user),
                reply_markup=build_settings_keyboard(user),
            )
            return
        if subaction == "cancel":
            context.user_data.pop("awaiting_place_name", None)
            context.user_data.pop("pending_place_name", None)
        elif subaction == "del" and sub_id.isdigit():
            await _db(storage.delete_place, chat_id, int(sub_id))
        elif subaction == "now" and sub_id.isdigit():
            place = await _db(storage.get_place, chat_id, int(sub_id))
            if place:
                data = await _ensure_data(fetcher)
                if not data:
                    return
                places = await _db(storage.list_places, chat_id)
                msg = format_now_status(
                    data,
                    datetime.now(KYIV_TZ),
                    place.queue,
                    lang=user.lang,
                    place_name=place.name,
                    tone=effective_tone_for_chat(user.chat_id, user.tone),
                )
                await _edit_text_safe(
                    query,
                    msg,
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
        places = await _db(storage.list_places, chat_id)
        msg = format_places_overview(
            data,
            datetime.now(KYIV_TZ),
            places,
            user_queue=user.queue,
            lang=user.lang,
        )
        await _edit_text_safe(query, msg, reply_markup=build_places_keyboard(places, lang=user.lang))
        return

    if action == "place_q":
        normalized_q = normalize_queue(payload)
        pending_name = context.user_data.pop("pending_place_name", None)
        user = await _db(storage.ensure_user, chat_id, username=username)
        existing_places = await _db(storage.list_places, chat_id)
        if not normalized_q or not pending_name or len(existing_places) >= 8:
            data = fetcher.data
            await _edit_text_safe(
                query,
                format_places_overview(
                    data, datetime.now(KYIV_TZ), existing_places, user_queue=user.queue, lang=user.lang
                ),
                reply_markup=build_places_keyboard(existing_places, lang=user.lang),
            )
            return
        new_place = await _db(storage.add_place, chat_id, str(pending_name), normalized_q)
        data = fetcher.data or await _ensure_data(fetcher)
        if not user.queue:
            user = await _db(storage.set_queue, chat_id, normalized_q, username=username)
            await _db(seed_user_snapshots, storage, data, chat_id, normalized_q, datetime.now(KYIV_TZ))
        places = await _db(storage.list_places, chat_id)
        banner = t(user.lang, "place_added", name=html.escape(new_place.name), q=format_queue(normalized_q))
        overview = format_places_overview(data, datetime.now(KYIV_TZ), places, user_queue=user.queue, lang=user.lang)
        await _edit_text_safe(
            query,
            f"{banner}\n\n{overview}",
            reply_markup=build_places_keyboard(places, lang=user.lang),
        )


async def on_text_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    if text in NOW_BUTTON_LABELS:
        _clear_place_input(context)
        await cmd_now(update, context)
    elif text in TODAY_BUTTON_LABELS:
        _clear_place_input(context)
        await cmd_today(update, context)
    elif text in TOMORROW_BUTTON_LABELS:
        _clear_place_input(context)
        await cmd_tomorrow(update, context)
    elif text in SETTINGS_BUTTON_LABELS:
        _clear_place_input(context)
        await cmd_settings(update, context)
    elif _is_admin(update, context) and context.user_data.get("awaiting_send_target") and update.effective_chat:
        target_id, target_label = context.user_data.pop("awaiting_send_target")
        await _relay_copy_to_target(
            update,
            context,
            from_chat_id=update.effective_chat.id,
            message_id=update.message.message_id,
            target_id=target_id,
            target_label=target_label,
        )
    elif context.user_data.pop("awaiting_place_name", False) and update.effective_chat:
        storage: Storage = context.application.bot_data["storage"]
        user = await _db(storage.ensure_user, update.effective_chat.id, username=_tg_username(update))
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


def _collect_pending_alerts(
    storage: Storage,
    data: dict,
    now: datetime,
) -> list[tuple[UserConfig, PendingAlert]]:
    pending: list[tuple[UserConfig, PendingAlert]] = []
    for user in storage.list_active_users():
        for alert in evaluate_user_alerts(user, data, now, storage):
            pending.append((user, alert))
    return pending


async def _run_alert_pass(app: Application) -> None:
    lock: asyncio.Lock = app.bot_data.setdefault("alert_lock", asyncio.Lock())
    async with lock:
        fetcher: ScheduleFetcher = app.bot_data["fetcher"]
        storage: Storage = app.bot_data["storage"]
        data = fetcher.data
        if data is None:
            return
        now = datetime.now(KYIV_TZ)
        pending = await asyncio.to_thread(_collect_pending_alerts, storage, data, now)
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
    last_cleanup = time.monotonic()
    while True:
        try:
            prev_version = fetcher.content_version
            new_data = await fetcher.refresh()
            await asyncio.to_thread(fetcher.sync_pending_stats, storage)
            if new_data is not None and fetcher.content_version != prev_version:
                await _run_alert_pass(app)
                _spawn_bg(app, _prewarm_active_cards(app), name="prewarm_active")
            now_mono = time.monotonic()
            if (now_mono - last_cleanup) >= 3600.0:
                now_kyiv = datetime.now(KYIV_TZ)
                cutoff = int((now_kyiv - timedelta(days=3)).timestamp())
                stats_cutoff_iso = (now_kyiv.date() - timedelta(days=45)).isoformat()
                await asyncio.to_thread(storage.cleanup_old_notifications, cutoff)
                await asyncio.to_thread(storage.cleanup_old_daily_stats, stats_cutoff_iso)
                last_cleanup = now_mono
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
        places = await asyncio.to_thread(storage.list_places, user.chat_id)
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
                await asyncio.to_thread(storage.toggle_field, user.chat_id, "paused")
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
            await asyncio.to_thread(storage.toggle_field, user.chat_id, "paused")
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


async def _on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    err = context.error
    if isinstance(err, Forbidden):
        logger.info("Ignoring Forbidden error (bot blocked by user): %s", err)
        return
    if isinstance(err, (NetworkError, TimedOut)):
        logger.warning("Transient Telegram network error: %s", err)
        return
    logger.exception("Unhandled exception while handling update %s", update, exc_info=err)


async def _register_bot_commands(app: Application) -> None:
    commands_by_lang: dict[str | None, list[tuple[str, str]]] = {
        None: [
            ("now", "Статус світла зараз"),
            ("today", "Графік на сьогодні"),
            ("tomorrow", "Графік на завтра"),
            ("all", "Стан усіх 12 черг зараз"),
            ("stats", "Статистика за 7 / 30 днів"),
            ("game", "Міні-гра: Захист ГЕС від шахедів"),
            ("places", "Мої місця (Дім, Друзі…)"),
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
            ("stats", "Статистика за 7 / 30 днів"),
            ("game", "Міні-гра: Захист ГЕС від шахедів"),
            ("places", "Мої місця (Дім, Друзі…)"),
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
            ("stats", "Статистика за 7 / 30 дней"),
            ("game", "Мини-игра: Защита ГЭС от шахедов"),
            ("places", "Мои места (Дом, Друзья…)"),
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
            ("stats", "7-day & monthly statistics"),
            ("game", "Mini-game: Defend Power Plants"),
            ("places", "My places (Home, Friends…)"),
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
    storage: Storage = app.bot_data["storage"]
    await _register_bot_commands(app)
    try:
        me = await app.bot.get_me()
        if me.username:
            app.bot_data["bot_username"] = me.username
    except TelegramError as exc:
        logger.warning("Failed to fetch bot username: %s", exc)
    await fetcher.refresh()
    await asyncio.to_thread(fetcher.sync_pending_stats, storage)
    if config.web_port > 0:
        try:
            web_srv = GameWebServer(storage, config.bot_token, port=config.web_port)
            web_srv.start()
            app.bot_data["game_server"] = web_srv
        except OSError as exc:
            logger.warning("Could not start Mini App web server on port %d: %s", config.web_port, exc)
    _spawn_bg(app, _prewarm_active_cards(app), name="prewarm_cards")
    app.bot_data["tasks"] = [
        asyncio.create_task(_fetch_loop(app, config), name="fetch_loop"),
        asyncio.create_task(_alert_loop(app, config), name="alert_loop"),
    ]
    logger.info(
        "Background tasks started (fetch=%ss, alert=%ss)",
        config.fetch_interval_seconds,
        config.alert_tick_seconds,
    )


async def post_shutdown(app: Application) -> None:
    all_tasks = list(app.bot_data.get("tasks", [])) + list(app.bot_data.get("bg_tasks", set()))
    for task in all_tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    game_srv: GameWebServer | None = app.bot_data.get("game_server")
    if game_srv is not None:
        game_srv.stop()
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
        checkenergy_url=config.checkenergy_url,
    )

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
    app.bot_data["alert_lock"] = asyncio.Lock()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CommandHandler("now", cmd_now))
    app.add_handler(CommandHandler("today", cmd_today))
    app.add_handler(CommandHandler("tomorrow", cmd_tomorrow))
    app.add_handler(CommandHandler("all", cmd_all))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("game", cmd_game))
    app.add_handler(CommandHandler("scores", cmd_admin_scores))
    app.add_handler(CommandHandler("setscore", cmd_admin_setscore))
    app.add_handler(CommandHandler("delscore", cmd_admin_delscore))
    app.add_handler(CommandHandler("resetlb", cmd_admin_resetlb))
    app.add_handler(CommandHandler("send", cmd_admin_send))
    app.add_handler(CommandHandler("cancel", cmd_admin_cancel))
    app.add_handler(CommandHandler("places", cmd_places))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(InlineQueryHandler(on_inline_query))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text_button))
    app.add_handler(MessageHandler(~filters.COMMAND & ~filters.TEXT, on_admin_media_relay))
    app.add_error_handler(_on_error)
    return app


def main() -> None:
    config = load_config()
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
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
