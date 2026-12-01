"""Render sleek PNG schedule cards for sharing in Telegram."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from config import KYIV_TZ
from i18n import DEFAULT_LANG, t
from schedule import (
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


@lru_cache(maxsize=32)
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


def render_schedule_card_png(
    data: dict[str, Any],
    day_dt: datetime,
    queue: str,
    title: str,
    lang: str = DEFAULT_LANG,
) -> bytes | None:
    """Render a high-DPI PNG schedule card for day_dt & queue, or None if no slots exist."""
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

    width = 960
    pad = 44
    card_x0, card_y0 = 28, 28
    card_x1 = width - 28

    # Calculate dynamic height based on outages rows
    row_h = 62
    gap_y = 14
    cols = 2 if len(outages) > 3 else 1
    outage_rows = (len(outages) + cols - 1) // cols if outages else 1
    outages_block_h = outage_rows * row_h + max(0, outage_rows - 1) * gap_y
    if not outages:
        outages_block_h = 74

    # Layout Y coordinates
    header_h = 128
    timeline_h = 124
    footer_h = 92
    height = card_y0 + header_h + timeline_h + outages_block_h + footer_h + 56
    card_y1 = height - 28

    img = Image.new("RGB", (width, height), "#0B1220")
    draw = ImageDraw.Draw(img)

    # Outer card
    draw.rounded_rectangle(
        [card_x0, card_y0, card_x1, card_y1],
        radius=28,
        fill="#131C31",
        outline="#24324D",
        width=2,
    )

    f_title = _load_font(34, weight=700)
    f_badge = _load_font(22, weight=700)
    f_sub = _load_font(19, weight=500)
    f_tick = _load_font(17, weight=500)
    f_item = _load_font(24, weight=700)
    f_dur = _load_font(20, weight=500)
    f_stat = _load_font(21, weight=600)
    f_foot = _load_font(16, weight=500)

    inner_x0 = card_x0 + pad
    inner_x1 = card_x1 - pad
    inner_w = inner_x1 - inner_x0

    # Header: Title + Date on left, Queue badge on right
    date_label = local_day.strftime("%d.%m.%Y")
    header_text = f"{title}  •  {date_label}"
    draw.text((inner_x0, card_y0 + 34), header_text, font=f_title, fill="#F8FAFC")

    q_badge_text = t(lang, "card_queue_badge", q=format_queue(queue))
    qw, qh = _text_size(draw, q_badge_text, f_badge)
    badge_w = qw + 32
    badge_h = 44
    badge_x0 = inner_x1 - badge_w
    badge_y0 = card_y0 + 32
    draw.rounded_rectangle(
        [badge_x0, badge_y0, inner_x1, badge_y0 + badge_h],
        radius=14,
        fill="#2563EB",
    )
    draw.text(
        (badge_x0 + 16, badge_y0 + (badge_h - qh) // 2 - 2),
        q_badge_text,
        font=f_badge,
        fill="#FFFFFF",
    )

    subtitle = t(lang, "card_subtitle")
    draw.text((inner_x0, card_y0 + 82), subtitle, font=f_sub, fill="#94A3B8")

    # Timeline bar
    bar_y0 = card_y0 + header_h + 12
    bar_h = 38
    seg_w = inner_w / 48.0
    state_colors = {
        "on": "#22C55E",
        "off": "#EF4444",
        "maybe": "#F59E0B",
    }

    for idx, slot in enumerate(slots):
        sx0 = inner_x0 + idx * seg_w
        sx1 = inner_x0 + (idx + 1) * seg_w - 1.5
        color = state_colors.get(slot.state, "#22C55E")
        if idx == 0:
            draw.rounded_rectangle([sx0, bar_y0, sx1 + 4, bar_y0 + bar_h], radius=10, fill=color)
            draw.rectangle([sx0 + 10, bar_y0, sx1, bar_y0 + bar_h], fill=color)
        elif idx == 47:
            draw.rounded_rectangle([sx0 - 4, bar_y0, inner_x1, bar_y0 + bar_h], radius=10, fill=color)
            draw.rectangle([sx0, bar_y0, inner_x1 - 10, bar_y0 + bar_h], fill=color)
        else:
            draw.rectangle([sx0, bar_y0, sx1, bar_y0 + bar_h], fill=color)

    # Hour dividers & labels
    ticks_y = bar_y0 + bar_h + 10
    for hour in range(0, 25, 3):
        tx = inner_x0 + (inner_w * hour / 24.0)
        if 0 < hour < 24:
            draw.line([(tx, bar_y0), (tx, bar_y0 + bar_h)], fill="#0B1220", width=2)
        label = f"{hour:02d}"
        lw, _ = _text_size(draw, label, f_tick)
        lx = tx - lw / 2
        if hour == 0:
            lx = inner_x0
        elif hour == 24:
            lx = inner_x1 - lw
        draw.text((lx, ticks_y), label, font=f_tick, fill="#94A3B8")

    # Legend row
    leg_y = ticks_y + 30
    legend_items = [
        ("#22C55E", t(lang, "card_legend_on")),
        ("#EF4444", t(lang, "card_legend_off")),
    ]
    if has_maybe:
        legend_items.append(("#F59E0B", t(lang, "card_legend_maybe")))
    cur_lx = inner_x0
    for l_color, l_label in legend_items:
        draw.ellipse([cur_lx, leg_y + 4, cur_lx + 12, leg_y + 16], fill=l_color)
        draw.text((cur_lx + 20, leg_y), l_label, font=f_tick, fill="#CBD5E1")
        lw, _ = _text_size(draw, l_label, f_tick)
        cur_lx += 20 + lw + 28

    # Outages section
    out_y0 = card_y0 + header_h + timeline_h + 10
    if not outages:
        draw.rounded_rectangle(
            [inner_x0, out_y0, inner_x1, out_y0 + 70],
            radius=16,
            fill="#142B26",
            outline="#1E5643",
            width=2,
        )
        ok_text = t(lang, "card_no_outages")
        ow, oh = _text_size(draw, ok_text, f_item)
        draw.text((inner_x0 + 24, out_y0 + (70 - oh) // 2 - 2), ok_text, font=f_item, fill="#4ADE80")
    else:
        col_gap = 18
        col_w = (inner_w - (cols - 1) * col_gap) // cols
        for idx, iv in enumerate(outages):
            r = idx // cols
            c = idx % cols
            bx0 = inner_x0 + c * (col_w + col_gap)
            by0 = out_y0 + r * (row_h + gap_y)
            bx1 = bx0 + col_w
            by1 = by0 + row_h

            is_maybe = iv.state == "maybe"
            pill_bg = "#251E16" if is_maybe else "#241720"
            pill_border = "#6B4C1B" if is_maybe else "#5C232D"
            dot_color = "#F59E0B" if is_maybe else "#EF4444"

            draw.rounded_rectangle(
                [bx0, by0, bx1, by1],
                radius=16,
                fill=pill_bg,
                outline=pill_border,
                width=2,
            )
            draw.ellipse([bx0 + 18, by0 + 23, bx0 + 34, by0 + 39], fill=dot_color)

            span = _format_interval_range(iv.start, iv.end, local_day)
            _, sh = _text_size(draw, span, f_item)
            draw.text((bx0 + 48, by0 + (row_h - sh) // 2 - 2), span, font=f_item, fill="#F8FAFC")

            dur_str = format_duration(iv.duration_minutes, lang)
            dw, dh = _text_size(draw, dur_str, f_dur)
            draw.text((bx1 - dw - 20, by0 + (row_h - dh) // 2 - 1), dur_str, font=f_dur, fill="#CBD5E1")

    # Footer summary pills + updated timestamp
    foot_y0 = out_y0 + outages_block_h + 24
    draw.line([(inner_x0, foot_y0), (inner_x1, foot_y0)], fill="#24324D", width=2)

    stat_y = foot_y0 + 18
    off_stat = t(lang, "card_total_off", total=format_hours_total(total_off_min, lang))
    on_stat = t(lang, "card_total_on", total=format_hours_total(total_on_min, lang))
    draw.text((inner_x0, stat_y), off_stat, font=f_stat, fill="#FCA5A5")
    off_w, _ = _text_size(draw, off_stat, f_stat)
    draw.text((inner_x0 + off_w + 28, stat_y), on_stat, font=f_stat, fill="#86EFAC")

    updated = _format_update_time(data, day_ts)
    if updated:
        upd_label = t(lang, "sched_updated_at", updated=updated).replace("🕒 ", "")
        uw, _ = _text_size(draw, upd_label, f_foot)
        draw.text((inner_x1 - uw, stat_y + 4), upd_label, font=f_foot, fill="#64748B")

    buf = BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()
