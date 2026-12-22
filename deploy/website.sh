#!/usr/bin/env bash
# Stellt die Website aus site/ neben die App, unter eigener Adresse: ./deploy/website.sh example.com
# Puts the website from site/ next to the app, at its own address. "off" removes it again.
# Nach git pull noch einmal ohne Adresse aufrufen, dann ist auch die Website neu. Run it again after git pull.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
say() { case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in de*) printf '%s\n' "$1" ;; *) printf '%s\n' "$2" ;; esac; }
fail() { say "$1" "$2"; exit 1; }
[ -f .env ] || fail "Installiere zuerst die App mit ./deploy/install.sh." "Install the app first with ./deploy/install.sh."
. ./.env
site="${1:-${SITE_DOMAIN:-}}"
[ -n "$site" ] || fail "Aufruf: ./deploy/website.sh example.com" "Usage: ./deploy/website.sh example.com"
profiles="$(printf '%s' "${COMPOSE_PROFILES:-}" | tr ',' '\n' | grep -vx website | paste -sd, - || true)"
save() { { grep -vE '^(SITE_DOMAIN|COMPOSE_PROFILES)=' .env; printf 'COMPOSE_PROFILES=%s\n' "$1"; [ -z "$2" ] || printf 'SITE_DOMAIN=%s\n' "$2"; } > .env.new; mv .env.new .env; }

if [ "$site" = off ]; then
  docker compose --profile website rm -sf website
  save "$profiles" ""
  docker compose up -d
  say "Die Website ist abgeschaltet." "The website is switched off."
  exit
fi
[[ "$site" =~ ^([a-z0-9-]+\.)+[a-z]{2,}$ ]] || fail "Das ist keine gültige Domain." "This is not a valid domain."
[ "$site" != "$DOMAIN" ] || fail "Die Website braucht eine andere Adresse als die App ($DOMAIN)." "The website needs a different address than the app ($DOMAIN)."
save "${profiles:+$profiles,}website" "$site"
docker compose up -d --build
docker compose restart website
case ",$profiles," in
  *,caddy,*) docker compose restart caddy
    say "Fertig: https://$site. Der A-Eintrag dieser Adresse muss wie bei der App auf diesen Server zeigen." "Done: https://$site. Its A record must point to this server, like the one of the app." ;;
  *,tunnel,*) say "Fertig. Trag im Cloudflare-Tunnel noch $site mit dem Ziel http://website:8080 ein." "Done. In the Cloudflare Tunnel, add $site with the target http://website:8080." ;;
  *) say "Fertig. Leite $site in deinem Webserver mit HTTPS auf 127.0.0.1:8018 weiter." "Done. In your web server, forward $site with HTTPS to 127.0.0.1:8018." ;;
esac
