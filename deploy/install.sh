#!/usr/bin/env bash
# Installiert oder aktualisiert die App. Ein zweiter Aufruf behält Daten, Schlüssel und Domain.
# Installs or updates the app. Running it again keeps data, key and domain.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
# Deutsch bei deutscher Systemsprache, sonst Englisch.
say() { case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) printf '%s' "$1" ;; *) printf '%s' "$2" ;; esac; }
fail() { say "$1" "$2"; echo; exit 1; }
docker compose version >/dev/null 2>&1 || fail "Docker mit Compose fehlt. Anleitung: https://docs.docker.com/engine/install/" "Docker with Compose is missing. Guide: https://docs.docker.com/engine/install/"

if [ ! -f .env ]; then
  domain="${1:-}"
  [ -n "$domain" ] || read -rp "$(say "Domain der App (zum Beispiel geld.example.com): " "Domain of the app (for example money.example.com): ")" domain
  [[ "$domain" =~ ^([a-z0-9-]+\.)+[a-z]{2,}$ ]] || fail "Das ist keine gültige Domain." "This is not a valid domain."
  read -rp "$(say "Land als Kürzel, zum Beispiel AT, DE oder CH [AT]: " "Country code, for example AT, DE or CH [AT]: ")" country || country=
  country="$(printf '%s' "${country:-AT}" | tr '[:lower:]' '[:upper:]')"
  [[ "$country" =~ ^[A-Z]{2}$ ]] || fail "Das ist kein gültiges Länderkürzel." "This is not a valid country code."
  profile=caddy
  read -rsp "$(say "Token für einen Cloudflare-Tunnel (leer lassen, wenn Port 80 und 443 von außen erreichbar sind): " "Cloudflare Tunnel token (leave empty if ports 80 and 443 are reachable from outside): ")" token || token=
  echo
  [[ "$token" =~ ^[A-Za-z0-9_=-]*$ ]] || fail "Das ist kein gültiges Token." "This is not a valid token."
  if [ -n "$token" ]; then
    profile=tunnel
  elif ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE ':(80|443)$'; then
    profile=
    say "Auf Port 80 oder 443 läuft schon ein Webserver. Leite dort $domain auf 127.0.0.1:8017 weiter." "A web server is already running on port 80 or 443. Forward $domain to 127.0.0.1:8017 there."
    echo
  fi
  printf 'DOMAIN=%s\nCOUNTRY=%s\nSETUP_CODE=%s\nCOMPOSE_PROFILES=%s\nTUNNEL_TOKEN=%s\n' "$domain" "$country" "$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)" "$profile" "$token" > .env
fi
# Der Schlüssel liegt außerhalb der Datenbank. Ohne ihn sind die gespeicherten Zugänge nicht lesbar.
[ -s app.key ] || head -c 32 /dev/urandom | base64 | tr '+/' '-_' > app.key
chmod 444 app.key  # Das Verzeichnis selbst ist nur für dich lesbar.
chmod 700 .
chmod -R a+rX ../extensions  # Code-Plugins liest die App als eigener Nutzer.

docker compose up -d --build
. ./.env
echo
say "Fertig. Zum Einrichten öffnen:" "Done. Open this to set up the app:"
echo " https://$DOMAIN/#$SETUP_CODE"
say "Nach der Einrichtung ist der Code wirkungslos." "The code stops working once the setup is complete."
echo
