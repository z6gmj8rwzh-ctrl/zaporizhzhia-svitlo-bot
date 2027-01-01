"""Render sleek PNG schedule cards for sharing in Telegram."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from config import KYIV_TZ
from i18n import DEFAULT_LANG, t
from schedule import (
    QUEUES,
    _format_interval_range,
    _format_update_time,
    extract_day_slots,
    format_duration,
    format_hours_total,
    format_queue,
    merge_slots,
)

_ASSETS_FONT = Path(__file__).resolve().parent / "assets" / "fonts" / "Inter-Regular.ttf"
_FALLBACK_FONTS = (
    _ASSETS_FONT,
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
)


@lru_cache(maxsize=48)
def _load_font(size: int, weight: int = 400) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FALLBACK_FONTS:
        if path.is_file():
            try:
                font = ImageFont.truetype(str(path), size=size)
                if weight != 400 and hasattr(font, "set_variation_by_axes"):
                    try:
                        # Inter variable font axes: [Optical size, Weight]
                        font.set_variation_by_axes([max(14, min(32, size)), weight])
                    except OSError:
                        pass
                return font
            except OSError:
                continue
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])


def _truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> str:
    if _text_size(draw, text, font)[0] <= max_width:
        return text
    ellipsis = "…"
    trimmed = text
    while trimmed and _text_size(draw, trimmed + ellipsis, font)[0] > max_width:
        trimmed = trimmed[:-1]
    return (trimmed.rstrip() + ellipsis) if trimmed else ellipsis


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    f = max(0.0, min(1.0, factor))
    return (
        int(c1[0] + (c2[0] - c1[0]) * f),
        int(c1[1] + (c2[1] - c1[1]) * f),
        int(c1[2] + (c2[2] - c1[2]) * f),
    )


def _rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    """Create a smooth 2x-supersampled rounded rectangle alpha mask."""
    scale = 2
    mask = Image.new("L", (w * scale, h * scale), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle(
        [0, 0, w * scale - 1, h * scale - 1],
        radius=radius * scale,
        fill=255,
    )
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def _vertical_gradient(w: int, h: int, top_rgb: tuple[int, int, int], bot_rgb: tuple[int, int, int]) -> Image.Image:
    strip = Image.new("RGB", (1, max(1, h)))
    px = strip.load()
    denom = max(1, h - 1)
    for y in range(h):
        px[0, y] = _lerp_rgb(top_rgb, bot_rgb, y / denom)
    return strip.resize((w, h), Image.Resampling.NEAREST)


def _build_ambient_surface(
    w: int,
    h: int,
    base_top: tuple[int, int, int],
    base_bot: tuple[int, int, int],
    glow_rgb: tuple[int, int, int],
    glow_center: tuple[float, float] = (0.86, 0.08),
    glow_strength: float = 0.24,
) -> Image.Image:
    """Fast smooth gradient + subtle top-corner ambient glow via upscaled low-res grid."""
    gw, gh = 64, max(32, int(64 * h / max(1, w)))
    grid = Image.new("RGB", (gw, gh))
    px = grid.load()
    cx, cy = glow_center
    for y in range(gh):
        ny = y / max(1, gh - 1)
        row_base = _lerp_rgb(base_top, base_bot, ny)
        for x in range(gw):
            nx = x / max(1, gw - 1)
            dx = (nx - cx) * 1.15
            dy = (ny - cy) * 1.45
            dist = math.sqrt(dx * dx + dy * dy)
            glow = max(0.0, 1.0 - dist / 0.95)
            glow = (glow * glow) * glow_strength
            px[x, y] = _lerp_rgb(row_base, glow_rgb, glow)
    return grid.resize((w, h), Image.Resampling.BILINEAR)


def _paste_aa_rounded_rect(
    img: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    fill_img: Image.Image | tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
    outline_width: int = 1,
) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    mask = _rounded_mask(w, h, radius)
    if isinstance(fill_img, tuple):
        src = Image.new("RGB", (w, h), fill_img)
    else:
        src = fill_img.resize((w, h), Image.Resampling.BILINEAR) if fill_img.size != (w, h) else fill_img
    img.paste(src, (x0, y0), mask)
    if outline is not None and outline_width > 0:
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=radius, outline=outline, width=outline_width)


def _draw_aa_circle(img: Image.Image, cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
    scale = 2
    d = radius * 2
    mask = Image.new("L", (d * scale, d * scale), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, d * scale - 1, d * scale - 1], fill=255)
    mask = mask.resize((d, d), Image.Resampling.LANCZOS)
    img.paste(color, (cx - radius, cy - radius), mask)


def render_schedule_card_png(
    data: dict[str, Any],
    day_dt: datetime,
    queue: str,
    title: str,
    lang: str = DEFAULT_LANG,
) -> bytes | None:
    """Render a crisp modern PNG schedule card for day_dt & queue, or None if unavailable."""
    local_day = day_dt.astimezone(KYIV_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    day_ts = str(int(local_day.timestamp()))
    availability = data.get("availability", {}).get(day_ts)
    if availability == "unpublished":
        return None

    slots = extract_day_slots(data, day_ts, queue)
    if not slots:
        return None

    intervals = merge_slots(slots, collapse_outage_types=False)
    outages = [iv for iv in intervals if iv.state in ("off", "maybe")]
    has_maybe = any(iv.state == "maybe" for iv in outages)
    total_off_min = sum(iv.duration_minutes for iv in outages)
    total_on_min = max(0, 24 * 60 - total_off_min)

    width = 880
    outer_pad = 20
    inner_pad = 32
    card_x0, card_y0 = outer_pad, outer_pad
    card_x1 = width - outer_pad
    inner_x0 = card_x0 + inner_pad
    inner_x1 = card_x1 - inner_pad
    inner_w = inner_x1 - inner_x0

    # Dynamic vertical sizing
    header_h = 92
    timeline_panel_h = 128
    row_h = 58
    row_gap = 12
    cols = 2 if len(outages) > 3 else 1
    outage_rows = (len(outages) + cols - 1) // cols if outages else 1
    outages_block_h = outage_rows * row_h + max(0, outage_rows - 1) * row_gap if outages else 64
    footer_h = 56

    card_h = 28 + header_h + 6 + timeline_panel_h + 20 + outages_block_h + 22 + footer_h + 28
    height = card_y0 + card_h + outer_pad
    card_y1 = card_y0 + card_h

    # Outer canvas with subtle deep slate gradient
    img = _vertical_gradient(width, height, (7, 11, 20), (11, 17, 30))

    # Main elevated card surface with ambient top-right glow
    glow_color = (16, 185, 129) if not outages else (59, 130, 246)
    card_surface = _build_ambient_surface(
        card_x1 - card_x0,
        card_h,
        base_top=(18, 27, 46),
        base_bot=(13, 20, 36),
        glow_rgb=glow_color,
        glow_center=(0.88, 0.06),
        glow_strength=0.22,
    )
    _paste_aa_rounded_rect(
        img,
        (card_x0, card_y0, card_x1, card_y1),
        radius=26,
        fill_img=card_surface,
        outline=(37, 53, 84),
        outline_width=2,
    )

    draw = ImageDraw.Draw(img)

    # Fonts
    f_title = _load_font(31, weight=700)
    f_sub = _load_font(16, weight=500)
    f_badge = _load_font(19, weight=700)
    f_panel_label = _load_font(14, weight=600)
    f_legend = _load_font(14, weight=500)
    f_tick = _load_font(14, weight=600)
    f_item = _load_font(22 if cols == 1 else 20, weight=700)
    f_dur = _load_font(15, weight=600)
    f_stat_lbl = _load_font(15, weight=500)
    f_stat_val = _load_font(16, weight=700)
    f_foot = _load_font(14, weight=500)

    # --- HEADER ---
    header_y = card_y0 + 28
    q_badge_text = t(lang, "card_queue_badge", q=format_queue(queue))
    qw, _ = _text_size(draw, q_badge_text, f_badge)
    badge_w = qw + 34
    badge_h = 44
    badge_x0 = inner_x1 - badge_w
    badge_y0 = header_y + 4

    badge_top = (16, 185, 129) if not outages else (59, 130, 246)
    badge_bot = (5, 150, 105) if not outages else (37, 99, 235)
    badge_outline = (110, 231, 183) if not outages else (96, 165, 250)
    badge_grad = _vertical_gradient(badge_w, badge_h, badge_top, badge_bot)
    _paste_aa_rounded_rect(
        img,
        (badge_x0, badge_y0, inner_x1, badge_y0 + badge_h),
        radius=14,
        fill_img=badge_grad,
        outline=badge_outline,
        outline_width=1,
    )
    draw = ImageDraw.Draw(img)
    draw.text(
        (badge_x0 + badge_w / 2, badge_y0 + badge_h / 2),
        q_badge_text,
        font=f_badge,
        fill="#FFFFFF",
        anchor="mm",
    )

    max_title_w = badge_x0 - inner_x0 - 20
    clean_title = _truncate_text(draw, title, f_title, max_title_w)
    draw.text((inner_x0, header_y + 20), clean_title, font=f_title, fill="#F8FAFC", anchor="lm")

    weekdays = t(lang, "card_weekdays").split(",")
    wd = weekdays[local_day.weekday()] if len(weekdays) == 7 else ""
    date_part = f"{local_day.strftime('%d.%m.%Y')} ({wd})" if wd else local_day.strftime("%d.%m.%Y")
    provider_part = t(lang, "card_provider_short")
    subtitle = _truncate_text(draw, f"{date_part}  •  {provider_part}", f_sub, max_title_w + 10)
    draw.text((inner_x0, header_y + 58), subtitle, font=f_sub, fill="#94A3B8", anchor="lm")

    # --- 24-HOUR TIMELINE PANEL ---
    panel_y0 = header_y + header_h + 6
    panel_y1 = panel_y0 + timeline_panel_h
    _paste_aa_rounded_rect(
        img,
        (inner_x0, panel_y0, inner_x1, panel_y1),
        radius=18,
        fill_img=(11, 18, 33),
        outline=(30, 45, 72),
        outline_width=1,
    )
    draw = ImageDraw.Draw(img)

    p_pad_x = 22
    bar_x0 = inner_x0 + p_pad_x
    bar_x1 = inner_x1 - p_pad_x
    bar_w = bar_x1 - bar_x0

    # Top row inside panel: label left, legend right
    meta_y = panel_y0 + 23
    draw.text((bar_x0, meta_y), t(lang, "card_timeline_label"), font=f_panel_label, fill="#94A3B8", anchor="lm")

    legend_items = [
        ((34, 197, 94), t(lang, "card_legend_on")),
        ((244, 63, 94), t(lang, "card_legend_off")),
    ]
    if has_maybe:
        legend_items.append(((245, 158, 11), t(lang, "card_legend_maybe")))

    # Measure total legend width to right-align cleanly
    leg_gap = 20
    dot_r = 5
    dot_text_gap = 8
    total_leg_w = 0
    leg_widths: list[int] = []
    for _, l_label in legend_items:
        lw = _text_size(draw, l_label, f_legend)[0]
        item_w = dot_r * 2 + dot_text_gap + lw
        leg_widths.append(item_w)
        total_leg_w += item_w
    total_leg_w += leg_gap * max(0, len(legend_items) - 1)

    cur_lx = bar_x1 - total_leg_w
    for (l_color, l_label), item_w in zip(legend_items, leg_widths):
        _draw_aa_circle(img, int(cur_lx + dot_r), meta_y, dot_r, l_color)
        draw = ImageDraw.Draw(img)
        draw.text((cur_lx + dot_r * 2 + dot_text_gap, meta_y), l_label, font=f_legend, fill="#CBD5E1", anchor="lm")
        cur_lx += item_w + leg_gap

    # Smooth merged-interval 24h bar clipped to rounded mask
    bar_y0 = panel_y0 + 44
    bar_h = 38
    bar_img = Image.new("RGB", (bar_w, bar_h), (11, 18, 33))

    state_gradients = {
        "on": ((52, 211, 153), (22, 163, 74)),
        "off": ((251, 113, 133), (225, 29, 72)),
        "maybe": ((251, 191, 36), (217, 119, 6)),
    }
    grad_strips = {
        st: _vertical_gradient(1, bar_h, top_c, bot_c) for st, (top_c, bot_c) in state_gradients.items()
    }

    def _wall_minutes(dt: datetime) -> float:
        if dt.date() > local_day.date():
            return 1440.0
        if dt.date() < local_day.date():
            return 0.0
        return dt.hour * 60.0 + dt.minute + dt.second / 60.0

    gap_px = 3
    num_iv = len(intervals)
    for idx, iv in enumerate(intervals):
        start_frac = max(0.0, min(1.0, _wall_minutes(iv.start) / 1440.0))
        end_frac = max(0.0, min(1.0, _wall_minutes(iv.end) / 1440.0))
        sx0 = int(round(start_frac * bar_w))
        sx1 = int(round(end_frac * bar_w))
        if idx > 0:
            sx0 += gap_px // 2 + 1
        if idx < num_iv - 1:
            sx1 -= gap_px // 2
        seg_w = max(2, sx1 - sx0)
        strip = grad_strips.get(iv.state, grad_strips["on"]).resize((seg_w, bar_h), Image.Resampling.NEAREST)
        bar_img.paste(strip, (sx0, 0))

    bar_mask = _rounded_mask(bar_w, bar_h, radius=10)
    img.paste(bar_img, (bar_x0, bar_y0), bar_mask)
    draw = ImageDraw.Draw(img)

    # Subtle tick marks below the bar + hour labels
    tick_top = bar_y0 + bar_h + 6
    tick_bot = tick_top + 6
    label_y = tick_bot + 13
    for hour in range(0, 25, 3):
        tx = int(round(bar_x0 + (bar_w * hour / 24.0)))
        if 0 < hour < 24:
            draw.line([(tx, tick_top), (tx, tick_bot)], fill="#334155", width=2)
        else:
            edge_x = bar_x0 + 1 if hour == 0 else bar_x1 - 2
            draw.line([(edge_x, tick_top), (edge_x, tick_bot)], fill="#334155", width=2)
        label = f"{hour:02d}"
        if hour == 0:
            draw.text((bar_x0, label_y), label, font=f_tick, fill="#94A3B8", anchor="lm")
        elif hour == 24:
            draw.text((bar_x1, label_y), label, font=f_tick, fill="#94A3B8", anchor="rm")
        else:
            draw.text((tx, label_y), label, font=f_tick, fill="#94A3B8", anchor="mm")

    # --- OUTAGES SECTION ---
    out_y0 = panel_y1 + 20
    if not outages:
        _paste_aa_rounded_rect(
            img,
            (inner_x0, out_y0, inner_x1, out_y0 + 64),
            radius=16,
            fill_img=(15, 41, 34),
            outline=(27, 94, 70),
            outline_width=1,
        )
        _paste_aa_rounded_rect(
            img,
            (inner_x0 + 16, out_y0 + 14, inner_x0 + 21, out_y0 + 50),
            radius=2,
            fill_img=(52, 211, 153),
        )
        draw = ImageDraw.Draw(img)
        draw.text(
            (inner_x0 + 36, out_y0 + 32),
            t(lang, "card_no_outages"),
            font=_load_font(20, weight=600),
            fill="#6EE7B7",
            anchor="lm",
        )
    else:
        col_gap = 14
        col_w = (inner_w - (cols - 1) * col_gap) // cols
        for idx, iv in enumerate(outages):
            r = idx // cols
            c = idx % cols
            span_full = cols == 2 and idx == len(outages) - 1 and c == 0
            bx0 = inner_x0 + c * (col_w + col_gap)
            by0 = out_y0 + r * (row_h + row_gap)
            bx1 = inner_x1 if span_full else bx0 + col_w
            by1 = by0 + row_h
            mid_y = (by0 + by1) // 2

            is_maybe = iv.state == "maybe"
            tile_bg = (31, 26, 20) if is_maybe else (29, 21, 35)
            tile_border = (90, 64, 26) if is_maybe else (76, 31, 47)
            accent_bar = (251, 191, 36) if is_maybe else (251, 113, 133)
            dur_bg = (51, 37, 17) if is_maybe else (51, 24, 37)
            dur_fg = "#FDE68A" if is_maybe else "#FDA4AF"

            _paste_aa_rounded_rect(
                img,
                (bx0, by0, bx1, by1),
                radius=15,
                fill_img=tile_bg,
                outline=tile_border,
                outline_width=1,
            )
            # Left vertical accent pill
            _paste_aa_rounded_rect(
                img,
                (bx0 + 14, by0 + 13, bx0 + 19, by1 - 13),
                radius=2,
                fill_img=accent_bar,
            )

            draw = ImageDraw.Draw(img)
            span = _format_interval_range(iv.start, iv.end, local_day)
            draw.text((bx0 + 32, mid_y), span, font=f_item, fill="#F8FAFC", anchor="lm")

            # Right-aligned duration capsule
            dur_str = format_duration(iv.duration_minutes, lang)
            dw, _ = _text_size(draw, dur_str, f_dur)
            pill_w = dw + 22
            pill_h = 30
            px1 = bx1 - 14
            px0 = px1 - pill_w
            py0 = mid_y - pill_h // 2
            _paste_aa_rounded_rect(
                img,
                (px0, py0, px1, py0 + pill_h),
                radius=9,
                fill_img=dur_bg,
            )
            draw = ImageDraw.Draw(img)
            draw.text((px0 + pill_w / 2, mid_y), dur_str, font=f_dur, fill=dur_fg, anchor="mm")

    # --- FOOTER KPI CHIPS + TIMESTAMP ---
    foot_line_y = out_y0 + outages_block_h + 22
    draw.line([(inner_x0, foot_line_y), (inner_x1, foot_line_y)], fill="#1E2D47", width=1)

    chip_y0 = foot_line_y + 18
    chip_h = 38
    chip_mid_y = chip_y0 + chip_h // 2

    def _draw_stat_chip(
        x0: int,
        dot_color: tuple[int, int, int],
        bg_color: tuple[int, int, int],
        border_color: tuple[int, int, int],
        label_txt: str,
        val_txt: str,
        val_color: str,
    ) -> int:
        nonlocal draw
        lw = _text_size(draw, label_txt, f_stat_lbl)[0]
        vw = _text_size(draw, val_txt, f_stat_val)[0]
        cw = 14 + 10 + 8 + lw + 8 + vw + 16
        _paste_aa_rounded_rect(
            img,
            (x0, chip_y0, x0 + cw, chip_y0 + chip_h),
            radius=12,
            fill_img=bg_color,
            outline=border_color,
            outline_width=1,
        )
        _draw_aa_circle(img, x0 + 19, chip_mid_y, 5, dot_color)
        draw = ImageDraw.Draw(img)
        draw.text((x0 + 32, chip_mid_y), label_txt, font=f_stat_lbl, fill="#CBD5E1", anchor="lm")
        draw.text((x0 + 32 + lw + 8, chip_mid_y), val_txt, font=f_stat_val, fill=val_color, anchor="lm")
        return x0 + cw

    off_val = format_hours_total(total_off_min, lang)
    on_val = format_hours_total(total_on_min, lang)
    next_x = _draw_stat_chip(
        inner_x0,
        dot_color=(244, 63, 94),
        bg_color=(36, 20, 31),
        border_color=(76, 31, 47),
        label_txt=t(lang, "card_stat_off"),
        val_txt=off_val,
        val_color="#FDA4AF",
    )
    _draw_stat_chip(
        next_x + 12,
        dot_color=(34, 197, 94),
        bg_color=(16, 38, 31),
        border_color=(27, 77, 59),
        label_txt=t(lang, "card_stat_on"),
        val_txt=on_val,
        val_color="#86EFAC",
    )

    updated = _format_update_time(data, day_ts)
    if updated:
        upd_label = t(lang, "sched_updated_at", updated=updated).replace("🕒 ", "")
        draw.text((inner_x1, chip_mid_y), upd_label, font=f_foot, fill="#64748B", anchor="rm")

    buf = BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def _outage_bar_palette(minutes: int) -> tuple[tuple[int, int, int], tuple[int, int, int], str]:
    """Return (top_rgb, bot_rgb, label_hex) matching outage intensity."""
    if minutes <= 0:
        return (52, 211, 153), (16, 185, 129), "#6EE7B7"
    if minutes <= 240:
        return (251, 191, 36), (217, 119, 6), "#FDE68A"
    if minutes <= 480:
        return (251, 146, 60), (234, 88, 12), "#FDBA74"
    return (251, 113, 133), (225, 29, 72), "#FDA4AF"


def _rounded_top_bar_mask(w: int, h: int, radius: int) -> Image.Image:
    """Create a 2x-AA mask rounded on top corners and slightly softened on bottom."""
    scale = 2
    r = min(radius, w // 2, h // 2)
    mask = Image.new("L", (w * scale, h * scale), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius=r * scale, fill=255)
    # Square off bottom corners subtly (keep 3px micro-radius) when tall enough
    if h > r * 2 + 4:
        mdraw.rectangle([0, (h - r) * scale, w * scale - 1, h * scale - 1], fill=255)
        mdraw.rounded_rectangle([0, (h - 6) * scale, w * scale - 1, h * scale - 1], radius=3 * scale, fill=255)
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def render_weekly_stats_card_png(
    stats: list[Any],
    queue: str | None,
    now: datetime,
    *,
    lang: str = DEFAULT_LANG,
    place_name: str | None = None,
    places: list[Any] | None = None,
    view: str = "summary",
    days: int = 7,
) -> bytes | None:
    """Render a sleek dark PNG 7-day or 30-day outage statistics / 12-queue ranking card."""
    if not stats:
        return None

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
        return None

    num_days = len(ordered_days)
    start_lbl = date.fromisoformat(ordered_days[0]).strftime("%d.%m")
    end_lbl = date.fromisoformat(ordered_days[-1]).strftime("%d.%m")

    queue_totals: list[tuple[str, int]] = []
    for q in QUEUES:
        if all(q in by_day_queue[d] for d in ordered_days):
            queue_totals.append((q, sum(by_day_queue[d][q] for d in ordered_days)))
    queue_totals.sort(key=lambda item: (item[1], item[0]))

    effective_view = "ranking" if (view == "ranking" or not queue) else "summary"
    if effective_view == "ranking" and not queue_totals:
        return None

    q_days: list[tuple[str, int]] = []
    if effective_view == "summary" and queue:
        q_days = [(d, by_day_queue[d][queue]) for d in ordered_days if queue in by_day_queue[d]]
        if not q_days:
            return None

    width = 880
    outer_pad = 20
    inner_pad = 32
    card_x0, card_y0 = outer_pad, outer_pad
    card_x1 = width - outer_pad
    inner_x0 = card_x0 + inner_pad
    inner_x1 = card_x1 - inner_pad
    inner_w = inner_x1 - inner_x0

    header_h = 84
    footer_h = 46

    if effective_view == "ranking":
        row_h = 40
        row_gap = 8
        panel_h = 54 + len(queue_totals) * row_h + max(0, len(queue_totals) - 1) * row_gap + 18
        card_h = 28 + header_h + 10 + panel_h + 18 + footer_h + 24
        glow_color = (99, 102, 241)
    else:
        kpi_h = 96
        chart_panel_h = 310
        card_h = 28 + header_h + 12 + kpi_h + 18 + chart_panel_h + 20 + footer_h + 24
        avg_min = sum(m for _, m in q_days) / max(1, len(q_days))
        glow_color = (16, 185, 129) if avg_min <= 120 else ((59, 130, 246) if avg_min <= 360 else (244, 63, 94))

    height = card_y0 + card_h + outer_pad
    card_y1 = card_y0 + card_h

    img = _vertical_gradient(width, height, (7, 11, 20), (11, 17, 30))
    card_surface = _build_ambient_surface(
        card_x1 - card_x0,
        card_h,
        base_top=(18, 27, 46),
        base_bot=(13, 20, 36),
        glow_rgb=glow_color,
        glow_center=(0.88, 0.06),
        glow_strength=0.22,
    )
    _paste_aa_rounded_rect(
        img,
        (card_x0, card_y0, card_x1, card_y1),
        radius=26,
        fill_img=card_surface,
        outline=(37, 53, 84),
        outline_width=2,
    )
    draw = ImageDraw.Draw(img)

    # Fonts
    f_title = _load_font(30, weight=700)
    f_sub = _load_font(16, weight=500)
    f_badge = _load_font(19, weight=700)
    f_panel = _load_font(15, weight=600)
    f_kpi_lbl = _load_font(14, weight=500)
    f_kpi_val = _load_font(26, weight=700)
    f_kpi_sub = _load_font(13, weight=500)
    f_bar_val = _load_font(15, weight=700)
    f_axis = _load_font(13, weight=500)
    f_day_wd = _load_font(15, weight=700)
    f_day_dt = _load_font(13, weight=500)
    f_row_q = _load_font(16, weight=700)
    f_row_tag = _load_font(13, weight=500)
    f_foot = _load_font(14, weight=500)

    # --- HEADER ---
    header_y = card_y0 + 28
    badge_x0 = inner_x1
    if queue:
        q_badge_text = t(lang, "card_queue_badge", q=format_queue(queue))
        qw, _ = _text_size(draw, q_badge_text, f_badge)
        badge_w = qw + 34
        badge_h = 44
        badge_x0 = inner_x1 - badge_w
        badge_y0 = header_y + 4
        b_top, b_bot, b_out = (59, 130, 246), (37, 99, 235), (96, 165, 250)
        if effective_view == "summary" and sum(m for _, m in q_days) == 0:
            b_top, b_bot, b_out = (16, 185, 129), (5, 150, 105), (110, 231, 183)
        _paste_aa_rounded_rect(
            img,
            (badge_x0, badge_y0, inner_x1, badge_y0 + badge_h),
            radius=14,
            fill_img=_vertical_gradient(badge_w, badge_h, b_top, b_bot),
            outline=b_out,
            outline_width=1,
        )
        draw = ImageDraw.Draw(img)
        draw.text((badge_x0 + badge_w / 2, badge_y0 + badge_h / 2), q_badge_text, font=f_badge, fill="#FFFFFF", anchor="mm")

    max_title_w = (badge_x0 - inner_x0 - 20) if queue else inner_w
    if effective_view == "ranking":
        title_key = "card_stats_ranking_month_title" if period_days >= 30 else "card_stats_ranking_title"
        raw_title = t(lang, title_key, days=num_days)
    else:
        title_key = "card_stats_month_title" if period_days >= 30 else "card_stats_title"
        base_title = t(lang, title_key, days=len(q_days))
        raw_title = f"{place_name} · {base_title}" if place_name else base_title
    clean_title = _truncate_text(draw, raw_title, f_title, max_title_w)
    draw.text((inner_x0, header_y + 20), clean_title, font=f_title, fill="#F8FAFC", anchor="lm")

    provider_part = t(lang, "card_provider_short")
    subtitle = _truncate_text(draw, f"{start_lbl} – {end_lbl}  •  {provider_part}", f_sub, max_title_w + 10)
    draw.text((inner_x0, header_y + 56), subtitle, font=f_sub, fill="#94A3B8", anchor="lm")

    city_avg_min = int(round(sum(tot for _, tot in queue_totals) / len(queue_totals))) if queue_totals else 0
    city_avg_str = format_hours_total(int(round(city_avg_min / 6.0) * 6), lang)

    if effective_view == "summary":
        # --- 3 KPI TILES ---
        total_min = sum(m for _, m in q_days)
        avg_day_min = int(round(total_min / len(q_days)))
        avg_day_str = format_hours_total(int(round(avg_day_min / 6.0) * 6), lang)
        clear_days = sum(1 for _, m in q_days if m == 0)
        your_rank = next((i for i, (q_item, _) in enumerate(queue_totals, start=1) if q_item == queue), None)
        min_d, min_m = min(q_days, key=lambda x: (x[1], x[0]))
        max_d, max_m = max(q_days, key=lambda x: (x[1], x[0]))

        kpi_y0 = header_y + header_h + 12
        kpi_gap = 14
        kpi_w = (inner_w - 2 * kpi_gap) // 3

        min_lbl = "Мін" if lang == "uk" else ("Мин" if lang == "ru" else "Min")
        max_lbl = "Макс" if lang in ("uk", "ru") else "Max"
        kpi_specs = [
            (
                t(lang, "card_stats_kpi_off"),
                format_hours_total(total_min, lang),
                t(lang, "card_stats_kpi_avg", avg=avg_day_str),
                (34, 21, 34),
                (82, 34, 52),
                (244, 63, 94),
                "#FDA4AF",
            ),
            (
                t(lang, "card_stats_kpi_clear"),
                t(lang, "card_stats_kpi_clear_val", clear=clear_days, days=len(q_days)),
                f"{min_lbl}: {date.fromisoformat(min_d).strftime('%d.%m')} ({format_hours_total(min_m, lang)})",
                (15, 38, 33),
                (27, 82, 62),
                (52, 211, 153),
                "#6EE7B7",
            ),
            (
                t(lang, "card_stats_kpi_rank"),
                t(lang, "card_stats_kpi_rank_val", rank=your_rank, count=len(queue_totals)) if your_rank else "—",
                f"{max_lbl}: {date.fromisoformat(max_d).strftime('%d.%m')} ({format_hours_total(max_m, lang)})",
                (19, 30, 54),
                (44, 70, 118),
                (96, 165, 250),
                "#93C5FD",
            ),
        ]

        for idx, (lbl, val, sub, bg, border, accent, val_hex) in enumerate(kpi_specs):
            kx0 = inner_x0 + idx * (kpi_w + kpi_gap)
            kx1 = inner_x1 if idx == 2 else kx0 + kpi_w
            _paste_aa_rounded_rect(img, (kx0, kpi_y0, kx1, kpi_y0 + kpi_h), radius=16, fill_img=bg, outline=border, outline_width=1)
            _draw_aa_circle(img, kx0 + 20, kpi_y0 + 22, 4, accent)
            draw = ImageDraw.Draw(img)
            draw.text((kx0 + 32, kpi_y0 + 22), _truncate_text(draw, lbl, f_kpi_lbl, kpi_w - 44), font=f_kpi_lbl, fill="#CBD5E1", anchor="lm")
            draw.text((kx0 + 18, kpi_y0 + 53), val, font=f_kpi_val, fill=val_hex, anchor="lm")
            draw.text((kx0 + 18, kpi_y0 + 80), _truncate_text(draw, sub, f_kpi_sub, kpi_w - 30), font=f_kpi_sub, fill="#94A3B8", anchor="lm")

        # --- 7-DAY COLUMN CHART PANEL ---
        panel_y0 = kpi_y0 + kpi_h + 18
        panel_y1 = panel_y0 + chart_panel_h
        _paste_aa_rounded_rect(
            img,
            (inner_x0, panel_y0, inner_x1, panel_y1),
            radius=18,
            fill_img=(11, 18, 33),
            outline=(30, 45, 72),
            outline_width=1,
        )
        draw = ImageDraw.Draw(img)
        draw.text((inner_x0 + 24, panel_y0 + 24), t(lang, "card_stats_chart_title"), font=f_panel, fill="#CBD5E1", anchor="lm")

        chart_left = inner_x0 + 72
        chart_right = inner_x1 - 24
        chart_top = panel_y0 + 76
        chart_bottom = panel_y1 - 64
        chart_h = chart_bottom - chart_top
        chart_w = chart_right - chart_left

        raw_max_h = max((m / 60.0 for _, m in q_days), default=0.0)
        # Choose clean rounded ceiling in hours (at least 6h) with headroom for value labels
        y_max_h = max(6, int(math.ceil((raw_max_h + 0.5) / 2.0) * 2))
        y_max_min = y_max_h * 60

        # Horizontal gridlines (0, 50%, 100%)
        for frac in (0.0, 0.5, 1.0):
            gy = int(round(chart_bottom - frac * chart_h))
            line_col = "#263652" if frac == 0.0 else "#18243D"
            draw.line([(chart_left, gy), (chart_right, gy)], fill=line_col, width=2 if frac == 0.0 else 1)
            tick_h = int(round(y_max_h * frac))
            tick_lbl = f"{tick_h} {t(lang, 'hour_short')}"
            draw.text((chart_left - 14, gy), tick_lbl, font=f_axis, fill="#64748B", anchor="rm")

        weekdays = t(lang, "card_weekdays").split(",")
        dense_mode = len(q_days) > 10
        slot_w = chart_w / max(1, len(q_days))
        if dense_mode:
            bar_w = min(30, max(10, int(slot_w * 0.68)))
            bar_radius = 5 if bar_w >= 16 else 3
            peak_idx = max(range(len(q_days)), key=lambda i: (q_days[i][1], i))
            label_step = max(2, int(round(len(q_days) / 6.0)))
        else:
            bar_w = min(68, max(32, int(slot_w * 0.56)))
            bar_radius = 10
            peak_idx = -1
            label_step = 1

        for idx, (d_iso, mins) in enumerate(q_days):
            cx = int(round(chart_left + slot_w * (idx + 0.5)))
            bx0 = cx - bar_w // 2
            bx1 = bx0 + bar_w
            is_today = d_iso == today_iso
            top_c, bot_c, val_hex = _outage_bar_palette(mins)

            if mins <= 0:
                bh = 7 if dense_mode else 8
                by0 = chart_bottom - bh
                _paste_aa_rounded_rect(img, (bx0, by0, bx1, chart_bottom), radius=3 if dense_mode else 4, fill_img=(34, 197, 94))
            else:
                bh = max(12 if dense_mode else 14, int(round((mins / y_max_min) * chart_h)))
                by0 = chart_bottom - bh
                bar_grad = _vertical_gradient(bar_w, bh, top_c, bot_c)
                bar_mask = _rounded_top_bar_mask(bar_w, bh, radius=bar_radius)
                img.paste(bar_grad, (bx0, by0), bar_mask)

            dt_obj = date.fromisoformat(d_iso)
            if dense_mode:
                draw = ImageDraw.Draw(img)
                if idx == peak_idx and mins > 0:
                    val_lbl = format_hours_total(mins, lang)
                    draw.text((cx, by0 - 15), val_lbl, font=f_bar_val, fill=val_hex, anchor="mm")
                # Show clean evenly-spaced date ticks plus always show first & today (avoiding collision)
                is_first = idx == 0
                is_last = idx == len(q_days) - 1
                show_tick = is_first or is_last or (idx % label_step == 0 and (len(q_days) - 1 - idx) >= max(2, label_step // 2))
                if is_today:
                    _draw_aa_circle(img, cx, chart_bottom + 14, 4, (96, 165, 250))
                    draw = ImageDraw.Draw(img)
                    draw.text((cx, chart_bottom + 34), dt_obj.strftime("%d.%m"), font=f_day_dt, fill="#93C5FD", anchor="mm")
                elif show_tick:
                    draw.line([(cx, chart_bottom + 3), (cx, chart_bottom + 9)], fill="#334155", width=2)
                    draw.text((cx, chart_bottom + 34), dt_obj.strftime("%d.%m"), font=f_day_dt, fill="#94A3B8", anchor="mm")
            else:
                if is_today:
                    _paste_aa_rounded_rect(
                        img,
                        (cx - 38, chart_bottom + 8, cx + 38, chart_bottom + 54),
                        radius=10,
                        fill_img=(24, 40, 72),
                        outline=(59, 130, 246),
                        outline_width=1,
                    )

                draw = ImageDraw.Draw(img)
                val_lbl = format_hours_total(mins, lang)
                draw.text((cx, by0 - 15), val_lbl, font=f_bar_val, fill=val_hex, anchor="mm")

                wd_txt = weekdays[dt_obj.weekday()] if dt_obj.weekday() < len(weekdays) else ""
                if is_today:
                    _draw_aa_circle(img, cx - 20, chart_bottom + 22, 4, (96, 165, 250))
                    draw = ImageDraw.Draw(img)
                    draw.text((cx + 5, chart_bottom + 22), wd_txt, font=f_day_wd, fill="#F8FAFC", anchor="mm")
                    draw.text((cx, chart_bottom + 42), dt_obj.strftime("%d.%m"), font=f_day_dt, fill="#93C5FD", anchor="mm")
                else:
                    draw.text((cx, chart_bottom + 22), wd_txt, font=f_day_wd, fill="#CBD5E1", anchor="mm")
                    draw.text((cx, chart_bottom + 42), dt_obj.strftime("%d.%m"), font=f_day_dt, fill="#64748B", anchor="mm")

        foot_line_y = panel_y1 + 20
        draw.line([(inner_x0, foot_line_y), (inner_x1, foot_line_y)], fill="#1E2D47", width=1)
        foot_mid_y = foot_line_y + 24
        if queue_totals:
            least_q, least_m = queue_totals[0]
            most_q, most_m = queue_totals[-1]
            draw.text((inner_x0, foot_mid_y), t(lang, "card_stats_city_avg", avg=city_avg_str), font=f_foot, fill="#94A3B8", anchor="lm")
            bw_txt = t(
                lang,
                "card_stats_best_worst",
                least_q=format_queue(least_q),
                least_v=format_hours_total(least_m, lang),
                most_q=format_queue(most_q),
                most_v=format_hours_total(most_m, lang),
            )
            draw.text((inner_x1, foot_mid_y), bw_txt, font=f_foot, fill="#CBD5E1", anchor="rm")
    else:
        # --- 12-QUEUE HORIZONTAL RANKING PANEL ---
        panel_y0 = header_y + header_h + 10
        panel_y1 = panel_y0 + panel_h
        _paste_aa_rounded_rect(
            img,
            (inner_x0, panel_y0, inner_x1, panel_y1),
            radius=18,
            fill_img=(11, 18, 33),
            outline=(30, 45, 72),
            outline_width=1,
        )
        draw = ImageDraw.Draw(img)
        draw.text((inner_x0 + 24, panel_y0 + 24), t(lang, "card_stats_ranking_sub"), font=f_panel, fill="#94A3B8", anchor="lm")

        labels_by_q: dict[str, str] = {}
        for p in places or []:
            labels_by_q.setdefault(p.queue, p.name)

        max_tot = max(max(tot for _, tot in queue_totals), 360)
        bar_area_x0 = inner_x0 + 215
        bar_area_x1 = inner_x1 - 115
        bar_area_w = max(120, bar_area_x1 - bar_area_x0)
        rank_colors = {
            1: ((54, 43, 18), "#FDE047"),
            2: ((38, 46, 62), "#E2E8F0"),
            3: ((54, 34, 24), "#FDBA74"),
        }

        cur_y = panel_y0 + 48
        for idx, (q_item, tot_min) in enumerate(queue_totals, start=1):
            is_user_q = queue == q_item
            ry0 = cur_y
            ry1 = ry0 + row_h
            mid_y = (ry0 + ry1) // 2

            if is_user_q:
                _paste_aa_rounded_rect(
                    img,
                    (inner_x0 + 14, ry0, inner_x1 - 14, ry1),
                    radius=11,
                    fill_img=(24, 40, 72),
                    outline=(59, 130, 246),
                    outline_width=1,
                )

            # Rank pill
            pill_bg, pill_fg = rank_colors.get(idx, ((20, 30, 50), "#94A3B8"))
            _paste_aa_rounded_rect(img, (inner_x0 + 24, mid_y - 13, inner_x0 + 62, mid_y + 13), radius=8, fill_img=pill_bg)
            draw = ImageDraw.Draw(img)
            draw.text((inner_x0 + 43, mid_y), f"#{idx}", font=_load_font(13, weight=700), fill=pill_fg, anchor="mm")

            # Queue label + optional saved place tag
            q_txt = format_queue(q_item)
            draw.text((inner_x0 + 76, mid_y), q_txt, font=f_row_q, fill="#FFFFFF" if is_user_q else "#E2E8F0", anchor="lm")
            tag_lbl = labels_by_q.get(q_item)
            if tag_lbl:
                tag_clean = _truncate_text(draw, tag_lbl, f_row_tag, 96)
                draw.text((inner_x0 + 114, mid_y), tag_clean, font=f_row_tag, fill="#93C5FD" if is_user_q else "#64748B", anchor="lm")

            # Track background + gradient fill bar
            track_y0 = mid_y - 9
            track_y1 = mid_y + 9
            _paste_aa_rounded_rect(img, (bar_area_x0, track_y0, bar_area_x1, track_y1), radius=6, fill_img=(20, 30, 52))
            frac = max(0.0, min(1.0, tot_min / max_tot))
            fill_w = max(10, int(round(frac * bar_area_w))) if tot_min > 0 else 8
            # Smooth emerald -> amber -> rose by rank position
            pos_ratio = (idx - 1) / max(1, len(queue_totals) - 1)
            if tot_min == 0 or pos_ratio < 0.34:
                c_left, c_right, val_hex = (16, 185, 129), (52, 211, 153), "#6EE7B7"
            elif pos_ratio < 0.67:
                c_left, c_right, val_hex = (217, 119, 6), (251, 191, 36), "#FDE68A"
            else:
                c_left, c_right, val_hex = (225, 29, 72), (251, 113, 133), "#FDA4AF"
            h_grad = Image.new("RGB", (fill_w, 1))
            h_px = h_grad.load()
            denom = max(1, fill_w - 1)
            for hx in range(fill_w):
                h_px[hx, 0] = _lerp_rgb(c_left, c_right, hx / denom)
            bar_fill = h_grad.resize((fill_w, track_y1 - track_y0), Image.Resampling.NEAREST)
            _paste_aa_rounded_rect(img, (bar_area_x0, track_y0, bar_area_x0 + fill_w, track_y1), radius=6, fill_img=bar_fill)

            draw = ImageDraw.Draw(img)
            draw.text((inner_x1 - 24, mid_y), format_hours_total(tot_min, lang), font=f_row_q, fill=val_hex, anchor="rm")
            cur_y = ry1 + row_gap

        foot_line_y = panel_y1 + 18
        draw.line([(inner_x0, foot_line_y), (inner_x1, foot_line_y)], fill="#1E2D47", width=1)
        foot_mid_y = foot_line_y + 24
        draw.text((inner_x0, foot_mid_y), t(lang, "card_stats_city_avg", avg=city_avg_str), font=f_foot, fill="#94A3B8", anchor="lm")
        least_q, least_m = queue_totals[0]
        most_q, most_m = queue_totals[-1]
        bw_txt = t(
            lang,
            "card_stats_best_worst",
            least_q=format_queue(least_q),
            least_v=format_hours_total(least_m, lang),
            most_q=format_queue(most_q),
            most_v=format_hours_total(most_m, lang),
        )
        draw.text((inner_x1, foot_mid_y), bw_txt, font=f_foot, fill="#CBD5E1", anchor="rm")

    buf = BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()
