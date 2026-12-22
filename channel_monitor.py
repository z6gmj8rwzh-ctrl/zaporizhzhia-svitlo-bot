"""HTML parser for public Telegram channel previews (https://t.me/s/<channel>)."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone

_POST_ID_RE = re.compile(r'data-post="([^"]+)"')
_DATETIME_RE = re.compile(r'datetime="([^"]+)"')
_TEXT_RE = re.compile(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S)


@dataclass(frozen=True)
class ChannelPost:
    channel: str
    channel_label: str
    post_id: str
    numeric_id: int
    published_at: datetime
    text: str
    url: str


def _clean_html_text(raw_html: str) -> str:
    with_newlines = re.sub(r"<br\s*/?>", "\n", raw_html, flags=re.I)
    no_tags = re.sub(r"<[^>]+>", "", with_newlines)
    unescaped = html.unescape(no_tags)
    lines = [line.strip() for line in unescaped.splitlines()]
    collapsed = "\n".join(line for line in lines if line)
    return re.sub(r"[ \t]{2,}", " ", collapsed).strip()


def _parse_numeric_id(post_id: str) -> int:
    _, _, tail = post_id.partition("/")
    try:
        return int(tail)
    except ValueError:
        return 0


def parse_channel_html(channel: str, channel_label: str, page_html: str) -> list[ChannelPost]:
    """Parse posts from https://t.me/s/<channel> HTML."""
    posts: list[ChannelPost] = []
    blocks = page_html.split("tgme_widget_message_wrap")
    for block in blocks[1:]:
        post_match = _POST_ID_RE.search(block)
        dt_match = _DATETIME_RE.search(block)
        txt_match = _TEXT_RE.search(block)
        if not post_match or not txt_match:
            continue
        post_id = post_match.group(1)
        clean_text = _clean_html_text(txt_match.group(1))
        if not clean_text:
            continue

        published_at = datetime.now(timezone.utc)
        if dt_match:
            try:
                published_at = datetime.fromisoformat(dt_match.group(1).replace("Z", "+00:00"))
            except ValueError:
                pass

        posts.append(
            ChannelPost(
                channel=channel,
                channel_label=channel_label,
                post_id=post_id,
                numeric_id=_parse_numeric_id(post_id),
                published_at=published_at,
                text=clean_text,
                url=f"https://t.me/{post_id}",
            )
        )
    posts.sort(key=lambda p: p.numeric_id)
    return posts
