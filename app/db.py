"""SQLite-Zugriff, Schema und verschlüsselte Ablage.

Jeder Nutzer hat eine eigene Datei. Alle Zugriffe gelten für den Nutzer, der mit enter() oder as_user()
gewählt ist. Ohne Nutzer gibt es einen Fehler, nie die Daten von jemand anderem.
Die Anmeldungen aller Nutzer liegen getrennt davon in login.db.

Alle Dateien sind mit SQLCipher verschlüsselt, jede mit einem eigenen Schlüssel. Die Schlüssel der Nutzer liegen in
login.db, und login.db öffnet nur der App-Schlüssel, der außerhalb des Datenordners liegt. Er muss am Server bleiben,
damit der Abgleich auch läuft, wenn niemand angemeldet ist.

Wer das nicht will, wählt die strenge Verschlüsselung: Dann gibt es den Schlüssel am Server nur noch verpackt, einmal
mit dem Datenpasswort, einmal mit dem Rettungsschlüssel und einmal je angemeldetem Gerät mit dessen Cookie.
"""
import contextvars
import hashlib
import json
import os
import secrets
import threading
import time
from contextlib import contextmanager, suppress
from datetime import date, timedelta
from pathlib import Path

import sqlcipher3 as sqlite3
from cryptography.fernet import Fernet

from . import config

OWNER = 1
IDLE_SECONDS = 900
LOGIN_SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, handle TEXT NOT NULL, key TEXT, lock TEXT, totp TEXT,
  totp_last INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys(
  id TEXT PRIMARY KEY, user INTEGER NOT NULL, public_key BLOB NOT NULL, sign_count INTEGER NOT NULL,
  name TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS recovery(hash TEXT PRIMARY KEY, user INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  hash TEXT PRIMARY KEY, user INTEGER NOT NULL, created INTEGER NOT NULL, seen INTEGER NOT NULL, strong_at INTEGER NOT NULL,
  key TEXT);
CREATE TABLE IF NOT EXISTS invites(
  id INTEGER PRIMARY KEY AUTOINCREMENT, hash TEXT NOT NULL UNIQUE, name TEXT NOT NULL, user INTEGER, until INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS apps(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user INTEGER NOT NULL, client TEXT NOT NULL, name TEXT NOT NULL, host TEXT NOT NULL,
  write INTEGER NOT NULL, created INTEGER NOT NULL, seen INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS app_tokens(
  hash TEXT PRIMARY KEY, app INTEGER NOT NULL, user INTEGER NOT NULL, kind TEXT NOT NULL, until INTEGER NOT NULL, used INTEGER, key TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, de TEXT NOT NULL, en TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS consents(
  user INTEGER NOT NULL, kind TEXT NOT NULL, document INTEGER NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(user, kind, document));
CREATE TABLE IF NOT EXISTS profiles(user INTEGER PRIMARY KEY, name TEXT NOT NULL, picture TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS friends(
  user INTEGER NOT NULL, friend INTEGER NOT NULL, show TEXT NOT NULL, since INTEGER NOT NULL, PRIMARY KEY(user, friend));
CREATE TABLE IF NOT EXISTS shared(
  user INTEGER NOT NULL, friend INTEGER NOT NULL, data TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(user, friend));
CREATE TABLE IF NOT EXISTS friend_links(hash TEXT PRIMARY KEY, user INTEGER NOT NULL, show TEXT NOT NULL, until INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, user INTEGER NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS errors(
  id TEXT PRIMARY KEY, level TEXT NOT NULL, text TEXT NOT NULL, kind TEXT NOT NULL, place TEXT NOT NULL, count INTEGER NOT NULL,
  first INTEGER NOT NULL, last INTEGER NOT NULL);
"""
# Später dazugekommene Spalten. open: hat sich selbst registriert. empty: war beim letzten Sperren ohne Einträge.
# allow: Anbindungen, die der Besitzer für diesen Nutzer freigeschaltet hat, mit Beistrich getrennt.
# blocked: vom Besitzer gesperrt, die Daten bleiben.
LOGIN_COLUMNS = {"open": "INTEGER NOT NULL DEFAULT 0", "empty": "INTEGER NOT NULL DEFAULT 0", "allow": "TEXT NOT NULL DEFAULT ''",
                 "blocked": "INTEGER NOT NULL DEFAULT 0"}
APP_TABLES = ("apps", "app_tokens")
# So groß darf die Datei von jemandem werden, der sich selbst registriert hat.
OPEN_PAGES = 50 * 1024 * 1024 // 4096
CONTENT = ("accounts", "positions", "tx", "assets", "goals")
SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, cash REAL NOT NULL DEFAULT 0, as_of INTEGER,
  status TEXT NOT NULL DEFAULT 'file', message TEXT, kind TEXT NOT NULL DEFAULT 'broker');
CREATE TABLE IF NOT EXISTS instruments(
  isin TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'stock', symbol TEXT);
CREATE TABLE IF NOT EXISTS positions(
  account TEXT NOT NULL, isin TEXT NOT NULL, qty REAL NOT NULL, cost REAL,
  PRIMARY KEY(account, isin));
CREATE TABLE IF NOT EXISTS prices(
  isin TEXT PRIMARY KEY, price REAL NOT NULL, prev REAL, ts INTEGER NOT NULL, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS closes(isin TEXT, day TEXT, close REAL NOT NULL, PRIMARY KEY(isin, day));
CREATE TABLE IF NOT EXISTS month_closes(isin TEXT, month TEXT, close REAL NOT NULL, PRIMARY KEY(isin, month));
CREATE TABLE IF NOT EXISTS trades(
  id INTEGER PRIMARY KEY, account TEXT NOT NULL, day TEXT NOT NULL, isin TEXT NOT NULL,
  qty REAL NOT NULL, price REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cash_days(account TEXT, day TEXT, balance REAL NOT NULL, PRIMARY KEY(account, day));
CREATE TABLE IF NOT EXISTS snapshots(ts INTEGER PRIMARY KEY, value REAL NOT NULL, invested REAL NOT NULL);
CREATE TABLE IF NOT EXISTS assets(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, details TEXT NOT NULL,
  bought TEXT NOT NULL, price REAL NOT NULL, created INTEGER NOT NULL, estimate TEXT, tried INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS asset_values(
  asset INTEGER NOT NULL, day TEXT NOT NULL, value REAL NOT NULL, source TEXT NOT NULL, PRIMARY KEY(asset, day));
CREATE TABLE IF NOT EXISTS asset_photos(
  asset INTEGER PRIMARY KEY, image TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, color TEXT, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS tx(
  id TEXT PRIMARY KEY, account TEXT NOT NULL, day TEXT NOT NULL, amount REAL NOT NULL, name TEXT NOT NULL, key TEXT NOT NULL,
  note TEXT NOT NULL, mcc TEXT NOT NULL, category TEXT NOT NULL, source TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS tx_day ON tx(day);
CREATE INDEX IF NOT EXISTS tx_key ON tx(key);
CREATE TABLE IF NOT EXISTS dividends(isin TEXT, day TEXT, amount REAL NOT NULL, PRIMARY KEY(isin, day));
CREATE TABLE IF NOT EXISTS held(day TEXT, isin TEXT, qty REAL NOT NULL, PRIMARY KEY(day, isin));
CREATE TABLE IF NOT EXISTS account_days(
  account TEXT, day TEXT, cash REAL NOT NULL, titles REAL NOT NULL, PRIMARY KEY(account, day));
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, target REAL NOT NULL, source TEXT NOT NULL, saved REAL NOT NULL,
  monthly REAL NOT NULL, rate REAL NOT NULL, due TEXT, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS goal_saved(goal INTEGER NOT NULL, day TEXT NOT NULL, amount REAL NOT NULL, PRIMARY KEY(goal, day));
CREATE TABLE IF NOT EXISTS goal_photos(
  goal INTEGER PRIMARY KEY, image TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, color TEXT, cut INTEGER NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(month TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analyses(
  id INTEGER PRIMARY KEY, thread INTEGER NOT NULL, question TEXT NOT NULL, created INTEGER NOT NULL, data TEXT);
CREATE TABLE IF NOT EXISTS rules(key TEXT PRIMARY KEY, category TEXT NOT NULL, source TEXT NOT NULL);
"""
# steps: Beträge über dem Mindestbetrag. parts: welches Geld bei source='pick' zählt. Beides als JSON, siehe goals.py.
# auto: 1 rechnet die Rendite aus den Wertpapieren, 0 nimmt rate. NULL steht bei Zielen aus der Zeit davor.
GOAL_COLUMNS = {"steps": "TEXT NOT NULL DEFAULT '[]'", "parts": "TEXT NOT NULL DEFAULT '[]'", "auto": "INTEGER"}


class Locked(RuntimeError):
    """Streng verschlüsselt und gerade kein Gerät angemeldet, das den Schlüssel mitbringt."""


class Store:
    """Eine Datenbankdatei mit eigener Verbindung und eigener Sperre."""

    def __init__(self, path: Path, schema: str, key: str, pages: int = 0):
        self.lock, self.used = threading.RLock(), time.time()
        _encrypt_file(path, key)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        os.chmod(path, 0o600)
        self.conn.execute(f"PRAGMA key=\"x'{key}'\"")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        if pages:
            self.conn.execute(f"PRAGMA max_page_count={pages}")
        self.conn.executescript(schema)

    def add_columns(self, table: str, columns: dict[str, str]) -> "Store":
        """Ergänzt Spalten, die es in älteren Versionen noch nicht gab."""
        known = {c["name"] for c in self.q(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in known:
                self.q(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        return self

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def q(self, sql: str, *args) -> list[sqlite3.Row]:
        with self.lock:
            self.used = time.time()
            return self.conn.execute(sql, args).fetchall()

    def one(self, sql: str, *args) -> sqlite3.Row | None:
        rows = self.q(sql, *args)
        return rows[0] if rows else None

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        with self.lock:
            self.conn.executemany(sql, rows)

    @contextmanager
    def tx(self):
        """Alles oder nichts: ein Import darf nie halb in der Datenbank landen."""
        with self.lock:
            if self.conn.in_transaction:
                yield
                return
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                # Ist die Datei voll, hat SQLite schon selbst abgebrochen.
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")

    def copy_to(self, target: Path) -> None:
        if not target.exists():
            self.q("VACUUM INTO ?", str(target))
            os.chmod(target, 0o600)


def _write_copy(path: Path, key: str | None, new_key: str) -> Path:
    """Schreibt daneben eine Kopie mit neuem Schlüssel. Ohne key war die Datei unverschlüsselt."""
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    if key:
        conn.execute(f"PRAGMA key=\"x'{key}'\"")
    conn.execute(f"ATTACH ? AS new KEY \"x'{new_key}'\"", (str(new),))
    conn.execute("SELECT sqlcipher_export('new')").fetchall()
    conn.execute("DETACH new")
    conn.close()
    os.chmod(new, 0o600)
    return new


def _take_copy(path: Path) -> None:
    for end in ("-wal", "-shm"):
        Path(f"{path}{end}").unlink(missing_ok=True)
    os.replace(path.with_suffix(".new"), path)


def _encrypt_file(path: Path, key: str) -> None:
    """Die ersten Versionen haben unverschlüsselt gespeichert. Solche Dateien werden beim Öffnen umgewandelt."""
    if path.exists():
        with path.open("rb") as f:
            plain = f.read(16) == b"SQLite format 3\0"
        if plain:
            _write_copy(path, None, key)
            _take_copy(path)


login: Store
_stores: dict[int, Store] = {}
_stores_lock = threading.RLock()
_user: contextvars.ContextVar[int | None] = contextvars.ContextVar("user", default=None)
_fernet: Fernet | None = None


def init() -> None:
    global login, _fernet
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not config.KEY_FILE.exists():
        fd = os.open(config.KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
    app_key = config.KEY_FILE.read_bytes().strip()
    _fernet = Fernet(app_key)
    login = Store(config.DATA_DIR / "login.db", LOGIN_SCHEMA, hashlib.sha256(b"login.db:" + app_key).hexdigest())
    login.add_columns("users", LOGIN_COLUMNS)
    login.q("INSERT OR IGNORE INTO users(id,name,handle,key,created) VALUES(?,'','owner',?,?)", OWNER, new_key(), int(time.time()))
    _adopt_old_login()


def _adopt_old_login() -> None:
    """In den ersten Versionen gab es nur einen Nutzer, seine Anmeldung lag bei den Daten."""
    # "Nur mit Login" gibt es erst seit login.db. Dann ist hier nichts zu tun, und der Schlüssel fehlt beim Start.
    if strict(OWNER):
        return
    with as_user(OWNER):
        if not one("SELECT 1 FROM sqlite_master WHERE name='passkeys'"):
            return
        with login.tx():
            login.executemany("INSERT OR IGNORE INTO passkeys VALUES(?,?,?,?,?,?)",
                              [(r["id"], OWNER, r["public_key"], r["sign_count"], r["name"], r["created"]) for r in q("SELECT * FROM passkeys")])
            login.executemany("INSERT OR IGNORE INTO recovery VALUES(?,?)", [(r["hash"], OWNER) for r in q("SELECT * FROM recovery")])
            login.q("UPDATE users SET totp=?, totp_last=? WHERE id=?", get("totp"), get("totp_last", 0), OWNER)
        key = decrypt(login.one("SELECT key FROM users WHERE id=?", OWNER)["key"])
        for old in (config.DATA_DIR / "backup").glob("*.db"):
            _encrypt_file(old, key)
        with tx():
            put("welcome", True)
            for table in ("passkeys", "recovery", "sessions"):
                q(f"DROP TABLE IF EXISTS {table}")
            for key in ("ready", "totp", "totp_last"):
                delete(key)


def close() -> None:
    with _stores_lock:
        for store in _stores.values():
            store.close()
        _stores.clear()
    login.close()


# --- Nutzer ----------------------------------------------------------------------

def enter(user: int | None) -> None:
    """Ab jetzt gelten alle Zugriffe dieser Anfrage für den Nutzer."""
    _user.set(user)


@contextmanager
def as_user(user: int):
    token = _user.set(user)
    try:
        yield
    finally:
        _user.reset(token)


def current() -> int:
    user = _user.get()
    if user is None:
        raise RuntimeError("Kein Nutzer gewählt")
    return user


def new_key() -> str:
    """Schlüssel für die Datei eines neuen Nutzers, selbst wieder verschlüsselt."""
    return encrypt(secrets.token_hex(32))


def users() -> list[int]:
    return [r["id"] for r in login.q("SELECT id FROM users ORDER BY id")]


def spawn(target, *args) -> None:
    """Startet einen Thread, der für denselben Nutzer weiterarbeitet."""
    threading.Thread(target=contextvars.copy_context().run, args=(target, *args), daemon=True).start()


class PerUser:
    """Ein Wert im Arbeitsspeicher, den jeder Nutzer für sich hat. Ein Aufruf liefert den des aktuellen Nutzers."""
    _all: list["PerUser"] = []

    def __init__(self, make):
        self.make, self.values = make, {}
        PerUser._all.append(self)

    def __call__(self):
        with _stores_lock:
            return self.values.setdefault(current(), self.make())

    @classmethod
    def forget(cls, user: int | None = None) -> None:
        for item in cls._all:
            item.values.clear() if user is None else item.values.pop(user, None)


def _path(user: int) -> Path:
    return config.DATA_DIR / ("monet.db" if user == OWNER else f"user-{user}.db")


def size(user: int) -> int:
    """Wie viel Platz jemand belegt, ohne Sicherungen."""
    path = _path(user)
    return path.stat().st_size if path.exists() else 0


def _open(path: Path, key: str, pages: int) -> Store:
    return Store(path, SCHEMA, key, pages).add_columns("goals", GOAL_COLUMNS)


def _store() -> Store:
    user = current()
    with _stores_lock:
        if user not in _stores:
            # Wer gelöscht ist, bekommt keine neue Datei, auch wenn im Hintergrund noch etwas läuft.
            row = login.one("SELECT key, open FROM users WHERE id=?", user)
            if not row:
                raise RuntimeError("Diesen Nutzer gibt es nicht")
            if not row["key"]:
                raise Locked("Die Daten sind gesperrt")
            _stores[user] = _open(_path(user), decrypt(row["key"]), row["open"] * OPEN_PAGES)
        return _stores[user]


def remove_user(user: int) -> None:
    """Löscht Anmeldung, Daten und die Sicherungen davon."""
    if user == OWNER:
        raise ValueError("Der Besitzer bleibt")
    with _stores_lock:
        with login.tx():
            for table in ("passkeys", "recovery", "sessions", "invites", "consents", "profiles", "friends", "shared", "friend_links", "events", *APP_TABLES):
                login.q(f"DELETE FROM {table} WHERE user=?", user)
            for table in ("friends", "shared"):
                login.q(f"DELETE FROM {table} WHERE friend=?", user)
            login.q("DELETE FROM users WHERE id=?", user)
        if store := _stores.pop(user, None):
            store.close()
        for end in ("", "-wal", "-shm"):
            Path(f"{_path(user)}{end}").unlink(missing_ok=True)
        _path(user).with_suffix(".new").unlink(missing_ok=True)
        for old in (config.DATA_DIR / "backup").glob(f"*-{_path(user).name}"):
            old.unlink()
        PerUser.forget(user)


# --- Strenge Verschlüsselung -------------------------------------------------------

def strict(user: int) -> bool:
    return login.one("SELECT key FROM users WHERE id=?", user)["key"] is None


def unlock(user: int, key: str) -> None:
    """Öffnet die Datei mit dem Schlüssel, den ein angemeldetes Gerät mitbringt."""
    with _stores_lock:
        if user in _stores:
            return
        path, pages = _path(user), login.one("SELECT open FROM users WHERE id=?", user)["open"] * OPEN_PAGES
        try:
            store = _open(path, key, pages)
        except sqlite3.DatabaseError:
            # Der Server ist genau zwischen Schlüsselwechsel und Dateitausch stehen geblieben.
            if not path.with_suffix(".new").exists():
                raise
            _take_copy(path)
            store = _open(path, key, pages)
        _stores[user] = store
        login.q("UPDATE users SET empty=0 WHERE id=? AND empty=1", user)


def change_key(user: int, key: str, new: str, save) -> None:
    """Neuer Schlüssel für die Datei. save() trägt ihn in login.db ein.

    Alte Sicherungen verschwinden, weil der alte Schlüssel noch in Sicherungen von login.db steht.
    """
    with _stores_lock:
        if store := _stores.pop(user, None):
            store.close()
        path = _path(user)
        _write_copy(path, key, new)
        with login.tx():
            save()
        _take_copy(path)
        for old in (config.DATA_DIR / "backup").glob(f"*-{path.name}"):
            old.unlink()
        unlock(user, new)


def lock(user: int) -> None:
    with _stores_lock:
        if user in _stores and strict(user):
            login.q("UPDATE users SET empty=? WHERE id=?", not _has_content(_stores[user]), user)
            _stores.pop(user).close()


def _has_content(store: Store) -> bool:
    return any(store.one(f"SELECT 1 FROM {table} LIMIT 1") for table in CONTENT)


def is_empty(user: int) -> bool:
    """Ob ein Konto ohne Einträge ist. Bei strenger Verschlüsselung gilt der Stand vom letzten Sperren."""
    if strict(user):
        return bool(login.one("SELECT empty FROM users WHERE id=?", user)["empty"])
    with as_user(user):
        return not _has_content(_store())


def lock_idle() -> None:
    """Der Schlüssel bleibt nur im Speicher, solange die App benutzt wird."""
    with _stores_lock:
        for user in [u for u, store in _stores.items() if store.used < time.time() - IDLE_SECONDS]:
            lock(user)


# --- Daten des aktuellen Nutzers ---------------------------------------------------

def q(sql: str, *args) -> list[sqlite3.Row]:
    return _store().q(sql, *args)


def executemany(sql: str, rows: list[tuple]) -> None:
    _store().executemany(sql, rows)


def one(sql: str, *args) -> sqlite3.Row | None:
    return _store().one(sql, *args)


def tx():
    return _store().tx()


def get(key: str, default=None):
    row = one("SELECT value FROM kv WHERE key=?", key)
    return json.loads(row["value"]) if row else default


def put(key: str, value) -> None:
    q("INSERT INTO kv VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))


def delete(key: str) -> None:
    q("DELETE FROM kv WHERE key=?", key)


def encrypt(value) -> str:
    return _fernet.encrypt(json.dumps(value).encode()).decode()


def decrypt(token: str):
    return json.loads(_fernet.decrypt(token.encode()))


def put_secret(key: str, value) -> None:
    put(key, encrypt(value))


def get_secret(key: str):
    token = get(key)
    return decrypt(token) if token else None


def backup_user() -> None:
    folder = config.DATA_DIR / "backup"
    folder.mkdir(exist_ok=True, mode=0o700)
    _store().copy_to(folder / f"{date.today().isoformat()}-{_path(current()).name}")


def backup(keep: int = 14) -> None:
    """Tägliche Kopie aller Datenbanken neben den Originalen."""
    folder = config.DATA_DIR / "backup"
    folder.mkdir(exist_ok=True, mode=0o700)
    today = date.today().isoformat()
    login.copy_to(folder / f"{today}-login.db")
    for user in users():
        with as_user(user), suppress(Locked):
            backup_user()
    limit = (date.today() - timedelta(days=keep)).isoformat()
    for f in folder.glob("*.db"):
        if f.stem[:10] < limit:
            f.unlink()
