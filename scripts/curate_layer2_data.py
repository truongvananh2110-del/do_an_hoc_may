"""Curate and balance data/layer2_dataset.csv with fresh live HTTPS phishing and minimal/login benign pages.

Addresses three data quality issues identified during auditing:
1. Over-concentration of a single malicious root domain (wcomhost.com = 73.5% of usable malicious rows).
2. Under-representation of modern HTTPS phishing pages with full HTML content.
3. Under-representation of lightweight static benign pages and legitimate login pages.

Safe-by-design: uses inspect_url_layer2() (SSRF dual-stack/pinned-IP protected, bounded HTML, no JS execution).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from src.features import canonicalize_url_for_ml, extract_registered_domain
from src.layer2_inspector import (
    LAYER2_FEATURE_NAMES,
    extract_layer2_feature_vector,
    inspect_url_layer2,
)

DATA_L2 = ROOT / "data/layer2_dataset.csv"
MAX_ROWS_PER_ROOT = 5

# Diverse lightweight static sites, technical docs, and legitimate login pages
# (strictly disjoint from BENIGN_OOD_CANDIDATES in scripts/train_and_eval.py).
DIVERSE_BENIGN_URLS: tuple[str, ...] = (
    # Lightweight / minimal HTML static pages (low script count, short HTML)
    "https://example.com/",
    "https://example.org/",
    "https://info.cern.ch/",
    "https://motherfuckingwebsite.com/",
    "https://bettermotherfuckingwebsite.com/",
    "https://lite.cnn.com/",
    "https://text.npr.org/",
    "https://68k.news/",
    "https://news.ycombinator.com/",
    "https://lobste.rs/",
    "https://paulgraham.com/",
    "https://danluu.com/",
    "https://jvns.ca/",
    "https://sqlite.org/",
    "https://www.lua.org/",
    "https://curl.se/",
    "https://git-scm.com/",
    "https://www.gnu.org/",
    "https://www.kernel.org/",
    "https://www.debian.org/",
    "https://www.freebsd.org/",
    "https://www.openbsd.org/",
    "https://www.ietf.org/",
    "https://www.w3.org/",
    "https://www.iana.org/",
    "https://httpbin.org/",
    "https://man7.org/linux/man-pages/",
    "https://en.cppreference.com/w/",
    "https://pypi.org/",
    "https://www.npmjs.com/",
    "https://crates.io/",
    "https://pkg.go.dev/",
    "https://docs.rs/",
    "https://peps.python.org/",
    "https://www.postgresql.org/",
    "https://redis.io/",
    "https://nginx.org/",
    "https://httpd.apache.org/",
    "https://www.openssl.org/",
    "https://letsencrypt.org/",
    # Legitimate login / authentication pages (teaches model that same-origin password forms are benign)
    "https://github.com/login",
    "https://gitlab.com/users/sign_in",
    "https://pypi.org/account/login/",
    "https://news.ycombinator.com/login",
    "https://stackoverflow.com/users/login",
    "https://en.wikipedia.org/w/index.php?title=Special:UserLogin",
    "https://bitbucket.org/account/signin/",
    "https://hub.docker.com/",
    "https://sourceforge.net/auth/",
    "https://archive.org/account/login",
    "https://codeberg.org/user/login",
    "https://launchpad.net/",
    "https://www.reddit.com/login/",
    "https://www.drupal.org/user/login",
    "https://wordpress.org/support/bb-login.php",
    "https://forums.debian.net/ucp.php?mode=login",
    "https://bugs.python.org/",
    "https://tracker.debian.org/",
    "https://www.openstreetmap.org/login",
    "https://www.goodreads.com/user/sign_in",
)


def fetch_openphish_feed(limit: int = 150) -> list[str]:
    """Fetch active phishing URLs from OpenPhish, keeping at most 1 URL per root domain."""
    urls: list[str] = []
    seen_roots: set[str] = set()
    try:
        req = Request("https://openphish.com/feed.txt", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=10) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
        for line in text.splitlines():
            u = line.strip()
            if not u.startswith(("http://", "https://")):
                continue
            host = u.split("://", 1)[1].split("/", 1)[0].split("?", 1)[0].split(":")[0].lower().lstrip("www.")
            root = extract_registered_domain(host)
            if not root or root in seen_roots:
                continue
            seen_roots.add(root)
            urls.append(u)
            if len(urls) >= limit:
                break
    except Exception as exc:
        print(f"Warning: Could not fetch OpenPhish ({exc})")
    return urls


def inspect_batch(items: list[tuple[str, int]], timeout: float = 4.0) -> list[dict]:
    """Safely inspect URLs in parallel and return only usable HTTP 2xx + HTML feature rows."""
    rows: list[dict] = []

    def _one(url: str, label: int) -> dict | None:
        rep = inspect_url_layer2(url, timeout=timeout, ml_model=None, capture_html=False)
        if not rep.has_web_data:
            return None
        vec = extract_layer2_feature_vector(rep)
        rec = {name: float(val) for name, val in zip(LAYER2_FEATURE_NAMES, vec)}
        rec["url"] = url
        rec["y"] = int(label)
        return rec

    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = [pool.submit(_one, u, y) for u, y in items]
        for fut in as_completed(futs):
            res = fut.result()
            if res is not None:
                rows.append(res)
    return rows


def cap_per_root_domain(df: pd.DataFrame, max_per_root: int = MAX_ROWS_PER_ROOT) -> pd.DataFrame:
    """Cap rows per (root_domain, y) so no single campaign dominates Layer 2."""
    df = df.copy()
    df["_canon"] = df["url"].astype(str).map(canonicalize_url_for_ml)
    df = df[df["_canon"] != ""].drop_duplicates(subset=["_canon"], keep="last")
    # Remove any canonical label conflicts
    nunique = df.groupby("_canon")["y"].nunique()
    conflicts = set(nunique[nunique > 1].index)
    df = df[~df["_canon"].isin(conflicts)].copy()

    def _root(u: str) -> str:
        s = str(u).strip()
        if "://" not in s:
            s = "http://" + s
        host = s.split("://", 1)[1].split("/", 1)[0].split("?", 1)[0].split("@")[-1].split(":")[0].lower()
        return extract_registered_domain(host.removeprefix("www."))

    df["_root"] = df["url"].map(_root)
    # Prioritize usable HTTP 2xx + rich HTML rows when capping each (root, y) group
    df["_usable"] = ((df["http_status_code"].between(200, 299)) & (df["html_length"] > 0)).astype(int)
    df = df.sort_values(["_usable", "html_length"], ascending=[False, False])
    capped = df.groupby(["_root", "y"], sort=False).head(max_per_root)
    cols = list(LAYER2_FEATURE_NAMES) + ["url", "y"]
    return capped[cols].reset_index(drop=True)


def main() -> None:
    existing = pd.read_csv(DATA_L2)
    existing_canons = set(existing["url"].astype(str).map(canonicalize_url_for_ml))
    print(f"Existing layer2_dataset.csv: {len(existing):,} rows")

    # Reserve last 60 OpenPhish URLs untouched for unseen Live OOD testing; use first 140 for L2 augmentation
    openphish_all = fetch_openphish_feed(limit=200)
    phish_candidates = [u for u in openphish_all[:140] if canonicalize_url_for_ml(u) not in existing_canons]
    benign_candidates = [u for u in DIVERSE_BENIGN_URLS if canonicalize_url_for_ml(u) not in existing_canons]

    print(f"Scanning {len(benign_candidates)} diverse benign + {len(phish_candidates)} live OpenPhish URLs...")
    new_rows = inspect_batch([(u, 0) for u in benign_candidates] + [(u, 1) for u in phish_candidates])
    new_df = pd.DataFrame(new_rows)
    n_new_b = int((new_df["y"] == 0).sum()) if not new_df.empty else 0
    n_new_m = int((new_df["y"] == 1).sum()) if not new_df.empty else 0
    print(f"Collected usable HTTP 2xx+HTML rows: +{n_new_b} benign, +{n_new_m} malicious")

    merged = pd.concat([existing, new_df], ignore_index=True) if not new_df.empty else existing
    curated = cap_per_root_domain(merged, max_per_root=MAX_ROWS_PER_ROOT)

    usable = curated[(curated["http_status_code"].between(200, 299)) & (curated["html_length"] > 0)]
    print(f"After root-domain cap (max {MAX_ROWS_PER_ROOT}/root): total={len(curated):,}, usable={len(usable):,}")
    print("Usable class counts:", usable["y"].value_counts().to_dict())
    print("Usable malicious median HTML:", int(usable[usable["y"] == 1]["html_length"].median()))
    print("Usable malicious HTML>=1000:", int((usable[usable["y"] == 1]["html_length"] >= 1000).sum()))
    print("Usable benign HTML<1000:", int((usable[usable["y"] == 0]["html_length"] < 1000).sum()))

    curated.to_csv(DATA_L2, index=False)
    print(f"Saved curated dataset -> {DATA_L2}")


if __name__ == "__main__":
    main()
