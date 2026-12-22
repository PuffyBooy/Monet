import base64
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app import assets, config, cutout, db, transfer
from test_assets import bike
from test_users import passkeys  # noqa: F401
from test_users import Device

CUT = {"image": "UklGRg==", "width": 90, "height": 60, "color": "#d93b3b"}


def photo(size=(800, 600)) -> bytes:
    """Rotes Auto vor blauem Himmel, rechts klein eine Person."""
    image, data = Image.new("RGB", size, "#5b86b5"), io.BytesIO()
    ImageDraw.Draw(image).rectangle((100, 200, 499, 399), fill="#c8102e")
    ImageDraw.Draw(image).rectangle((700, 250, 729, 349), fill="#f0f0f0")
    image.save(data, "JPEG", quality=95)
    return data.getvalue()


@pytest.fixture
def model(monkeypatch):
    """Statt des Modells: alles, was nicht blau ist."""
    def mask(_, image):
        small = np.asarray(image.resize((1024, 1024)), np.float32)
        return (small[..., 2] < small[..., 0] + 5).astype(np.float32)
    monkeypatch.setattr(cutout, "_mask", mask)


def test_only_the_main_item_stays(model):
    cut = cutout._work("", photo())
    image = Image.open(io.BytesIO(base64.b64decode(cut["image"])))
    assert image.size == (cut["width"], cut["height"])
    assert abs(cut["width"] - 400) < 12 and abs(cut["height"] - 200) < 12
    r, g, b, a = image.convert("RGBA").getpixel((200, 100))
    assert r > 180 and b < 80 and a == 255
    red, green, blue = (int(cut["color"][i:i + 2], 16) for i in (1, 3, 5))
    assert red > 150 and red > 2 * max(green, blue)


def test_empty_picture_is_reported(model):
    data = io.BytesIO()
    Image.new("RGB", (400, 300), "#5b86b5").save(data, "JPEG")
    with pytest.raises(SystemExit) as stop:
        cutout._work("", data.getvalue())
    assert stop.value.code == cutout.NOTHING


def test_works_without_the_model(monkeypatch, tmp_path):
    db.enter(db.OWNER)
    monkeypatch.setattr(config, "CUTOUT_MODEL", tmp_path / "fehlt.onnx")
    bike()
    assert assets.listing()[0]["can_cut"] is False
    with pytest.raises(cutout.Unavailable, match="nicht eingerichtet"):
        cutout.cut(photo())


def test_broken_file_is_refused(monkeypatch, tmp_path):
    (tmp_path / "m.onnx").write_bytes(b"x")
    monkeypatch.setattr(config, "CUTOUT_MODEL", tmp_path / "m.onnx")
    with pytest.raises(cutout.Unavailable, match="anderes"):
        cutout.cut(b"kein Bild")


def test_photo_goes_with_the_item():
    db.enter(db.OWNER)
    aid = bike()
    assert assets.detail(aid)["photo"] is None and assets.photo(aid) is None
    first = assets.set_photo(aid, CUT)
    assert first == {k: CUT[k] for k in ("width", "height", "color")} | {"at": first["at"]}
    assert "UklG" not in str(assets.listing())
    assert assets.photo(aid) == "data:image/webp;base64,UklGRg=="
    data = transfer.export(db.OWNER)
    assets.remove(aid)
    assert not db.q("SELECT * FROM asset_photos")
    transfer.restore(data)
    assert assets.detail(aid)["photo"] == first


def test_photos_belong_to_one_person(monkeypatch):
    monkeypatch.setattr(cutout, "cut", lambda data: CUT)
    anna = Device("anna")
    anna.set_up("geheim")
    aid = anna.add("Motorrad")
    url = f"/assets/{aid}/photo"
    anna("GET", url, status=404)
    sent = anna.http.post("/api" + url, files={"file": ("a.jpg", photo(), "image/jpeg")}, headers={"origin": config.ORIGIN})
    assert sent.status_code == 200 and sent.json()["width"] == 90
    assert anna("GET", url)["image"].startswith("data:image/webp;base64,")
    Device("fremd")("GET", url, status=401)
    anna("DELETE", url)
    anna("GET", url, status=404)
