<div align="center">

<img src="app/static/icon.png" width="96" alt="Monet-Symbol">

# Monet

**Dein ganzes Geld auf einen Blick, auf deinem eigenen Server.**

Depot, Girokonten, Ausgaben, Sparziele und Sachwerte in einer Web-App, die sich selbst aktualisiert.

[![Tests](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml/badge.svg)](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-3fd8cc)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3fd8cc)

[Funktionen](#funktionen) · [Installieren](#installieren) · [Welche Banken gehen?](#welche-konten-gehen) · [Sicherheit](#sicherheit) · [English](#english)

</div>

![Übersicht am Laptop](docs/laptop.png)

![Übersicht, Alltag, Depot, Analyse und Tagesrückblick am iPhone](docs/iphone.png)

<sub>Alle Zahlen in den Bildern sind frei erfunden.</sub>

## Funktionen

- **Übersicht**: Gesamtvermögen mit Verlauf, Tagesergebnis, Gewinn seit Kauf und Verteilung.
- **Alltag**: Ausgaben je Woche und Monat, automatische Kategorien, Budgets, erkannte Fixkosten und Bargeld.
- **Depot**: alle Positionen mit Logo, Kursverlauf und Käufen, dazu ein Kalender für Dividenden und Sparpläne.
- **Analyse**: Verteilung nach Firma, Art, Branche, Land und Konto. X-Ray zeigt, wie viel von einer Firma über ETFs dazukommt.
- **Tagesrückblick**: Gewinner, Verlierer und der Vergleich mit DAX und S&P 500, für jeden Handelstag seit dem ersten Kauf.
- **Sparziele**: Fortschritt und Prognose mit einstellbarer Sparrate.
- **Sachwerte**: Motorrad, Uhr oder Technik mit geschätztem Wert und Wertverlust.
- **Monatsrückblick**: eine kurze Zusammenfassung deines Monats, auf Wunsch per KI geschrieben.

Die App läuft im Browser und lässt sich am iPhone und auf Android wie eine App auf den Startbildschirm legen. Die Oberfläche ist auf Deutsch.

## Welche Konten gehen?

| Quelle | Wie | Aktualisierung |
|---|---|---|
| Trade Republic | Anmeldung in der App, über das inoffizielle Projekt [pytr](https://github.com/pytr-org/pytr) | alle 15 Minuten und beim Öffnen |
| Girokonten bei vielen europäischen Banken | [Enable Banking](https://enablebanking.com), eigene Anmeldung dort nötig | alle 6 Stunden und beim Öffnen |
| DADAT | Export des Depotbestands | Kurse automatisch, Bestand nach neuem Export |
| Jedes andere Depot | [Liste deiner Käufe](#eigene-liste) als CSV | Kurse automatisch, Käufe nach neuem Import |
| Sachwerte und Bargeld | in der App eintragen | Schätzung auf Wunsch per KI |

## Installieren

Du brauchst einen Linux-Server mit [Docker](https://docs.docker.com/engine/install/) und eine Domain. Passkeys funktionieren nicht mit einer reinen IP-Adresse.

1. Zeige mit der Domain (A-Eintrag) auf deinen Server und gib die Ports 80 und 443 frei.
2. Hol den Code und starte die Installation:

   ```bash
   git clone https://github.com/PuffyBooy/Monet.git
   cd Monet
   ./deploy/install.sh
   ```

   Das Skript fragt nach Domain und Land und kümmert sich um HTTPS.
3. Öffne die angezeigte Adresse, scanne den QR-Code mit einer Authenticator-App und lege deinen Passkey an.
4. Verbinde in den Einstellungen deine Konten oder lies eine Datei ein.
5. Für die KI-Funktionen: Lege in der [Claude Console](https://platform.claude.com) einen API-Schlüssel an, setze dort ein Ausgabenlimit und trage den Schlüssel in den Einstellungen ein. Das verwendete Modell setzt voraus, dass Anfragen dort 30 Tage gespeichert werden. Ohne Schlüssel läuft alles andere normal.

### Zu Hause ohne offene Ports

Mit eigener öffentlicher IPv4-Adresse leitest du am Router die Ports 80 und 443 auf den Server weiter. Wechselt die Adresse, muss ein DynDNS-Dienst den A-Eintrag nachführen.

Ohne eigene Adresse nimm einen Cloudflare-Tunnel: Domain zu Cloudflare umziehen, unter Zero Trust einen Tunnel anlegen, als Ziel `http://app:8000` eintragen und das Token bei der Installation angeben. Dabei läuft der Verkehr entschlüsselt über Cloudflare.

### Hinter einem anderen Webserver

Läuft am Server schon ein Webserver, leite die Domain mit HTTPS auf `127.0.0.1:8017` weiter.

### Erst einmal ausprobieren

```bash
python3 tools/beispiel.py > beispiel.json
```

Die Datei enthält ein erfundenes Depot samt Ausgaben. Lies sie in den Einstellungen unter „Bestand aus Datei“ ein. Nimm dafür eine Testinstallation, denn die Beispieldaten mischen sich sonst mit deinen echten.

## Eigene Liste

Für jedes Depot ohne direkte Anbindung reicht eine CSV-Datei mit einer Zeile je Kauf. Ein Verkauf hat eine negative Stückzahl, der Kurs ist in Euro.

```csv
Datum;ISIN;Name;Art;Stück;Kurs;Konto
02.01.2026;IE00B4L5Y983;MSCI World;ETF;10;105,20;Mein Depot
15.03.2026;DE0007164600;SAP;Aktie;3;212,50;Mein Depot
```

`Art` ist Aktie, ETF, Krypto oder Anleihe. `Name`, `Art` und `Konto` dürfen fehlen. Ein neuer Import ersetzt die Käufe der Konten, die in der Datei stehen.

## Sicherheit

- Anmeldung mit Passkey und zusätzlich einem Einmalcode. Es gibt kein Passwort.
- Alle Verbindungen lesen nur. Die App kann nichts kaufen, verkaufen oder überweisen.
- Die PIN von Trade Republic wird nie gespeichert. Zugänge liegen verschlüsselt in der Datenbank, der Schlüssel getrennt davon.
- Der Browser lädt nichts von fremden Adressen, und es gibt keine Statistik oder Werbung.
- Jede Installation ist für eine Person gedacht. Für weitere Personen installierst du sie ein zweites Mal.

Was den Server verlässt:

| Ziel | Was |
|---|---|
| Trade Republic, Enable Banking | die Anmeldung an deinen eigenen Konten |
| Yahoo Finance, iShares, Logos von Trade Republic | Abfragen zu Wertpapieren, ohne Stückzahlen |
| Claude, nur mit eigenem Schlüssel | Kategorien: nur Händlernamen. Sachwerte: nur Angaben zum Gegenstand. Monatsrückblick: Summen je Kategorie, größte Händler, Depotzahlen und Sparziele, ohne Personennamen, Kontonummern und Verwendungszwecke. Abschaltbar. |

Eine Lücke gefunden? Melde sie bitte über [Security Advisories](https://github.com/PuffyBooy/Monet/security/advisories/new) und nicht als öffentliches Issue.

## Betrieb

| Aufgabe | Befehl |
|---|---|
| Aktualisieren | `git pull && ./deploy/install.sh` |
| Protokoll ansehen | `docker compose logs -f app` im Ordner `deploy` |
| Anmeldung zurücksetzen | `docker compose exec app python -m app.cli reset-login` im Ordner `deploy` |
| Sicherung kopieren | `docker compose cp app:/data/backup ./backup` im Ordner `deploy` |

Die App sichert die Datenbank täglich und behält 14 Tage. Bewahre `app.key` und `.env` getrennt von der Sicherung auf.

Das Land steht als `COUNTRY` in `deploy/.env`. Es bestimmt, welche Banken zur Auswahl stehen und wo nach Vergleichspreisen für Sachwerte gesucht wird. Uhrzeiten gelten in mitteleuropäischer Zeit.

## Entwickeln

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest
DOMAIN=localhost ORIGIN=http://localhost:8000 SETUP_CODE=test uvicorn app.main:app
```

Danach `http://localhost:8000/#test` öffnen. Server: Python mit FastAPI und SQLite. Oberfläche: JavaScript ohne Framework und ohne Build-Schritt.

Fehler und Ideen sind als [Issue](https://github.com/PuffyBooy/Monet/issues) willkommen. Bitte nie echte Kontodaten in Issues oder Tests posten.

## Gut zu wissen

Monet ist ein privates Projekt und steht in keiner Verbindung zu Trade Republic, Enable Banking, Yahoo, iShares oder einer Bank. Der Zugang zu Trade Republic und die Kurse von Yahoo sind inoffiziell. Sie können jederzeit ausfallen, und ob du sie nach den Bedingungen der Anbieter nutzen darfst, musst du selbst prüfen. Alle Zahlen sind ohne Gewähr und keine Anlageberatung.

## English

Monet is a self-hosted net worth dashboard for one person: brokerage, bank accounts, spending, savings goals and physical assets in one place, updated automatically. It connects to Trade Republic (unofficial) and to many European banks through Enable Banking, and imports any other portfolio from a CSV file. Sign-in uses a passkey plus a one-time code. The interface is in German. To install, point a domain at a Linux server with Docker and run `./deploy/install.sh`.

## Lizenz

[MIT](LICENSE). Verwendete Bausteine und ihre Lizenzen stehen in [THIRD_PARTY.md](THIRD_PARTY.md).
