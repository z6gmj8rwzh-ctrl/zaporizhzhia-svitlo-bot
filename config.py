"""Configuration loader for Zaporizhzhia power outage Telegram bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

KYIV_TZ = ZoneInfo("Europe/Kyiv")

DEFAULT_ZOE_SCHEDULE_URL = (
    "https://www.zoe.com.ua/"
    "%D0%B3%D1%80%D0%B0%D1%84%D1%96%D0%BA%D0%B8-%D0%BF%D0%BE%D0%B3%D0%BE%D0%B4%D0%B8%D0%BD%D0%BD%D0%B8%D1%85-%D1%81%D1%82%D0%B0%D0%B1%D1%96%D0%BB%D1%96%D0%B7%D0%B0%D1%86%D1%96%D0%B9%D0%BD%D0%B8%D1%85/"
)
DEFAULT_ZOE_TG_URL = "https://t.me/s/Zaporizhzhyaoblenergo_news"
DEFAULT_CHECKENERGY_URL = "https://checkenergy.zp.ua/api/schedule"
DEFAULT_PRIMARY_URL = (
    "https://raw.githubusercontent.com/milkmann/gpv-zoe-zaporizhzhia/main/data/Zaporizhzhiaoblenergo.json"
)
DEFAULT_FALLBACK_URL = (
    "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/Zaporizhzhiaoblenergo.json"
)
ZOE_OUTAGE_URL = "https://www.zoe.com.ua/outage/"
ZOE_TELEGRAM_URL = "https://t.me/Zaporizhzhyaoblenergo_news"
DEFAULT_ADMIN_CHAT_IDS: frozenset[int] = frozenset({7947384146})


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file into os.environ if not already set."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: Path
    cache_path: Path
    primary_url: str
    fallback_url: str
    fetch_interval_seconds: int
    alert_tick_seconds: int
    log_level: str
    database_url: str = ""
    zoe_schedule_url: str = DEFAULT_ZOE_SCHEDULE_URL
    zoe_tg_url: str = DEFAULT_ZOE_TG_URL
    checkenergy_url: str = DEFAULT_CHECKENERGY_URL
    web_port: int = 8080
    webapp_url: str = ""
    admin_chat_ids: frozenset[int] = DEFAULT_ADMIN_CHAT_IDS


def load_config(base_dir: Path | None = None) -> Config:
    """Build Config from environment variables and optional .env file."""
    root = base_dir or Path(__file__).resolve().parent
    load_dotenv(root / ".env")

    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    railway_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip().removeprefix("https://").removeprefix("http://").strip("/")
    explicit_webapp = os.environ.get("WEBAPP_URL", "").strip()
    if explicit_webapp:
        webapp_url = explicit_webapp
    elif railway_domain:
        webapp_url = f"https://{railway_domain}/game"
    else:
        webapp_url = ""

    raw_port = os.environ.get("PORT", "8080").strip()
    web_port = int(raw_port) if raw_port.isdigit() else 8080

    raw_admins = os.environ.get("ADMIN_CHAT_IDS", "").strip()
    if raw_admins:
        parsed_admins = frozenset(
            int(part.strip())
            for part in raw_admins.split(",")
            if part.strip().lstrip("-").isdigit()
        )
        admin_chat_ids = parsed_admins or DEFAULT_ADMIN_CHAT_IDS
    else:
        admin_chat_ids = DEFAULT_ADMIN_CHAT_IDS

    return Config(
        bot_token=os.environ.get("BOT_TOKEN", "").strip(),
        db_path=Path(os.environ.get("DB_PATH", str(data_dir / "bot.db"))),
        cache_path=Path(os.environ.get("CACHE_PATH", str(data_dir / "schedule_cache.json"))),
        primary_url=os.environ.get("PRIMARY_DATA_URL", DEFAULT_PRIMARY_URL).strip(),
        fallback_url=os.environ.get("FALLBACK_DATA_URL", DEFAULT_FALLBACK_URL).strip(),
        fetch_interval_seconds=max(5, int(os.environ.get("FETCH_INTERVAL_SECONDS", "5"))),
        alert_tick_seconds=max(3, int(os.environ.get("ALERT_TICK_SECONDS", "5"))),
        log_level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        database_url=(os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip(),
        zoe_schedule_url=os.environ.get("ZOE_SCHEDULE_URL", DEFAULT_ZOE_SCHEDULE_URL).strip(),
        zoe_tg_url=os.environ.get("ZOE_TG_URL", DEFAULT_ZOE_TG_URL).strip(),
        checkenergy_url=os.environ.get("CHECKENERGY_URL", DEFAULT_CHECKENERGY_URL).strip(),
        web_port=web_port,
        webapp_url=webapp_url,
        admin_chat_ids=admin_chat_ids,
    )
