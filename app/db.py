"""SQLite-Zugriff, Schema und verschlüsselte Ablage."""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, timedelta

from cryptography.fernet import Fernet

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys(
  id TEXT PRIMARY KEY, public_key BLOB NOT NULL, sign_count INTEGER NOT NULL,
  name TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS recovery(hash TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sessions(
  hash TEXT PRIMARY KEY, created INTEGER NOT NULL, seen INTEGER NOT NULL, strong_at INTEGER NOT NULL);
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
CREATE TABLE IF NOT EXISTS tx(
  id TEXT PRIMARY KEY, account TEXT NOT NULL, day TEXT NOT NULL, amount REAL NOT NULL, name TEXT NOT NULL, key TEXT NOT NULL,
  note TEXT NOT NULL, mcc TEXT NOT NULL, category TEXT NOT NULL, source TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS tx_day ON tx(day);
CREATE INDEX IF NOT EXISTS tx_key ON tx(key);
CREATE TABLE IF NOT EXISTS dividends(isin TEXT, day TEXT, amount REAL NOT NULL, PRIMARY KEY(isin, day));
CREATE TABLE IF NOT EXISTS held(day TEXT, isin TEXT, qty REAL NOT NULL, PRIMARY KEY(day, isin));
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, target REAL NOT NULL, source TEXT NOT NULL, saved REAL NOT NULL,
  monthly REAL NOT NULL, rate REAL NOT NULL, due TEXT, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(month TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rules(key TEXT PRIMARY KEY, category TEXT NOT NULL, source TEXT NOT NULL);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_fernet: Fernet | None = None


def init() -> None:
    global _conn, _fernet
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not config.KEY_FILE.exists():
        fd = os.open(config.KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
    _fernet = Fernet(config.KEY_FILE.read_bytes().strip())
    path = config.DATA_DIR / "monet.db"
    _conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    os.chmod(path, 0o600)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.executescript(SCHEMA)


def close() -> None:
    global _conn
    if _conn:
        _conn.close()
        _conn = None


def q(sql: str, *args) -> list[sqlite3.Row]:
    with _lock:
        return _conn.execute(sql, args).fetchall()


def executemany(sql: str, rows: list[tuple]) -> None:
    with _lock:
        _conn.executemany(sql, rows)


def one(sql: str, *args) -> sqlite3.Row | None:
    rows = q(sql, *args)
    return rows[0] if rows else None


@contextmanager
def tx():
    """Alles oder nichts: ein Import darf nie halb in der Datenbank landen."""
    with _lock:
        if _conn.in_transaction:
            yield
            return
        _conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            _conn.execute("ROLLBACK")
            raise
        _conn.execute("COMMIT")


def get(key: str, default=None):
    row = one("SELECT value FROM kv WHERE key=?", key)
    return json.loads(row["value"]) if row else default


def put(key: str, value) -> None:
    q("INSERT INTO kv VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))


def delete(key: str) -> None:
    q("DELETE FROM kv WHERE key=?", key)


def put_secret(key: str, value) -> None:
    put(key, _fernet.encrypt(json.dumps(value).encode()).decode())


def get_secret(key: str):
    token = get(key)
    return json.loads(_fernet.decrypt(token.encode())) if token else None


def backup(keep: int = 14) -> None:
    """Tägliche Kopie der Datenbank neben dem Original."""
    folder = config.DATA_DIR / "backup"
    folder.mkdir(exist_ok=True, mode=0o700)
    target = folder / f"{date.today().isoformat()}.db"
    if not target.exists():
        q("VACUUM INTO ?", str(target))
        os.chmod(target, 0o600)
    limit = (date.today() - timedelta(days=keep)).isoformat()
    for f in folder.glob("*.db"):
        if f.stem < limit:
            f.unlink()
