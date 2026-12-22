from types import SimpleNamespace as NS

from app import db, logos


def test_logo_is_stored_once_and_color_is_found(monkeypatch):
    calls = []

    def get(url, **k):
        calls.append(url)
        text = '<svg><path fill="#fff"/><path fill="#76B900"/><path fill="#111"/></svg>'
        return NS(ok="US67066G1040" in url, text=text, content=text.encode())
    monkeypatch.setattr(logos.requests, "get", get)
    for i in ("US67066G1040", "XF000XRP0018", "../../etc/x"):
        db.q("INSERT INTO positions(account,isin,qty) VALUES('tr',?,1)", i)
    logos.refresh()
    logos.refresh()
    assert logos.known() == {"US67066G1040": "#76b900"} and len(calls) == 2
    assert logos.path("US67066G1040").exists()


def test_grey_logo_has_no_color():
    assert logos.color('<svg fill="#000"><path fill="#fefefe"/></svg>') is None
