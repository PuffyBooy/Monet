"""Was der Betreiber in der Verwaltung über seine Installation sieht. Finanzdaten anderer kommen hier nie vor."""
import contextlib
import shutil
import time
from pathlib import Path

from . import config, db, errors, extensions, journal

STARTED = int(time.time())


def _size(files) -> int:
    total = 0
    for f in files:
        # Dateien können verschwinden, während gezählt wird.
        with contextlib.suppress(FileNotFoundError):
            total += f.stat().st_size
    return total


def _files(folder: Path, pattern: str = "*") -> list[Path]:
    return [f for f in folder.glob(pattern) if f.is_file()]


def _backup() -> dict:
    """login.db gehört zu jeder täglichen Sicherung. Mit „Nur mit Login“ kommen die Daten eines Nutzers nur dazu, wenn er die App öffnet.

    Darum steht extra dabei, wann die Daten des Besitzers zuletzt gesichert wurden.
    """
    folder = config.DATA_DIR / "backup"
    done, own = sorted(_files(folder, "*-login.db")), sorted(_files(folder, "*-monet.db"))
    at = lambda files: int(files[-1].stat().st_mtime) if files else None
    return {"at": at(done), "own": at(own), "days": len(done)}


def overview() -> dict:
    disk, backup = shutil.disk_usage(config.DATA_DIR), config.DATA_DIR / "backup"
    return {
        "version": config.VERSION, "started": STARTED, "backup": _backup(),
        "space": {"data": _size(_files(config.DATA_DIR)), "backup": _size(_files(backup)), "free": disk.free, "total": disk.total},
        "sizes": {user: db.size(user) for user in db.users()},
        "extensions": extensions.listing(True), "errors": errors.listing(), "log": journal.recent(),
    }
