#!/usr/bin/env bash
# Установка бота на сервер Ubuntu (24.04 или новее), чтобы он работал круглосуточно.
#
#   sudo bash deploy/setup.sh               — адрес Mini App вида https://1-2-3-4.sslip.io (по IP сервера)
#   sudo bash deploy/setup.sh my.duckdns.org — свой домен (должен указывать на IP сервера)
#
# Запускать из распакованной папки проекта. Повторный запуск обновляет код,
# а .env и базу data/ на сервере не трогает.
set -euo pipefail

APP_DIR=/opt/kulman
APP_USER=kulman
SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mОшибка: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "запусти через sudo: sudo bash deploy/setup.sh"
[ -f "$SRC_DIR/bot/main.py" ] || die "не найдена папка bot/ — запускай из распакованного проекта"

say "Устанавливаю пакеты (Python, Caddy для HTTPS)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3 python3-venv python3-pip caddy rsync curl sqlite3

python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || die "нужен Python 3.11+, а здесь $(python3 --version). Создай сервер с образом Ubuntu 24.04 или новее."

# На маленьких серверах (1 ГБ памяти) установка зависимостей может не влезть в память.
if [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 1600000 ] && ! swapon --show | grep -q .; then
  say "Мало памяти — добавляю файл подкачки 2 ГБ"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

say "Копирую проект в $APP_DIR"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
mkdir -p "$APP_DIR/data"
rsync -a --delete --exclude '.env' --exclude 'data/' --exclude '.venv/' --exclude 'tools/' \
  --exclude '__pycache__/' "$SRC_DIR/" "$APP_DIR/"
# .env и база переносятся только при первой установке, чтобы не затереть данные на сервере.
if [ ! -f "$APP_DIR/.env" ]; then
  [ -f "$SRC_DIR/.env" ] || die "нет файла .env с BOT_TOKEN — положи его в папку проекта"
  cp "$SRC_DIR/.env" "$APP_DIR/.env"
fi
if [ ! -f "$APP_DIR/data/bot.db" ] && [ -f "$SRC_DIR/data/bot.db" ]; then
  cp "$SRC_DIR/data/bot.db" "$APP_DIR/data/bot.db"
fi
grep -qE '^BOT_TOKEN=[0-9]+:.{20,}' "$APP_DIR/.env" || die "в $APP_DIR/.env не заполнен BOT_TOKEN"

say "Ставлю зависимости Python"
[ -x "$APP_DIR/.venv/bin/python" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

say "Определяю адрес Mini App"
DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then
  IP="$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me)"
  [[ "$IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "не удалось узнать внешний IP сервера"
  DOMAIN="${IP//./-}.sslip.io"
fi
echo "Адрес: https://$DOMAIN"

set_env() {  # set_env КЛЮЧ ЗНАЧЕНИЕ — заменить или добавить строку в .env
  if grep -q "^$1=" "$APP_DIR/.env"; then
    sed -i "s#^$1=.*#$1=$2#" "$APP_DIR/.env"
  else
    printf '\n%s=%s\n' "$1" "$2" >> "$APP_DIR/.env"
  fi
}
set_env WEBAPP_URL "https://$DOMAIN"
set_env WEBAPP_HOST 127.0.0.1
set_env WEBAPP_PORT 8080
sed -i 's/\r$//' "$APP_DIR/.env"   # убрать переводы строк Windows

chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod 600 "$APP_DIR/.env"

say "Настраиваю автозапуск бота (systemd)"
cat > /etc/systemd/system/kulman.service <<EOF
[Unit]
Description=Kulman Telegram bot + Mini App
After=network-online.target
Wants=network-online.target

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python -m bot
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable kulman >/dev/null
systemctl restart kulman

say "Настраиваю HTTPS (Caddy сам получит сертификат Let's Encrypt)"
cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN {
	encode gzip
	reverse_proxy 127.0.0.1:8080
}
EOF
systemctl enable caddy >/dev/null
systemctl restart caddy

say "Открываю порты 80 и 443"
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
fi
# В образах Ubuntu от Oracle Cloud входящие соединения закрыты правилами iptables.
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -j ACCEPT 2>/dev/null \
    || iptables -I INPUT 1 -p tcp --dport "$port" -j ACCEPT
done
if command -v netfilter-persistent >/dev/null; then netfilter-persistent save >/dev/null 2>&1 || true; fi

say "Проверяю"
sleep 5
if systemctl is-active --quiet kulman; then
  echo "Бот работает."
else
  journalctl -u kulman -n 30 --no-pager
  die "бот не запустился — лог выше"
fi
ok=""
for _ in $(seq 1 12); do
  if curl -fsS -o /dev/null --max-time 10 "https://$DOMAIN/"; then ok=1; break; fi
  sleep 5
done
if [ -n "$ok" ]; then
  echo "Mini App открывается: https://$DOMAIN"
else
  cat <<EOF
Mini App пока не открывается по https://$DOMAIN.
Чаще всего не открыты порты в облаке: в Oracle Cloud зайди в
  Networking → Virtual Cloud Networks → твоя сеть → Security Lists → Default Security List
и добавь Ingress Rules: Source 0.0.0.0/0, TCP, порты 80 и 443. Потом: sudo systemctl restart caddy
EOF
fi

cat <<EOF

Готово. Полезные команды:
  sudo systemctl status kulman        — состояние бота
  sudo journalctl -u kulman -f        — лог бота в реальном времени
  sudo systemctl restart kulman       — перезапуск
  sudo nano $APP_DIR/.env             — настройки (после правки — restart)
EOF
