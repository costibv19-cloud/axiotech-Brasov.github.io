"""Teste pentru site-ul static AXIOTECH. Doar biblioteca standard Python.

Utilizare, din folderul site-ului: python .github/tests/test_site.py
"""
import html.parser
import json
import pathlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = "https://costibv19-cloud.github.io/axiotech-Brasov.github.io/"
PHONE = "+40750271425"
VERIFY = "googleb2741a26d958bbe1.html"
PAGES = {
    "index.html", "servicii.html", "reparatii-gps-harti-camion-brasov.html",
    "montaj-camera-auto-brasov.html", "camere-supraveghere-brasov.html", "service-pc-laptop-brasov.html",
}
ALLOWED = {".html", ".jpg", ".png", ".webp", ".avif", ".svg", ".ico", ".xml", ".txt", ".css", ".js", ".woff2"}
errors = []


def check(ok, message):
    if not ok:
        errors.append(message)


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.urls, self.images = [], [], []
        self.h1 = self.title = 0
        self.description = self.canonical = self.viewport = ""
        self.lang = ""
        self.jsonld, self._ld = [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.append(a["id"])
        self.h1 += tag == "h1"
        self.title += tag == "title"
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content") or ""
        if tag == "meta" and a.get("name") == "viewport":
            self.viewport = a.get("content") or ""
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href") or ""
        if tag == "img":
            self.images.append(a)
        for key in ("href", "src", "poster"):
            if a.get(key):
                self.urls.append(a[key])
        for part in (a.get("srcset") or "").split(","):
            if part.strip():
                self.urls.append(part.split()[0])
        self._ld = tag == "script" and a.get("type") == "application/ld+json"
        if self._ld:
            self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._ld = False

    def handle_data(self, data):
        if self._ld:
            self.jsonld[-1] += data


files = [p for p in ROOT.rglob("*") if p.is_file() and not any(x.startswith(".") for x in p.relative_to(ROOT).parts)]
for p in files:
    # Repository-ul este public și totul ajunge pe site: fără note, documente sau arhive.
    check(p.suffix.lower() in ALLOWED, "%s: tip de fișier nepermis pe site" % p.relative_to(ROOT))
    check(p.stat().st_size <= 600 * 1024, "%s: peste 600 KB" % p.relative_to(ROOT))
check((ROOT / VERIFY).is_file(), "lipsește fișierul de verificare Google")

parsed = {}
for p in files:
    if p.suffix == ".html" and p.name != VERIFY:
        page = Page()
        page.feed(p.read_text(encoding="utf-8"))
        parsed[p.name] = page
check(PAGES <= set(parsed), "lipsesc pagini: %s" % sorted(PAGES - set(parsed)))

for name, page in sorted(parsed.items()):
    url = BASE + ("" if name == "index.html" else name)
    check(page.lang.startswith("ro"), name + ": lang lipsește")
    check(page.title == 1 and page.h1 == 1, name + ": trebuie un singur title și un singur h1")
    check(page.description, name + ": lipsește descrierea")
    check(page.viewport, name + ": lipsește viewport")
    check(page.canonical == url, name + ": canonical greșit: " + page.canonical)
    double = {i for i in page.ids if page.ids.count(i) > 1}
    check(not double, name + ": id dublat: %s" % sorted(double))
    check(all("alt" in i for i in page.images), name + ": imagine fără alt")
    check(page.jsonld, name + ": lipsesc datele structurate")
    for block in page.jsonld:
        try:
            json.loads(block)
        except ValueError as e:
            check(False, name + ": date structurate invalide: %s" % e)
    phones = {u[4:] for u in page.urls if u.startswith("tel:")}
    check(phones == {PHONE}, name + ": telefon: %s" % sorted(phones))
    whatsapp = {urllib.parse.urlsplit(u).path.strip("/") for u in page.urls if "wa.me/" in u}
    check(whatsapp == {PHONE[1:]}, name + ": WhatsApp: %s" % sorted(whatsapp))
    for u in page.urls:
        if u.startswith(BASE):
            u = u[len(BASE):] or "index.html"
        s = urllib.parse.urlsplit(u)
        if s.scheme or s.netloc or u.startswith("//"):
            check(s.scheme != "http", name + ": link nesigur: " + u)
            continue
        target = urllib.parse.unquote(s.path) or name
        check(not target.startswith("/"), name + ": adresa trebuie să fie relativă: " + u)
        target = target[2:] if target.startswith("./") else target
        target = target or "index.html"
        check((ROOT / target).is_file(), name + ": link rupt: " + u)
        if s.fragment and target in parsed:
            check(s.fragment in parsed[target].ids, name + ": secțiune inexistentă: " + u)

ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
sitemap = {e.text for e in ET.parse(str(ROOT / "sitemap.xml")).iter(ns)}
expected = {BASE + ("" if n == "index.html" else n) for n in parsed}
check(sitemap == expected, "sitemap.xml diferă de pagini: %s" % sorted(sitemap ^ expected))
check(BASE + "sitemap.xml" in (ROOT / "robots.txt").read_text(encoding="utf-8"), "robots.txt nu indică sitemap.xml")

for e in errors:
    print("ESEC ", e)
print("%d pagini, %d fișiere, %d probleme" % (len(parsed), len(files), len(errors)))
sys.exit(1 if errors else 0)
