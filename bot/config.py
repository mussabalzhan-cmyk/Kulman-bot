"""Настройки бота. Значения берутся из файла .env или переменных окружения."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "data" / "bot.db"))
DEFAULT_TZ = os.getenv("DEFAULT_TZ", "Asia/Almaty")
# Если указать ID через запятую — ботом смогут пользоваться только эти люди.
ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x.isdigit()
}
# Как часто (в секундах) бот проверяет, пора ли что-то напомнить.
TICK_SECONDS = int(os.getenv("TICK_SECONDS", "30"))

# ---- Облачный хостинг (Render, Koyeb) ----
# Такие платформы сами задают PORT и публичный адрес сервиса.
_CLOUD_PORT = os.getenv("PORT", "").strip()
_CLOUD_URL = (os.getenv("RENDER_EXTERNAL_URL", "").strip()
              or (f"https://{os.environ['KOYEB_PUBLIC_DOMAIN'].strip()}" if os.getenv("KOYEB_PUBLIC_DOMAIN") else ""))
ON_CLOUD = bool(_CLOUD_URL or os.getenv("RENDER") or os.getenv("KOYEB_APP_NAME"))

# ---- Mini App ----
# Публичный HTTPS-адрес, по которому Telegram открывает приложение (туннель cloudflared, домен или адрес хостинга).
WEBAPP_URL = (os.getenv("WEBAPP_URL", "").strip() or _CLOUD_URL).rstrip("/")
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "0.0.0.0" if _CLOUD_PORT else "127.0.0.1")
WEBAPP_PORT = int(os.getenv("WEBAPP_PORT", "").strip() or _CLOUD_PORT or "8080")
WEBAPP_ENABLED = os.getenv("WEBAPP_ENABLED", "1") != "0"

# Бесплатные хостинги засыпают без входящих запросов — бот раз в несколько минут сам открывает свой адрес.
KEEPALIVE_URL = os.getenv("KEEPALIVE_URL", "").strip() or (f"{WEBAPP_URL}/health" if ON_CLOUD and WEBAPP_URL else "")
KEEPALIVE_MINUTES = float(os.getenv("KEEPALIVE_MINUTES", "10"))

# ---- Хранение базы в Telegram ----
# На бесплатных хостингах диск стирается при каждом перезапуске. Бот хранит копию базы файлом,
# закреплённым в этом чате (обычно — твой Telegram ID, т.е. личный чат с ботом), и при старте
# восстанавливает её оттуда. 0 — выключено.
CLOUD_BACKUP_CHAT_ID = int(os.getenv("CLOUD_BACKUP_CHAT_ID", "0").strip() or 0)
CLOUD_BACKUP_MINUTES = float(os.getenv("CLOUD_BACKUP_MINUTES", "5"))
