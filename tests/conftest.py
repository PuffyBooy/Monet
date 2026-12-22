import pytest

from app import auth, config, db, engine, quotes, traderepublic


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "KEY_FILE", tmp_path / "app.key")
    monkeypatch.setattr(config, "SETUP_CODE", "geheim")
    monkeypatch.setattr(quotes, "_get", lambda *a, **k: (_ for _ in ()).throw(OSError("kein Netz im Test")))
    traderepublic._pending = None
    auth._flows.clear()
    auth._failures.clear()
    db.init()
    yield
    db.close()
