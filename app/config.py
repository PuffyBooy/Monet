"""Einstellungen aus der Umgebung."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
DOMAIN = os.environ.get("DOMAIN", "localhost")
ORIGIN = os.environ.get("ORIGIN") or f"https://{DOMAIN}"
SETUP_CODE = os.environ.get("SETUP_CODE", "")
KEY_FILE = Path(os.environ.get("KEY_FILE", str(DATA_DIR / "app.key")))
# Öffentliches GitHub-Repo, dessen Ordner plugins/ das Verzeichnis der Plugins ist.
PLUGINS_REPO = os.environ.get("PLUGINS_REPO", "PuffyBooy/Monet")
# Code-Plugins des Betreibers, ein Ordner je Plugin. Die App liest hier nur.
EXTENSIONS_DIR = Path(os.environ.get("EXTENSIONS_DIR", "./extensions"))
# Modell zum Freistellen von Fotos. Das Dockerfile lädt es. Ohne Datei bleibt es bei den Zeichnungen.
CUTOUT_MODEL = Path(os.environ.get("CUTOUT_MODEL", "./cutout.onnx"))
# Datum und Kennung des Stands, aus dem das Image gebaut wurde. install.sh setzt sie.
VERSION = os.environ.get("VERSION", "")
SYNC_MINUTES = int(os.environ.get("SYNC_MINUTES", "15"))
# Land für die Bankenliste, die Händlerzuordnung und die Suche nach Vergleichsangeboten.
COUNTRIES = {"AT": "Österreich", "DE": "Deutschland", "CH": "der Schweiz", "LI": "Liechtenstein", "LU": "Luxemburg"}
COUNTRY = os.environ.get("COUNTRY", "AT").upper()
COUNTRY_NAME = COUNTRIES.get(COUNTRY, COUNTRY)
# Beim Öffnen wird nur aktualisiert, wenn die letzte Abfrage älter ist als das hier.
OPEN_REFRESH_SECONDS = 60
SESSION_MAX_DAYS = 30
SESSION_IDLE_DAYS = 7
STEP_UP_SECONDS = 600
