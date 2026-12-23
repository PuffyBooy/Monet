"""Stellt den Gegenstand auf einem Foto frei. Alles läuft am eigenen Server, das Foto geht an niemanden.

Das Modell braucht kurz fast 1 GB Arbeitsspeicher. Darum rechnet ein eigener Prozess, der danach wieder weg ist, immer nur
einer auf einmal. Wird der Speicher knapp, trifft es ihn und nicht die App.
"""
import io
import json
import os
import subprocess
import sys
import threading
from contextlib import suppress
from pathlib import Path

from . import config

SIDE, SEEN, NOTHING = 900, 1024, 3
MAX_PIXELS = 4000 * 4000
_one = threading.Lock()


class Unavailable(Exception):
    pass


class Nothing(Unavailable):
    """Auf dem Foto ist kein einzelner Gegenstand."""


def ready() -> bool:
    return config.CUTOUT_MODEL.is_file()


def cut(photo: bytes) -> dict:
    """Liefert image (WebP, Base64), width, height und color, die kräftigste Farbe des Gegenstands."""
    if not ready():
        raise Unavailable("Auf diesem Server ist das Freistellen von Fotos nicht eingerichtet.")
    return _run(photo, str(config.CUTOUT_MODEL.resolve()))


def keep(photo: bytes) -> dict:
    """Wie cut(), aber mit dem ganzen Foto. Auch hier öffnet nur der eigene Prozess die fremde Datei."""
    return _run(photo, "")


def _run(photo: bytes, model: str) -> dict:
    if not _one.acquire(timeout=60):
        raise Unavailable("Gerade werden andere Fotos freigestellt. Bitte versuch es gleich noch einmal.")
    try:
        # Nur das Nötigste aus der Umgebung, der Prozess braucht keine Zugänge.
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LD_LIBRARY_PATH", "SYSTEMROOT") if k in os.environ}
        done = subprocess.run([sys.executable, "-m", "app.cutout", model], input=photo,
                              capture_output=True, timeout=90, cwd=Path(__file__).parent.parent, env=env)
    except subprocess.TimeoutExpired:
        raise Unavailable("Das Freistellen hat zu lange gedauert. Bitte versuch es noch einmal.") from None
    finally:
        _one.release()
    if done.returncode == NOTHING:
        raise Nothing("Auf dem Foto ist kein einzelner Gegenstand zu erkennen. Am besten klappt es, wenn er ganz im Bild ist und der Hintergrund ruhig.")
    if done.returncode:
        raise Unavailable("Das Foto konnte nicht freigestellt werden. Bitte versuch ein anderes." if model else "Dieses Foto lässt sich nicht verwenden. Bitte versuch ein anderes.")
    return json.loads(done.stdout)


# --- Ab hier läuft alles im eigenen Prozess -----------------------------------------

def _mask(model: str, image):
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, os.cpu_count() or 1)
    options.enable_cpu_mem_arena = options.enable_mem_pattern = False
    options.log_severity_level = 3
    session = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    pixels = np.asarray(image.resize((SEEN, SEEN), Image.Resampling.LANCZOS), np.float32) / 255 - .5
    found = session.run(None, {session.get_inputs()[0].name: pixels.transpose(2, 0, 1)[None]})[0][0, 0]
    return np.clip(found, 0, 1)


def _main_part(mask):
    """Behält das größte Stück und was ähnlich groß ist. Leute im Hintergrund und Flecken fallen weg."""
    import numpy as np
    from PIL import Image, ImageFilter
    small = Image.fromarray((mask * 255).astype("uint8")).resize((256, 256), Image.Resampling.BOX)
    on, label, sizes = np.asarray(small) > 60, np.zeros((256, 256), np.int32), [0]
    for start in zip(*np.nonzero(on), strict=True):
        if label[start]:
            continue
        label[start], todo, n = len(sizes), [start], 0
        while todo:
            y, x = todo.pop()
            n += 1
            for at in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1), (y - 1, x - 1), (y - 1, x + 1), (y + 1, x - 1), (y + 1, x + 1)):
                if 0 <= at[0] < 256 and 0 <= at[1] < 256 and on[at] and not label[at]:
                    label[at] = len(sizes)
                    todo.append(at)
        sizes.append(n)
    if max(sizes) < 256 * 256 * .005:
        sys.exit(NOTHING)
    keep = np.isin(label, [i for i, n in enumerate(sizes) if n >= max(sizes) * .4])
    # Etwas größer als nötig, damit der weiche Rand ganz bleibt.
    area = Image.fromarray((keep * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5)).resize(mask.shape[::-1], Image.Resampling.BILINEAR)
    return mask * (np.asarray(area, np.float32) / 255)


def _clean_edges(rgb, alpha):
    """Am Rand steckt noch Farbe vom Hintergrund. Dort zählt die Farbe des Gegenstands daneben."""
    import numpy as np
    from PIL import Image, ImageFilter
    solid = alpha > .95
    blur = lambda a: np.asarray(Image.fromarray(a.astype("uint8")).filter(ImageFilter.GaussianBlur(4)), np.float32)  # noqa: E731
    near = blur(solid * 255)[..., None] / 255
    inner = blur(rgb * solid[..., None]) / np.maximum(near, .02)
    return np.where(solid[..., None] | (near < .04), rgb, np.clip(inner, 0, 255)).astype("uint8")


def _color(rgb, alpha) -> str | None:
    """Farbton, der am meisten auffällt. Schwarzes, Weißes und Graues hat keinen."""
    import colorsys

    import numpy as np
    seen = rgb[alpha > .95].astype(np.float32)[::7] / 255
    if not len(seen):
        return None
    top, low = seen.max(1), seen.min(1)
    vivid = (top - low) / np.maximum(top, .01) * top
    strong = seen[vivid > .3]
    if len(strong) < len(seen) * .04:
        return None
    hues = np.array([colorsys.rgb_to_hsv(*p)[0] for p in strong[:: len(strong) // 4000 + 1].tolist()])
    count, edges = np.histogram(hues, 24, (0, 1))
    hue = (edges[count.argmax()] + edges[count.argmax() + 1]) / 2
    return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hsv_to_rgb(hue, .7, .85))


def _open(photo: bytes):
    from PIL import Image
    image = Image.open(io.BytesIO(photo), formats=["JPEG"])
    if image.width * image.height > MAX_PIXELS:
        sys.exit(1)
    image = image.convert("RGB")
    image.thumbnail((1600, 1600))
    return image


def _pack(image, color: str | None) -> dict:
    import base64

    from PIL import Image
    image.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
    data = io.BytesIO()
    image.save(data, "WEBP", quality=82, method=5)
    return {"image": base64.b64encode(data.getvalue()).decode(), "width": image.width, "height": image.height, "color": color}


def _whole(photo: bytes) -> dict:
    import numpy as np
    image = _open(photo)
    rgb = np.asarray(image)
    return _pack(image, _color(rgb, np.ones(rgb.shape[:2], np.float32)))


def _work(model: str, photo: bytes) -> dict:
    import numpy as np
    from PIL import Image
    image = _open(photo)
    small = _main_part(_mask(model, image))
    mask = Image.fromarray((small * 255).astype("uint8")).resize(image.size, Image.Resampling.BICUBIC)
    # Schleier weg, Rand etwas nach innen.
    alpha = np.clip((np.asarray(mask, np.float32) / 255 - .15) / .75, 0, 1)
    rgb = np.asarray(image)
    color = _color(rgb, alpha)
    out = Image.fromarray(np.dstack([_clean_edges(rgb, alpha), (alpha * 255).astype("uint8")]), "RGBA")
    box = Image.fromarray(((alpha > .1) * 255).astype("uint8")).getbbox()
    if not box:
        sys.exit(NOTHING)
    return _pack(out.crop(box), color)


if __name__ == "__main__":
    with suppress(OSError):
        Path("/proc/self/oom_score_adj").write_text("1000")
    data = sys.stdin.buffer.read()
    print(json.dumps(_work(sys.argv[1], data) if sys.argv[1] else _whole(data)))
