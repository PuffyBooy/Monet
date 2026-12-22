#!/usr/bin/env bash
# Richtet App und Website samt HTTPS ein. Jeder weitere Aufruf holt die neueste Version und behält alles andere.
# Sets up the app and the website with HTTPS. Running it again fetches the latest version and keeps everything else.
#
#   ./deploy/install.sh            einrichten oder aktualisieren / set up or update
#   ./deploy/install.sh --change   Domains, Land oder Tunnel ändern / change domains, country or tunnel
set -euo pipefail
cd "$(dirname "$0")"
umask 077
# Deutsch bei deutscher Systemsprache, sonst Englisch.
say() { case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) printf '%s\n' "$1" ;; *) printf '%s\n' "$2" ;; esac; }
fail() { say "$1" "$2" >&2; exit 1; }
# ask VARIABLE Deutsch Englisch: Enter behält den bisherigen Wert.
ask() {
  local answer old="${!1}"
  read -rp "$(say "$2" "$3")${old:+ [$old]}: " answer || answer=
  printf -v "$1" '%s' "${answer:-$old}"
}
is_domain() { [[ "$1" =~ ^([a-z0-9-]+\.)+[a-z]{2,}$ ]]; }
# listening PORT ...: Hört am Server schon jemand auf einem der Ports? Direkt vom Kernel, 0A heißt "wartet auf Verbindungen".
listening() { { cat /proc/net/tcp /proc/net/tcp6 2>/dev/null || true; } | awk '$4 == "0A" {print $2}' | grep -E ":($(printf '%04X|' "$@")none)\$" >/dev/null; }
is_on() { [[ ",$COMPOSE_PROFILES," == *",$1,"* ]]; }

change=
case "${1:-}" in
  "") ;;
  --change) change=1 ;;
  *) fail "Aufruf: ./deploy/install.sh oder ./deploy/install.sh --change" "Usage: ./deploy/install.sh or ./deploy/install.sh --change" ;;
esac

# Neueste Version holen und mit dem neuen Skript weitermachen.
if [ -f .env ] && [ -z "${MONET_FETCHED:-}" ] && git rev-parse '@{upstream}' >/dev/null 2>&1; then
  (umask 022; git pull --ff-only) || fail "Die neueste Version konnte nicht geholt werden. Es wurde nichts geändert." "Could not fetch the latest version. Nothing was changed."
  MONET_FETCHED=1 exec ./install.sh "$@"
fi

# Docker
root=
[ "$(id -u)" = 0 ] || root=sudo
if ! command -v docker >/dev/null; then
  answer=
  read -rp "$(say "Docker fehlt. Jetzt mit dem offiziellen Skript von get.docker.com installieren? [j/N] " "Docker is missing. Install it now with the official script from get.docker.com? [y/N] ")" answer || true
  [[ "$answer" =~ ^[jJyY] ]] || fail "Anleitung: https://docs.docker.com/engine/install/" "Guide: https://docs.docker.com/engine/install/"
  command -v curl >/dev/null || fail "Dafür fehlt curl: sudo apt install curl" "This needs curl: sudo apt install curl"
  installer="$(mktemp)"
  curl -fsSL https://get.docker.com -o "$installer"
  $root sh "$installer"
  rm -f "$installer"
fi
docker=(docker)
if ! docker info >/dev/null 2>&1; then
  docker=($root docker)
  "${docker[@]}" info >/dev/null || fail "Docker läuft nicht oder ist nicht erreichbar." "Docker is not running or cannot be reached."
fi
"${docker[@]}" compose version >/dev/null 2>&1 || fail "Docker Compose fehlt. Anleitung: https://docs.docker.com/compose/install/" "Docker Compose is missing. Guide: https://docs.docker.com/compose/install/"

# Einstellungen. Eigene Zeilen in .env bleiben erhalten.
DOMAIN='' SITE_DOMAIN='' COUNTRY=AT TUNNEL_TOKEN='' COMPOSE_PROFILES='' SETUP_CODE='' APP_PORT='' SITE_PORT=''
[ ! -f .env ] || . ./.env
if [ ! -f .env ] || [ -n "$change" ]; then
  ask DOMAIN "Adresse der App, zum Beispiel app.example.com" "Address of the app, for example app.example.com"
  is_domain "$DOMAIN" || fail "Das ist keine gültige Domain." "This is not a valid domain."
  ask SITE_DOMAIN "Adresse der Website, zum Beispiel example.com (- für keine Website)" "Address of the website, for example example.com (- for no website)"
  [ "$SITE_DOMAIN" != - ] || SITE_DOMAIN=
  [ -z "$SITE_DOMAIN" ] || is_domain "$SITE_DOMAIN" || fail "Das ist keine gültige Domain." "This is not a valid domain."
  [ "$SITE_DOMAIN" != "$DOMAIN" ] || fail "App und Website brauchen verschiedene Adressen." "The app and the website need different addresses."
  ask COUNTRY "Land als Kürzel, zum Beispiel AT, DE oder CH" "Country code, for example AT, DE or CH"
  COUNTRY="${COUNTRY^^}"
  [[ "$COUNTRY" =~ ^[A-Z]{2}$ ]] || fail "Das ist kein gültiges Länderkürzel." "This is not a valid country code."

  say "Sind Port 80 und 443 dieses Servers von außen erreichbar, drück einfach Enter." "If ports 80 and 443 of this server are reachable from outside, just press Enter."
  [ -z "$TUNNEL_TOKEN" ] || say "Enter behält den bisherigen Tunnel, - schaltet ihn ab." "Enter keeps the current tunnel, - turns it off."
  read -rsp "$(say "Sonst: Token für einen Cloudflare-Tunnel" "Otherwise: Cloudflare Tunnel token"): " token || token=
  echo
  [ "$token" != - ] || { token='' TUNNEL_TOKEN=''; }
  TUNNEL_TOKEN="${token:-$TUNNEL_TOKEN}"
  [[ "$TUNNEL_TOKEN" =~ ^[A-Za-z0-9_=-]*$ ]] || fail "Das ist kein gültiges Token." "This is not a valid token."

  web=caddy
  if [ -n "$TUNNEL_TOKEN" ]; then
    web=tunnel
  elif ! is_on caddy && listening 80 443; then
    web=  # Hier läuft schon ein anderer Webserver.
  fi
  # Interne Ports, nur auf diesem Server erreichbar. Belegte werden übersprungen, einmal gewählte bleiben.
  if [ -z "$APP_PORT" ]; then
    APP_PORT=8017
    [ -f .env ] || while listening "$APP_PORT"; do APP_PORT=$((APP_PORT + 1)); done
  fi
  if [ -z "$SITE_PORT" ]; then
    SITE_PORT=$((APP_PORT + 1))
    [ -f .env ] || while listening "$SITE_PORT"; do SITE_PORT=$((SITE_PORT + 1)); done
  fi
  COMPOSE_PROFILES="$web${SITE_DOMAIN:+${web:+,}website}"
  [ -n "$SETUP_CODE" ] || SETUP_CODE="$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)"
  {
    [ ! -f .env ] || grep -vE '^(DOMAIN|SITE_DOMAIN|COUNTRY|TUNNEL_TOKEN|COMPOSE_PROFILES|SETUP_CODE|APP_PORT|SITE_PORT)=' .env || true
    for name in DOMAIN SITE_DOMAIN COUNTRY TUNNEL_TOKEN COMPOSE_PROFILES SETUP_CODE APP_PORT SITE_PORT; do printf '%s=%s\n' "$name" "${!name}"; done
  } > .env.new
  mv .env.new .env
fi

# Der Schlüssel liegt außerhalb der Datenbank. Ohne ihn sind die gespeicherten Zugänge nicht lesbar.
[ -s app.key ] || head -c 32 /dev/urandom | base64 | tr '+/' '-_' > app.key
chmod 444 app.key  # Das Verzeichnis selbst ist nur für dich lesbar.
chmod 700 .
chmod -R a+rX ../extensions  # Code-Plugins liest die App als eigener Nutzer.

compose=("${docker[@]}" compose)
version="$(git log -1 --format='%cs %h' 2>/dev/null || true)"  # Steht in der App unter Verwaltung.
"${compose[@]}" build --pull --build-arg VERSION="$version" || "${compose[@]}" build --build-arg VERSION="$version"
"${compose[@]}" pull --ignore-buildable || say "Weiter mit den vorhandenen Images." "Continuing with the images already here."
# Neu anlegen, damit geänderte Dateien und abgeschaltete Dienste sicher übernommen werden.
"${compose[@]}" --profile caddy --profile tunnel --profile website rm -sf caddy tunnel website
"${compose[@]}" up -d --force-recreate

state=
for _ in $(seq 60); do
  state="$("${compose[@]}" exec -T app python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/api/state', timeout=4).read().decode())" 2>/dev/null)" && break
  sleep 1
done
[ -n "$state" ] || { "${compose[@]}" logs --tail 30 app; fail "Die App startet nicht. Oben steht das Protokoll." "The app does not start. See the log above."; }

echo
if is_on tunnel; then
  say "Trag im Cloudflare-Tunnel diese Ziele ein:" "Enter these targets in the Cloudflare Tunnel:"
  echo "  $DOMAIN -> http://app:8000"
  [ -z "$SITE_DOMAIN" ] || echo "  $SITE_DOMAIN -> http://website:8080"
elif ! is_on caddy; then
  say "Auf Port 80 oder 443 läuft schon ein anderer Webserver. An ihm wurde nichts geändert." "Another web server already runs on port 80 or 443. Nothing was changed there."
  say "Er muss mit HTTPS hierher weiterleiten. Ist es Caddy, füg das in sein Caddyfile ein und lade es neu:" "It has to forward here with HTTPS. If it is Caddy, add this to its Caddyfile and reload it:"
  printf '\n%s {\n\theader Strict-Transport-Security "max-age=31536000"\n\tencode zstd gzip\n\treverse_proxy 127.0.0.1:%s\n}\n' "$DOMAIN" "${APP_PORT:-8017}"
  [ -z "$SITE_DOMAIN" ] || printf '%s {\n\tencode zstd gzip\n\treverse_proxy 127.0.0.1:%s\n}\n' "$SITE_DOMAIN" "${SITE_PORT:-8018}"
  echo
  say "Bis dahin sind die Adressen in der folgenden Prüfung nicht erreichbar." "Until then the addresses in the following check cannot be reached."
fi

# Ist alles von außen da? Das Zertifikat braucht beim ersten Mal etwas Zeit.
reachable() { for _ in $(seq "$2"); do curl -fsS -o /dev/null --max-time 5 "$1" 2>/dev/null && return; sleep 3; done; return 1; }
if command -v curl >/dev/null; then
  say "Prüfe die Adressen …" "Checking the addresses …"
  for url in "https://$DOMAIN/healthz" ${SITE_DOMAIN:+"https://$SITE_DOMAIN/"}; do
    host="${url#https://}" host="${host%%/*}"
    if ! getent ahosts "$host" >/dev/null; then
      say "  ✗ $host: Der DNS-Eintrag fehlt noch oder ist noch nicht überall angekommen." "  ✗ $host: The DNS record is missing or has not spread yet."
    elif reachable "$url" 15; then
      say "  ✓ $host" "  ✓ $host"
    else
      say "  ✗ $host: Von hier noch nicht erreichbar. Prüfe den DNS-Eintrag und die Weiterleitung. Zu Hause sperren manche Router den Aufruf von innen, teste dann mit dem Handy ohne WLAN." "  ✗ $host: Not reachable from here yet. Check the DNS record and the forwarding. At home some routers block this from inside, so try your phone without Wi-Fi."
    fi
  done
fi

echo
if [[ "$state" == *'"setup":false'* ]]; then
  say "Fertig. Zum Einrichten öffnen, der Code gilt nur bis dahin:" "Done. Open this to set up the app, the code only works until then:"
  echo "  https://$DOMAIN/#$SETUP_CODE"
else
  say "Fertig, alles ist auf dem neuesten Stand: https://$DOMAIN" "Done, everything is up to date: https://$DOMAIN"
fi
