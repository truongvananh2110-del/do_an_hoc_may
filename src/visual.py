"""Bounded static assets, isolated rendering and local visual signatures."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from html.parser import HTMLParser
from io import BytesIO
import ipaddress
import json
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urldefrag, urljoin, urlsplit

import numpy as np
from PIL import Image, ImageOps
import urllib3

try:
    import certifi as _certifi
except ImportError:
    _certifi = None

from src.layer2_inspector import _check_dns

REF = Path(__file__).resolve().parents[1] / "models" / "brand_signatures.json"
LIMIT = 480_000
KINDS = {"script": ("text/javascript", "application/javascript"),
         "image": ("image/jpeg", "image/png", "image/svg+xml", "image/webp", "image/gif"),
         "stylesheet": ("text/css",)}


class Sources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "img") and a.get("src"):
            self.items.append(("image" if tag == "img" else "script", a["src"]))
        if tag == "link" and "stylesheet" in (a.get("rel") or "").lower() and a.get("href"):
            self.items.append(("stylesheet", a["href"]))


def candidates(url, html):
    base = urlsplit(url)
    if base.scheme != "https" or base.port not in (None, 443) or base.username is not None:
        return {}
    parser = Sources()
    parser.feed(html)
    budget = {"script": 3, "stylesheet": 3, "image": 6}
    result = {}
    for kind, src in parser.items:
        if not budget[kind] or len(src) > 2048 or "\\" in src:
            continue
        try:
            key = urldefrag(urljoin(url, src)).url
            part = urlsplit(key)
            if (part.scheme, part.netloc) != ("https", base.netloc) or key in result:
                continue
        except ValueError:
            continue
        result[key] = kind
        budget[kind] -= 1
    return result


def assets_for(url, html):
    """Fetch once, only static GETs to the original HTTPS origin. No cookies/redirects."""
    items = candidates(url, html)
    if not items:
        return {}
    host = urlsplit(url).hostname
    ip_str, is_private = _check_dns(host or "")
    if not ip_str or is_private:
        return {}
    pool_kwargs = {"server_hostname": host, "assert_hostname": host, "cert_reqs": "CERT_REQUIRED", "maxsize": 6}
    if _certifi is not None:
        pool_kwargs["ca_certs"] = _certifi.where()
    pool = urllib3.HTTPSConnectionPool(ip_str, **pool_kwargs)

    def fetch(key):
        part = urlsplit(key)
        if not part.path.startswith("/") or part.path.startswith("//"):
            return None
        try:
            with pool.urlopen("GET", part.path + ("?" + part.query if part.query else ""),
                              headers={"Host": host, "Accept-Encoding": "identity"},
                              timeout=urllib3.Timeout(connect=1.5, read=1.8), retries=False,
                              preload_content=False, redirect=False) as resp:
                mime = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if (resp.status != 200 or mime not in KINDS[items[key]]
                        or resp.headers.get("Content-Encoding", "identity") != "identity"):
                    return None
                raw = resp.read(LIMIT + 1, decode_content=False)
                if 0 < len(raw) <= LIMIT:
                    return [items[key], mime, base64.b64encode(raw).decode("ascii")]
        except (OSError, ValueError, urllib3.exceptions.HTTPError):
            return None

    try:
        with ThreadPoolExecutor(6) as executor:
            return {k: v for k, v in zip(items, executor.map(fetch, items)) if v}
    finally:
        pool.close()


def snapshot(url, html, *, fetch_assets=False):
    assets = assets_for(url, html) if fetch_assets else {}
    data = json.dumps({"html": html, "url": url, "assets": assets}).encode()
    proc = subprocess.run([sys.executable, "-B", "-I", str(Path(__file__).with_name("render_worker.py"))],
                          input=data, capture_output=True, timeout=22, check=True)
    result = json.loads(proc.stdout)
    if "error" in result:
        raise RuntimeError(result["error"])
    result["png"] = base64.b64decode(result["png"])
    result["assets"] = len(assets)
    return result


def signature(image, size=(24, 16)):
    gray = ImageOps.grayscale(image).resize(size, Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=float).ravel()
    if arr.std() < 12 or np.unique(arr).size < 8:
        return None
    # Retain a coarse binary shape, without storing the source image or page.
    bits = arr < arr.mean()
    if min(bits.mean(), 1-bits.mean()) < .08:
        return None
    return np.packbits(bits).tobytes().hex()


def descriptors(view):
    screen = Image.open(BytesIO(view["png"])).convert("RGB")
    logos = []
    for item in view["graphics"]:
        x, y, width, height = item["box"]
        crop = screen.crop((x, y, x + width, y + height))
        code = signature(crop)
        if code:
            logos.append({"shape": code, "ratio": round(width/height, 2), "box": item["box"]})
    return logos, signature(screen, (32, 24))


def similarity(one, two):
    if not one or not two or len(one) != len(two):
        return 0.
    a, b = int(one, 16), int(two, 16)
    # Compare both foreground and background to avoid high matches on whitespace.
    n = len(one)*4
    diff = (a ^ b).bit_count()
    mass = a.bit_count()+b.bit_count()
    return 1 - diff / max(1, min(mass, 2*n-mass))


@lru_cache(maxsize=4)
def _load_brand_refs(mtime_ns: int) -> dict:
    return json.loads(REF.read_text(encoding="utf-8"))


def identify(view):
    logos, layout = descriptors(view)
    found = {}
    if REF.exists():
        for brand, ref in _load_brand_refs(REF.stat().st_mtime_ns).items():
            best = max((similarity(x["shape"], y["shape"]) for x in logos for y in ref["logos"]
                        if y.get("ratio", 0) > 0 and .78 <= x["ratio"]/y["ratio"] <= 1.28), default=0.)
            page = similarity(layout, ref["layout"])
            if best >= .90 or page >= .96:
                found[brand] = (best, page)
    return found
