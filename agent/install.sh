#!/usr/bin/env bash
set -euo pipefail

SERVER="" KEY="" URL="" WEB="" LOG="" UNINSTALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER="$2"; shift 2 ;;
    --key) KEY="$2"; shift 2 ;;
    --url) URL="${2%/}"; shift 2 ;;
    --web) WEB="$2"; shift 2 ;;
    --log) LOG="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) sed -n '2,12p' "$0" 2>/dev/null || true; exit 0 ;;
    *) echo "Невідомий параметр: $1" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1;34m[UptimeGuard]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[UptimeGuard] Помилка:\033[0m %s\n' "$*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "запустіть від root: ... | sudo bash -s -- ..."

DIR=/opt/uptimeguard
ETC=/etc/uptimeguard
UNIT=/etc/systemd/system/uptimeguard-agent.service
MARK="# uptimeguard-agent"
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP="$ETC/backup-$STAMP"

detect_web() {
  if [ -n "$WEB" ]; then return; fi
  if command -v nginx >/dev/null 2>&1; then WEB=nginx
  elif command -v apache2ctl >/dev/null 2>&1 || command -v httpd >/dev/null 2>&1; then WEB=apache
  else die "не знайдено nginx або Apache; вкажіть --web і --log"; fi
}

site_files() {
  local pattern="$1"; shift
  for d in "$@"; do
    [ -d "$d" ] || continue
    grep -lE "^[[:space:]]*$pattern[[:space:]]" "$d"/* 2>/dev/null || true
  done | sort -u
}

backup() { mkdir -p "$BACKUP"; cp -a --parents "$1" "$BACKUP"/ 2>/dev/null || true; }
restore_backup() { [ -d "$BACKUP" ] && cp -a "$BACKUP"/. / && say "конфігурацію відновлено з $BACKUP"; }

NGX_CONF=/etc/nginx/conf.d/zz-uptimeguard-agent.conf
NGX_LOG=/var/log/nginx/uptimeguard_access.log
nginx_setup() {
  local changed=0
  if [ ! -f "$NGX_CONF" ]; then
    [ -d /etc/nginx/conf.d ] || die "немає /etc/nginx/conf.d — додайте log_format вручну (див. «Ручне встановлення»)"
    echo '# uptimeguard-agent: лог з часом обробки запиту ($request_time) для агента UptimeGuard' > "$NGX_CONF"
    if ! nginx -T 2>/dev/null | grep -q "log_format[[:space:]]\+uptimeguard"; then
      cat >> "$NGX_CONF" <<'EOF'
log_format uptimeguard '$remote_addr - $remote_user [$time_local] "$request" '
                       '$status $body_bytes_sent "$http_referer" "$http_user_agent" $request_time';
EOF
    fi
    echo "access_log $NGX_LOG uptimeguard;" >> "$NGX_CONF"
    changed=1
  fi
  for f in $(site_files access_log /etc/nginx/sites-enabled /etc/nginx/conf.d); do
    [ "$f" = "$NGX_CONF" ] && continue
    grep -q "$MARK" "$f" && continue
    backup "$(readlink -f "$f")"
    sed -i -E "/^[[:space:]]*access_log[[:space:]]+off;/b; s|^([[:space:]]*)access_log[[:space:]].*;.*$|&\n\1access_log $NGX_LOG uptimeguard; $MARK|" "$(readlink -f "$f")"
    changed=1
  done
  if [ "$changed" = 1 ]; then
    if ! nginx -t >/dev/null 2>&1; then
      nginx -t || true; rm -f "$NGX_CONF"; restore_backup; die "nginx -t не пройшов, зміни скасовано"
    fi
    systemctl reload nginx 2>/dev/null || nginx -s reload
    say "nginx: додано формат логу uptimeguard (\$request_time), перезавантажено"
  else
    say "nginx: формат логу вже налаштовано"
  fi
  touch "$NGX_LOG"
  LOG=${LOG:-$NGX_LOG}
}
nginx_remove() {
  rm -f "$NGX_CONF"
  for f in $(grep -rl "$MARK" /etc/nginx 2>/dev/null || true); do sed -i "/$MARK/d" "$f"; done
  if nginx -t >/dev/null 2>&1; then systemctl reload nginx 2>/dev/null || nginx -s reload
  else nginx -t || true; say "УВАГА: конфігурація nginx не проходить перевірку — перевірте її (копії в $ETC/backup-*)"; fi
}

if [ -d /etc/apache2 ]; then AP_CONF=/etc/apache2/conf-available/uptimeguard-agent.conf; AP_LOGDIR=/var/log/apache2; AP_SITES=/etc/apache2/sites-enabled
else AP_CONF=/etc/httpd/conf.d/uptimeguard-agent.conf; AP_LOGDIR=/var/log/httpd; AP_SITES=/etc/httpd/conf.d; fi
AP_LOG=$AP_LOGDIR/uptimeguard_access.log
apache_ctl() { command -v apache2ctl >/dev/null 2>&1 && apache2ctl "$@" || apachectl "$@"; }
apache_setup() {
  local changed=0
  if [ ! -f "$AP_CONF" ]; then
    echo "# uptimeguard-agent: лог з часом обробки запиту в мс (%{ms}T) для агента UptimeGuard" > "$AP_CONF"
    if ! grep -rqsE "^[[:space:]]*LogFormat[[:space:]].*[[:space:]]uptimeguard[[:space:]]*$" /etc/apache2 /etc/httpd; then
      echo 'LogFormat "%h %l %u %t \"%r\" %>s %b \"%{Referer}i\" \"%{User-Agent}i\" %{ms}T" uptimeguard' >> "$AP_CONF"
    fi
    echo "CustomLog $AP_LOG uptimeguard" >> "$AP_CONF"
    command -v a2enconf >/dev/null 2>&1 && a2enconf -q uptimeguard-agent
    changed=1
  fi
  for f in $(site_files CustomLog "$AP_SITES"); do
    [ "$f" = "$AP_CONF" ] && continue
    grep -q "$MARK" "$f" && continue
    backup "$(readlink -f "$f")"
    sed -i -E "s|^([[:space:]]*)CustomLog[[:space:]].*$|&\n\1CustomLog $AP_LOG uptimeguard $MARK|" "$(readlink -f "$f")"
    changed=1
  done
  if [ "$changed" = 1 ]; then
    if ! apache_ctl configtest >/dev/null 2>&1; then
      apache_ctl configtest || true; rm -f "$AP_CONF"; restore_backup; die "configtest не пройшов, зміни скасовано"
    fi
    systemctl reload apache2 2>/dev/null || systemctl reload httpd
    say "Apache: додано формат логу uptimeguard (%{ms}T), перезавантажено"
  else
    say "Apache: формат логу вже налаштовано"
  fi
  touch "$AP_LOG"
  LOG=${LOG:-$AP_LOG}
}
apache_remove() {
  command -v a2disconf >/dev/null 2>&1 && a2disconf -q uptimeguard-agent 2>/dev/null || true
  rm -f "$AP_CONF"
  for f in $(grep -rl "$MARK" /etc/apache2 /etc/httpd 2>/dev/null || true); do sed -i "/$MARK/d" "$f"; done
  apache_ctl configtest >/dev/null 2>&1 && { systemctl reload apache2 2>/dev/null || systemctl reload httpd; } || true
}

if [ "$UNINSTALL" = 1 ]; then
  systemctl disable --now uptimeguard-agent 2>/dev/null || true
  rm -f "$UNIT"; systemctl daemon-reload
  command -v nginx >/dev/null 2>&1 && nginx_remove
  { command -v apache2ctl >/dev/null 2>&1 || command -v httpd >/dev/null 2>&1; } && apache_remove
  rm -rf "$DIR" "$ETC/agent.env"
  say "агента видалено; резервні копії конфігурацій лишились у $ETC/backup-* (якщо були)"
  exit 0
fi

[ -n "$SERVER" ] && [ -n "$KEY" ] && [ -n "$URL" ] || die "потрібні --server, --key і --url"

if ! command -v python3 >/dev/null 2>&1; then
  say "встановлюю python3"
  if command -v apt-get >/dev/null; then apt-get update -qq && apt-get install -y -qq python3
  elif command -v dnf >/dev/null; then dnf install -y -q python3
  elif command -v yum >/dev/null; then yum install -y -q python3
  else die "встановіть python3 вручну"; fi
fi

if [ -z "$LOG" ]; then
  detect_web
  case "$WEB" in nginx) nginx_setup ;; apache) apache_setup ;; *) die "--web має бути nginx або apache" ;; esac
fi

mkdir -p "$DIR" "$ETC"
curl -fsSL "$URL/api/agent/uptimeguard_agent.py" -o "$DIR/uptimeguard_agent.py.new" || die "не вдалося завантажити агента з $URL"
mv "$DIR/uptimeguard_agent.py.new" "$DIR/uptimeguard_agent.py"
umask 077
cat > "$ETC/agent.env" <<EOF
UG_API=$URL
UG_SERVER_ID=$SERVER
UG_KEY=$KEY
UG_LOG=$LOG
EOF
chmod 600 "$ETC/agent.env"
cat > "$UNIT" <<'EOF'
[Unit]
Description=UptimeGuard agent: access-лог + CPU/RAM -> UptimeGuard
After=network-online.target
Wants=network-online.target

[Service]
Environment=PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
EnvironmentFile=/etc/uptimeguard/agent.env
ExecStart=/usr/bin/env python3 /opt/uptimeguard/uptimeguard_agent.py --api ${UG_API} --server-id ${UG_SERVER_ID} --key ${UG_KEY} --log ${UG_LOG}
WorkingDirectory=/opt/uptimeguard
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable uptimeguard-agent >/dev/null 2>&1
systemctl restart uptimeguard-agent
sleep 3
if systemctl is-active --quiet uptimeguard-agent; then
  say "готово: служба uptimeguard-agent працює, лог $LOG -> $URL ($SERVER)"
  say "журнал: journalctl -u uptimeguard-agent -f    видалення: ... | sudo bash -s -- --uninstall"
else
  journalctl -u uptimeguard-agent -n 20 --no-pager || true
  die "служба не запустилась (журнал вище)"
fi
