#!/usr/bin/env bash
# Installiert oder aktualisiert die App. Ein zweiter Aufruf behält Daten, Schlüssel und Domain.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version >/dev/null 2>&1 || { echo "Docker mit Compose fehlt. Anleitung: https://docs.docker.com/engine/install/"; exit 1; }

if [ ! -f .env ]; then
  domain="${1:-}"
  [ -n "$domain" ] || read -rp "Domain der App (zum Beispiel geld.example.com): " domain
  [[ "$domain" =~ ^([a-z0-9-]+\.)+[a-z]{2,}$ ]] || { echo "Das ist keine gültige Domain."; exit 1; }
  read -rp "Land als Kürzel, zum Beispiel AT, DE oder CH [AT]: " country || country=
  country="$(printf '%s' "${country:-AT}" | tr '[:lower:]' '[:upper:]')"
  [[ "$country" =~ ^[A-Z]{2}$ ]] || { echo "Das ist kein gültiges Länderkürzel."; exit 1; }
  profile=caddy
  read -rsp "Token für einen Cloudflare-Tunnel (leer lassen, wenn Port 80 und 443 von außen erreichbar sind): " token || token=
  echo
  [[ "$token" =~ ^[A-Za-z0-9_=-]*$ ]] || { echo "Das ist kein gültiges Token."; exit 1; }
  if [ -n "$token" ]; then
    profile=tunnel
  elif ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE ':(80|443)$'; then
    profile=
    echo "Auf Port 80 oder 443 läuft schon ein Webserver. Leite dort $domain auf 127.0.0.1:8017 weiter."
  fi
  printf 'DOMAIN=%s\nCOUNTRY=%s\nSETUP_CODE=%s\nCOMPOSE_PROFILES=%s\nTUNNEL_TOKEN=%s\n' "$domain" "$country" "$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)" "$profile" "$token" > .env
fi
# Der Schlüssel liegt außerhalb der Datenbank. Ohne ihn sind die gespeicherten Zugänge nicht lesbar.
[ -s app.key ] || head -c 32 /dev/urandom | base64 | tr '+/' '-_' > app.key
chmod 444 app.key  # Das Verzeichnis selbst ist nur für dich lesbar.
chmod 700 .

docker compose up -d --build
. ./.env
echo
echo "Fertig. Zum Einrichten öffnen: https://$DOMAIN/#$SETUP_CODE"
echo "Nach der Einrichtung ist der Code wirkungslos."
