"""Arbeit im Hintergrund, zum Beispiel Umsätze laden. Die App fragt nach, was läuft, und zeigt es an."""
import logging
import threading
from collections import Counter

from . import db

log = logging.getLogger("work")
_running = db.PerUser(Counter)
_lock = threading.Lock()
spawn = db.spawn


def start(name: str, job, *args) -> None:
    """name ist eine Kennung für die Oberfläche: bank oder prices."""
    running = _running()
    with _lock:
        running[name] += 1

    def run():
        try:
            job(*args)
        except db.Locked:
            log.info("%s abgebrochen, die Daten sind gesperrt", name)
        except Exception:
            log.exception("Arbeit im Hintergrund fehlgeschlagen: %s", name)
        finally:
            with _lock:
                running[name] -= 1
    spawn(run)


def running() -> list[str]:
    jobs = _running()
    with _lock:
        return sorted(name for name, n in jobs.items() if n > 0)
