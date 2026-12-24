<div align="center">

[English](README.md) · **Deutsch**

<img src="docs/logo.png" width="96" alt="Monet-Symbol">

# Monet

**Dein ganzes Geld auf einen Blick, auf deinem eigenen Server.**

Depot, Girokonten, Ausgaben, Sparziele und Sachwerte in einer Web-App, die sich selbst aktualisiert.

[![Tests](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml/badge.svg)](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-3fd8cc)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3fd8cc)

[Funktionen](#funktionen) · [Installieren](#installieren) · [Welche Banken gehen?](#welche-konten-gehen) · [Sicherheit](#sicherheit)

</div>

![Übersicht am Laptop](docs/de/laptop.png)

![Übersicht, Alltag, Depot, Analyse, Tagesrückblick und Freunde am iPhone](docs/de/iphone.png)

<sub>Alle Zahlen in den Bildern sind frei erfunden.</sub>

## Funktionen

- **Übersicht**: Gesamtvermögen mit Verlauf in Euro oder Prozent, von einem Tag bis zu allen Jahren, Tagesergebnis, Gewinn seit Kauf und Verteilung.
- **Alltag**: Ausgaben je Woche und Monat, automatische Kategorien, Budgets, erkannte Fixkosten und Bargeld.
- **Depot**: alle Positionen mit kleiner Kurve, Kursverlauf und Käufen, dazu ein Kalender für Dividenden und Sparpläne.
- **Analyse**: Verteilung nach Firma, Art, Branche, Land und Konto. X-Ray zeigt als Ring, wie viel von einer Firma über ETFs dazukommt.
- **Frag deine Zahlen**: Stell in eigenen Worten Fragen zu Depot, Risiko, Ausgaben oder Sparzielen. Claude liest nach und rechnet, und die App prüft jeden Betrag der Antwort gegen deine Daten.
- **Tagesrückblick**: ein Gemälde passend zum Tag, ein trockener Spruch und ein echtes Zitat, dann Gewinner, Verlierer und der Vergleich mit DAX und S&P 500, für jeden Handelstag seit dem ersten Kauf.
- **Wochenrückblick**: jeden Sonntag ein neues Gemälde mit einer Pappel je Handelstag, je höher, desto besser lief er. Dazu Gewinner, Verlierer, Ausgaben und was als Nächstes ansteht.
- **Sparziele**: ein Foto, das sich beim Sparen mit Farbe füllt, Mindest- und Wunschbetrag mit dem, was noch fehlt, der bisherige Verlauf und eine Prognose. Du wählst, welche Konten zählen, auch nur Cash, Wertpapiere oder ein fester Betrag, und Sachwerte samt Wertverlust. Eine Hochrechnung zeigt einen guten, mittleren und schlechten Fall. Sie rechnet jeden ETF, jede Aktie und jede Kryptowährung einzeln mit Kursen aus bis zu 20 Jahren, frühere Gewinne zählen dabei nur wenig. Die App sagt dir, wenn zwei Ziele dasselbe Geld mitzählen.
- **Sachwerte**: Motorrad, Uhr oder Technik mit geschätztem Wert und Wertverlust. Schreib der KI dazu, was sich geändert hat, und sie schätzt neu. Mit einem Foto stellt die App den Gegenstand frei, direkt am eigenen Server.
- **Mehrere Nutzer**: Lade deine Familie ein, jeder mit eigenem Login und getrennten, verschlüsselten Daten.
- **Freunde**: Vergleicht eure Rendite als Kurven, Boxkampf oder wöchentliche Regatta. Du bestimmst für jeden Freund, ob er Prozente, Beträge, die Namen deiner Aktien oder nichts sieht.
- **Connector für Claude**: Frag Claude oder eine andere KI-App nach deinen Finanzen, oder lass dir etwas eintragen.
- **Plugins**: Farben, Importe für weitere Depots, Händler mit Kategorie und zusätzliche Zahlen, mit einem Klick hinzugefügt.
- **Monatsrückblick**: eine kurze Zusammenfassung deines Monats, auf Wunsch per KI geschrieben.

Die App läuft im Browser und lässt sich am iPhone und auf Android wie eine App auf den Startbildschirm legen. Die Oberfläche gibt es auf Deutsch und Englisch. Sie richtet sich nach dem Browser und lässt sich in den Einstellungen umstellen. Hell und Dunkel folgen deinem Gerät. Jeder Bereich hat einen eigenen gemalten Hintergrund, der sich langsam bewegt. Verlangt dein Gerät weniger Bewegung, hält er still.

## Welche Konten gehen?

| Quelle | Wie | Aktualisierung |
|---|---|---|
| Trade Republic | Anmeldung in der App, über das inoffizielle Projekt [pytr](https://github.com/pytr-org/pytr) | alle 15 Minuten und beim Öffnen |
| Girokonten bei vielen europäischen Banken | [Enable Banking](https://enablebanking.com), eigene Anmeldung dort nötig | alle 6 Stunden und beim Öffnen |
| George (Erste Bank, Sparkasse), Bank Austria | CSV-Export deiner Umsätze | nach neuem Import |
| Andere Banken | ebenso, wenn die Spalten ähnlich heißen | nach neuem Import |
| DADAT | Export des Depotbestands oder selbst eintragen | Kurse automatisch, Bestand nach neuem Export |
| Jedes andere Depot | Bestand selbst eintragen oder [Liste deiner Käufe](#eigene-liste) als CSV | Kurse automatisch, Käufe nach neuem Import |
| Scalable Capital | CSV-Export der Transaktionen, mit einem [Plugin](#plugins) | Kurse automatisch, Käufe nach neuem Import |
| Sachwerte und Bargeld | in der App eintragen | Schätzung auf Wunsch per KI, jede Woche neu |

## Installieren

Du brauchst einen Linux-Server und eine Domain. Passkeys funktionieren nicht mit einer reinen IP-Adresse. Ein einziges Skript richtet alles ein, auch Docker, falls es fehlt.

1. Zeige mit der Domain (A-Eintrag) auf deinen Server und gib die Ports 80 und 443 frei. App und öffentliche [Website](site) brauchen je eine eigene Adresse, zum Beispiel `app.example.com` und `example.com`. Die Website ist freiwillig.
2. Hol den Code und starte die Installation:

   ```bash
   git clone https://github.com/PuffyBooy/Monet.git
   cd Monet
   ./deploy/install.sh
   ```

   Das Skript fragt nach den Adressen und dem Land, kümmert sich um HTTPS und prüft am Schluss, ob alles erreichbar ist.
3. Öffne die angezeigte Adresse, scanne den QR-Code mit einer Authenticator-App und lege deinen Passkey an.
4. Wähle ein Datenpasswort, oder lass den Server von selbst aktualisieren. Den Unterschied erklärt [Sicherheit](#sicherheit).
5. Verbinde in den Einstellungen deine Konten oder lies eine Datei ein.
6. Für die KI-Funktionen: Lege in der [Claude Console](https://platform.claude.com) einen API-Schlüssel an, setze dort ein Ausgabenlimit und trage den Schlüssel in den Einstellungen ein. Das verwendete Modell setzt voraus, dass Anfragen dort 30 Tage gespeichert werden. Ohne Schlüssel läuft alles andere normal.

### Zu Hause ohne offene Ports

Mit eigener öffentlicher IPv4-Adresse leitest du am Router die Ports 80 und 443 auf den Server weiter. Wechselt die Adresse, muss ein DynDNS-Dienst den A-Eintrag nachführen.

Ohne eigene Adresse nimm einen Cloudflare-Tunnel: Domain zu Cloudflare umziehen, unter Zero Trust einen Tunnel anlegen, als Ziel der App `http://app:8000` und der Website `http://website:8080` eintragen und das Token bei der Installation angeben. Dabei läuft der Verkehr entschlüsselt über Cloudflare.

### Hinter einem anderen Webserver

Läuft auf Port 80 oder 443 schon ein anderer Webserver, lässt ihn das Skript in Ruhe und zeigt dir den passenden Eintrag dafür. Die App hört dann auf `127.0.0.1:8017` und die Website auf `127.0.0.1:8018`, oder auf den nächsten freien Ports. Die App nutzt höchstens 2 GB Arbeitsspeicher, und mehr als ein paar hundert MB nur für die Sekunden, in denen sie ein Foto freistellt. Ändern kannst du die Grenze mit einer Zeile wie `MEMORY=3g` in `deploy/.env`.

### Erst einmal ausprobieren

```bash
python3 tools/example.py de > example.json
```

Die Datei enthält ein erfundenes Depot samt Ausgaben. Lies sie in den Einstellungen unter „Bestand aus Datei“ ein. Nimm dafür eine Testinstallation, denn die Beispieldaten mischen sich sonst mit deinen echten.

## Eigene Liste

Für jedes Depot ohne direkte Anbindung reicht eine CSV-Datei mit einer Zeile je Kauf. Ein Verkauf hat eine negative Stückzahl, der Kurs ist in Euro.

```csv
Datum;ISIN;Name;Art;Stück;Kurs;Konto
02.01.2026;IE00B4L5Y983;MSCI World;ETF;10;105,20;Mein Depot
15.03.2026;DE0007164600;SAP;Aktie;3;212,50;Mein Depot
```

`Art` ist Aktie, ETF, Krypto oder Anleihe. `Name`, `Art` und `Konto` dürfen fehlen. Die englischen Spaltennamen `Date`, `Type`, `Shares`, `Price` und `Account` gehen auch, dann mit Zahlen wie `1,234.50`. Ein neuer Import ersetzt die Käufe der Konten, die in der Datei stehen.

Du kannst den Bestand auch selbst eintragen: **Depot → Depot ohne Verbindung hinzufügen**, dann ISIN, Stückzahl und Einstandskurs. Fehlt der Kauftag, rechnet der Verlauf die Zeit davor mit dem Bestand vom ersten Tag. Monet schreibt das unter die Kurve.

## Kontoauszug als Datei

Lade in deinem Online-Banking die Umsätze als CSV herunter und unter **Einstellungen → Girokonto per Datei** hoch. Beim ersten Mal gibst du auch den Kontostand an, denn er steht nicht in der Datei. Danach reicht ab und zu ein neuer Export. Umsätze, die schon da sind, zählen nicht doppelt, und der Kontostand läuft mit.

Die Formate von George und Bank Austria folgen öffentlichen Beispielen, nicht einer offiziellen Beschreibung. Vergleiche das Ergebnis bitte mit deiner Bank.

## Sicherheit

- Anmeldung mit Passkey und zusätzlich einem Einmalcode. Es gibt kein Passwort.
- Alle Verbindungen lesen nur. Die App kann nichts kaufen, verkaufen oder überweisen.
- Die PIN von Trade Republic wird nie gespeichert. Zugänge sind in der Datenbank noch einmal extra verschlüsselt, der Schlüssel liegt getrennt davon.
- Der Browser lädt nichts von fremden Adressen, und es gibt keine Statistik oder Werbung.
- Die ganze Datenbank ist verschlüsselt, mit einem eigenen Schlüssel für jeden Nutzer. Eine gestohlene Festplatte oder Sicherung ist ohne `app.key` wertlos.
- Jeder Nutzer entscheidet, wer diesen Schlüssel hat:
  - **Automatisch**, erst nach Bestätigung einer Warnung: Der Server kann die Daten entschlüsseln und aktualisiert alle 15 Minuten, auch wenn niemand angemeldet ist. Wer vollen Zugriff auf den Server hat, kommt an die Daten.
  - **Nur mit Login** (Voreinstellung): Der Schlüssel öffnet sich mit deinem eigenen Datenpasswort und bleibt nur im Speicher, solange du die App benutzt und bis zu 15 Minuten danach. Aktualisiert wird, während die App offen ist. Gehen Datenpasswort und Rettungsschlüssel verloren, sind die Daten weg.

Was den Server verlässt:

| Ziel | Was |
|---|---|
| Trade Republic, Enable Banking | die Anmeldung an deinen eigenen Konten |
| Yahoo Finance, iShares, Markenfarben von Trade Republic | Abfragen zu Wertpapieren, ohne Stückzahlen |
| GitHub | nur wenn du die Plugin-Seite öffnest oder ein Plugin per Link lädst, ohne Daten von dir |
| Claude, nur mit eigenem Schlüssel | Kategorien: nur Händlernamen. Sachwerte: nur Angaben zum Gegenstand. Monatsrückblick: Summen je Kategorie, größte Händler, Depotzahlen und Sparziele, abschaltbar. Eigene Fragen in der Analyse: die Frage und die dafür nachgelesenen Zahlen, auch einzelne Umsätze. Nie Personennamen, Kontonummern oder Verwendungszwecke. |

Eine App, die du über den Connector verbindest, bekommt, was sie abfragt, und gibt es an ihren eigenen Anbieter weiter. Mehr dazu unter [Claude und andere KI-Apps](#claude-und-andere-ki-apps).

Unter **Einstellungen → Deine Daten** kann jeder alle seine Daten als Datei herunterladen und sein Konto löschen.

Eine Lücke gefunden? Melde sie bitte über [Security Advisories](https://github.com/PuffyBooy/Monet/security/advisories/new) und nicht als öffentliches Issue.

## Mehrere Nutzer

Eine Installation reicht für eine Familie oder einen Freundeskreis. Wer sie einrichtet, ist der Besitzer und lädt andere unter **Einstellungen → Verwaltung → Nutzer** ein. Die Einladung ist ein Link, der sieben Tage und nur einmal gilt.

Jeder hat einen eigenen Login, eine eigene verschlüsselte Datenbank und eigene Zugänge zu Trade Republic, Enable Banking und KI. Nichts davon wird geteilt, außer jemand will es selbst, und der Besitzer sieht die Daten der anderen in der App nicht. Er kann Nutzer sperren und löschen und einen neuen Login-Link schicken, wenn jemand sein Gerät verliert.

Die Bankverbindung und die Anmeldung bei Trade Republic gehen zuerst nur für den Besitzer. Alle anderen lesen Dateien ein. Ein Tipp auf den Namen zeigt die **Freigaben**, dort schaltet der Besitzer beides für einzelne Personen ein. Der Grund: Ruft dein Server Bankdaten für andere ab, brauchst du dafür vielleicht eine Erlaubnis als Kontoinformationsdienst. Die Zustimmung der Nutzer ersetzt sie nicht. Kläre das bitte vorher.

### Verwaltung

Nur der Besitzer sieht sie, unter **Einstellungen → Verwaltung** oder direkt unter `/admin`:

- **Übersicht**: Nutzer, Speicherplatz, letzte Sicherung und Fehler. Von einem Fehler speichert die App nur Art und Stelle im Code, nie Beträge oder Namen.
- **Nutzer**: einladen, freigeben, sperren, löschen, neuer Login. Gesperrte kommen nicht mehr hinein, ihre Daten bleiben.
- **System**: Registrierung, Rechtstexte, Version und Code-Plugins.
- **Protokoll**: wer sich wann angemeldet hat und was geändert wurde, 90 Tage lang, ohne IP-Adressen.

Finanzdaten der anderen kommen dort nicht vor. Heikle Schritte verlangen noch einmal den Passkey, wenn die letzte Bestätigung länger als zehn Minuten her ist.

### Freunde

Zwei Nutzer können ihre Depots vergleichen, wenn beide zustimmen. Einer schickt einen Link, der andere öffnet ihn, und jeder bestimmt, was der andere sieht: Rendite in Prozent, Beträge in Euro, die Namen der Aktien oder nichts. Voreingestellt wird nichts geteilt. Einzahlungen zählen nicht als Gewinn. Alltag, Konten und Sachwerte sieht nie jemand.

Geteilte Werte liegen außerhalb der verschlüsselten Datenbanken, weil ein Freund deine nicht öffnen kann. Sie sind darum nicht durch dein Datenpasswort geschützt und werden gelöscht, sobald du das Teilen ausschaltest.

### Andere sich registrieren lassen

Ohne Einladung kommt niemand herein. Unter **Einstellungen → Verwaltung → System** kann der Besitzer die App öffnen, zum Beispiel für eine geschlossene Alpha:

1. Datenschutz, Nutzungsbedingungen und Impressum hinterlegen. Für alle drei gibt es Entwürfe auf Deutsch und Englisch. Sie sind nicht rechtlich geprüft und haben Stellen, die du ausfüllen musst.
2. **Mit Code** wählen und den Link an die Testpersonen schicken. **Für alle** öffnet die App für jeden im Internet.

Neue Nutzer beginnen nur mit dem Depot und schalten Alltag, Sachwerte und Freunde unter **Einstellungen → Bereiche** dazu. Beim Besitzer ist alles an.

Bei der Registrierung stimmt man den Texten zu. Die App speichert, welcher Fassung jemand wann zugestimmt hat, und fragt nach einer Änderung noch einmal. Wer sich selbst registriert, bekommt 50 MB Platz, die Zahl der Plätze ist begrenzt, und leere, unbenutzte Konten verschwinden nach einer Woche. Auch die KI und den Connector kann der Besitzer für andere abschalten.

Speichern andere ihre Finanzdaten bei dir, bist du nach der DSGVO dafür verantwortlich.

## Claude und andere KI-Apps

Monet hat einen eingebauten Connector für das [Model Context Protocol](https://modelcontextprotocol.io) (MCP). Danach kannst du zum Beispiel fragen: „Was habe ich diesen Monat für Lebensmittel ausgegeben, verglichen mit dem letzten?“ oder sagen: „Trag 12 Euro bar fürs Mittagessen ein.“

1. In Claude die [Connectors](https://claude.ai/customize/connectors) öffnen und einen eigenen Connector hinzufügen.
2. Die Adresse `https://deine-domain/mcp` eintragen. Sie steht auch in den Einstellungen von Monet.
3. Verbinden, wie gewohnt bei Monet anmelden und auswählen, was die App darf:
   - **Nur lesen**: beantwortet Fragen und ändert nichts.
   - **Lesen und eintragen**: ändert auch Barzahlungen, Kategorien, Budgets, Sparziele und Sachwerte, alles nur in Monet. Kaufen, verkaufen oder überweisen geht nicht.

Für Claude Code: `claude mcp add --transport http monet https://deine-domain/mcp`. Andere Apps mit MCP verwenden dieselbe Adresse, wenn sie OAuth mit dynamischer Registrierung können.

Jeder Nutzer verbindet seine eigenen Apps, und eine App erreicht nur die Daten des Nutzers, der sie verbunden hat. Passkey, Einmalcode und Passwörter sieht sie nie. Trennen kannst du sie jederzeit in den Einstellungen. Bei der Verschlüsselung „Nur mit Login“ hat eine verbundene App einen eigenen Schlüssel und kann deine Daten auch öffnen, wenn du nicht da bist. Wechselst du diese Einstellung, werden alle Apps getrennt.

Für Claude im Web und am Handy muss Monet aus dem Internet erreichbar sein.

## Plugins

Unter **Einstellungen → Plugins** fügst du mit einem Klick etwas hinzu: Farben, Importe für weitere Depots, Händler mit ihrer Kategorie und Kacheln für die Übersicht. Jeder Nutzer wählt seine eigenen.

Plugins sind reine Datendateien ohne Code. Die Liste kommt aus dem [Ordner plugins](plugins) in diesem Repository, und jedes wird vor der Aufnahme geprüft. Eigene lädst du als Datei oder über einen Link zu GitHub. Wie du eines baust und teilst, steht in der [Anleitung](plugins/README.md).

Es gibt auch Plugins mit Code. Sie können alles, was die App kann. Darum installiert sie nur, wer den Server betreibt, als Ordner in [extensions](extensions). Jeder Nutzer schaltet sie für sich ein. Mehr dazu in der [Anleitung für Code-Plugins](extensions/README.md).

Der Import für Scalable Capital folgt einem Beispiel aus einem Nutzerforum und keiner offiziellen Beschreibung. Vergleiche das Ergebnis bitte mit deinem Depot.

Für eine Liste aus einem anderen öffentlichen Repository setzt du `PLUGINS_REPO=name/repository` in `deploy/.env`.

## Betrieb

| Aufgabe | Befehl |
|---|---|
| Aktualisieren | `./deploy/install.sh` |
| Domains, Land oder Tunnel ändern | `./deploy/install.sh --change` |
| Protokoll ansehen | `docker compose logs -f app` im Ordner `deploy` |
| Anmeldung des Besitzers zurücksetzen | `docker compose exec app python -m app.cli reset-login` im Ordner `deploy` |
| Sicherung kopieren | `docker compose cp app:/data/backup ./backup` im Ordner `deploy` |

Die App sichert die Datenbanken täglich und verschlüsselt und behält 14 Tage. Bewahre `app.key` und `.env` getrennt von der Sicherung auf.

Das Land steht als `COUNTRY` in `deploy/.env`. Es bestimmt, welche Banken zur Auswahl stehen und wo nach Vergleichspreisen für Sachwerte gesucht wird. Uhrzeiten gelten in mitteleuropäischer Zeit.

## Entwickeln

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest
DOMAIN=localhost ORIGIN=http://localhost:8000 SETUP_CODE=test uvicorn app.main:app
```

Danach `http://localhost:8000/#test` öffnen. Server: Python mit FastAPI und SQLite. Oberfläche: JavaScript ohne Framework und ohne Build-Schritt. Englische Texte stehen in `app/static/en.js`, ein Test meldet fehlende Übersetzungen.

Fehler und Ideen sind als [Issue](https://github.com/PuffyBooy/Monet/issues) willkommen. Bitte nie echte Kontodaten in Issues oder Tests posten.

## Gut zu wissen

Monet ist ein privates Projekt und steht in keiner Verbindung zu Trade Republic, Enable Banking, Yahoo, iShares oder einer Bank. Der Zugang zu Trade Republic und die Kurse von Yahoo sind inoffiziell. Sie können jederzeit ausfallen, und ob du sie nach den Bedingungen der Anbieter nutzen darfst, musst du selbst prüfen. Alle Zahlen sind ohne Gewähr und keine Anlageberatung.

## Lizenz

[MIT](LICENSE). Verwendete Bausteine und ihre Lizenzen stehen in [THIRD_PARTY.md](THIRD_PARTY.md).
