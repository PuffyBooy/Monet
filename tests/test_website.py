"""Die Website in site/: beide Sprachen gleich aufgebaut, alle Dateien da, nichts von fremden Adressen."""
import re
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).parent.parent / "site"
PAGES = {"en": SITE / "index.html", "de": SITE / "de" / "index.html"}


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags, self.ids, self.links, self.files = [], set(), [], []
        self.feed(path.read_text())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        self.ids.add(a.get("id"))
        if tag == "a":
            self.links.append(a["href"])
        elif tag == "link" and a["rel"] not in ("canonical", "alternate"):
            self.files.append(a["href"])
        self.files += [a["src"]] if "src" in a else []
        self.files += [part.split()[0] for part in a.get("srcset", "").split(",") if part.strip()]


def test_both_languages_have_the_same_structure():
    assert Page(PAGES["en"]).tags == Page(PAGES["de"]).tags


def test_files_exist_and_are_local():
    for path in PAGES.values():
        for file in Page(path).files:
            assert "//" not in file and (path.parent / file).is_file(), file
    assert "//" not in re.sub(r"/\*.*?\*/", "", (SITE / "style.css").read_text())


def test_links_within_the_page():
    for path in PAGES.values():
        page = Page(path)
        assert {link[1:] for link in page.links if link.startswith("#")} <= page.ids


def test_share_images_exist():
    for lang, path in PAGES.items():
        assert f"__SITE__/img/share-{lang}.jpg" in path.read_text() and (SITE / "img" / f"share-{lang}.jpg").is_file()
