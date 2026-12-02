#!/usr/bin/env python3
"""Récupérateur de site - gratuit. Aucune installation : Python 3 suffit.
Usage :  python recuperateur.py https://exemple.com [pages_max]
Crée un dossier + un ZIP avec HTML, CSS, JS, images (chemins réécrits pour marcher en local).
À utiliser sur TON site ou avec l'accord du propriétaire."""
import sys, os, re, zipfile, urllib.request, urllib.parse, posixpath
from html.parser import HTMLParser

UA = {"User-Agent": "Mozilla/5.0 (compatible; Recuperateur/1.0)"}

def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return r.read(), r.headers.get_content_charset() or "utf-8"
    except Exception as e:
        print("  ! introuvable :", url, "(%s)" % e)
        return None, None

def safe(s): return re.sub(r"[^A-Za-z0-9._\-/]", "_", s)

def page_path(u):
    p = urllib.parse.urlparse(u)
    path = p.path
    if path.endswith("/") or path == "": path += "index.html"
    elif not re.search(r"\.[a-z0-9]{2,5}$", path, re.I): path += ".html"
    if p.query: path = re.sub(r"(\.[a-z0-9]+)$", "_" + safe(p.query)[:30] + r"\1", path)
    return safe(path.lstrip("/")) or "index.html"

def asset_path(u):
    p = urllib.parse.urlparse(u)
    path = p.path
    if path.endswith("/") or path == "": path += "file"
    if p.query: path += "_" + safe(p.query)[:20]
    return "assets/" + safe(p.netloc) + safe(path)

def rel(frm, to):
    return posixpath.relpath(to, posixpath.dirname(frm) or ".")

class Finder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.refs = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("href"):
            r = (a.get("rel") or "").lower()
            if "stylesheet" in r: self.refs.append((a["href"], "css"))
            elif "icon" in r or "manifest" in r: self.refs.append((a["href"], "media"))
        elif tag == "script" and a.get("src"): self.refs.append((a["src"], "js"))
        elif tag in ("img", "source", "video", "audio") and a.get("src"): self.refs.append((a["src"], "media"))
        elif tag == "video" and a.get("poster"): self.refs.append((a["poster"], "media"))
        elif tag == "a" and a.get("href"): self.refs.append((a["href"], "link"))

SKIP = re.compile(r"^(data:|mailto:|tel:|javascript:|#|about:)", re.I)

def main():
    if len(sys.argv) < 2: print(__doc__); return
    start = sys.argv[1]
    if not re.match(r"https?://", start, re.I): start = "https://" + start
    maxp = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    host = urllib.parse.urlparse(start).netloc
    out = safe(host); files = {}; assets = {}; pages = {start: page_path(start)}; queue = [start]

    def asset(u, frm, kind):
        if u in assets: return rel(frm, assets[u])
        path = asset_path(u); assets[u] = path
        data, enc = get(u)
        if data is None: return u
        if kind == "css" or path.lower().endswith(".css"):
            data = css(data.decode(enc, "replace"), u, path).encode("utf-8")
        files[path] = data; print("  ✓", path)
        return rel(frm, path)

    def css(text, base, path):
        def sub(m):
            raw = m.group(2) or m.group(4)
            if not raw or SKIP.match(raw): return m.group(0)
            r = asset(urllib.parse.urljoin(base, raw), path, "css" if m.group(4) else "media")
            return '@import "%s"' % r if m.group(4) else 'url("%s")' % r
        return re.sub(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)|@import\s+(['"])([^'"]+)\3""", sub, text)

    while queue:
        pu = queue.pop(0); pp = pages[pu]; print("📄", pu)
        data, enc = get(pu)
        if data is None: continue
        html = data.decode(enc, "replace")
        f = Finder(); f.feed(html); done = {}
        for ref, kind in f.refs:
            if SKIP.match(ref) or ref in done: continue
            full = urllib.parse.urljoin(pu, ref); full = full.split("#")[0] if kind == "link" else full
            if kind == "link":
                up = urllib.parse.urlparse(full)
                if up.netloc != host or up.scheme not in ("http", "https") or re.search(r"\.(zip|pdf|jpe?g|png|gif|mp4|exe|apk|dmg)$", up.path, re.I): continue
                if full not in pages and len(pages) < maxp: pages[full] = page_path(full); queue.append(full)
                if full in pages: done[ref] = rel(pp, pages[full])
            else:
                done[ref] = asset(full, pp, kind)
        for ref, new in sorted(done.items(), key=lambda x: -len(x[0])):
            html = re.sub(r"""(=\s*["'])%s(["'])""" % re.escape(ref), lambda m: m.group(1) + new + m.group(2), html)
        html = re.sub(r"<style[^>]*>(.*?)</style>", lambda m: m.group(0).replace(m.group(1), css(m.group(1), pu, pp)), html, flags=re.S)
        files[pp] = html.encode("utf-8")

    for path, data in files.items():
        full = os.path.join(out, *path.split("/")); os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        open(full, "wb").write(data)
    with zipfile.ZipFile(out + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in files.items(): z.writestr(path, data)
    print("\n✅ Terminé : %d page(s), %d fichier(s)\n📁 Dossier : %s/\n📦 ZIP : %s.zip" % (len(pages), len(assets), out, out))

if __name__ == "__main__": main()
