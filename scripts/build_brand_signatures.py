"""Build expanded local visual brand signatures for Layer 3 from official public homepages.

Retains existing verified signatures and safely captures logo/layout descriptors for additional
Vietnamese and global high-value target brands using inspect_url_layer2 + visual.snapshot.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.layer2_inspector import inspect_url_layer2
from src.visual import descriptors, snapshot

REF_PATH = ROOT / "models/brand_signatures.json"

BRAND_TARGETS: dict[str, str] = {
    "vietcombank": "https://www.vietcombank.com.vn/",
    "bidv": "https://bidv.com.vn/",
    "techcombank": "https://techcombank.com/",
    "mbbank": "https://www.mbbank.com.vn/",
    "vietinbank": "https://www.vietinbank.vn/",
    "acb": "https://acb.com.vn/",
    "vpbank": "https://www.vpbank.com.vn/",
    "momo": "https://momo.vn/",
    "zalopay": "https://zalopay.vn/",
    "vnpay": "https://vnpay.vn/",
    "google": "https://www.google.com/",
    "github": "https://github.com/",
    "python": "https://www.python.org/",
    "microsoft": "https://www.microsoft.com/",
    "apple": "https://www.apple.com/",
    "paypal": "https://www.paypal.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "pypi": "https://pypi.org/",
}


def build_signatures(overwrite_existing: bool = False) -> dict:
    existing = json.loads(REF_PATH.read_text(encoding="utf-8")) if REF_PATH.exists() else {}
    updated = dict(existing)

    for brand, url in BRAND_TARGETS.items():
        if brand in existing and not overwrite_existing:
            print(f"[KEEP] {brand} (already present with {len(existing[brand].get('logos', []))} logos)")
            continue
        rep = inspect_url_layer2(url, timeout=6.0, ml_model=None, capture_html=True)
        if not rep.has_web_data or not rep.snapshot_html:
            print(f"[SKIP] {brand} ({url}): {rep.fetch_error or 'no HTML'}")
            continue
        try:
            view = snapshot(rep.final_url or rep.url, rep.snapshot_html, fetch_assets=True)
            logos, layout = descriptors(view)
            # Keep up to 3 distinct logo descriptors
            seen = set()
            picked = []
            for item in logos:
                if item["shape"] not in seen:
                    seen.add(item["shape"])
                    picked.append({"shape": item["shape"], "ratio": item["ratio"]})
                if len(picked) >= 3:
                    break
            if not picked and not layout:
                print(f"[SKIP] {brand}: no visual descriptors extracted")
                continue
            updated[brand] = {
                "url": rep.final_url or url,
                "logos": picked,
                "layout": layout,
            }
            print(f"[ADD ] {brand}: {len(picked)} logos, layout={'yes' if layout else 'no'}")
        except Exception as exc:
            print(f"[ERR ] {brand}: {type(exc).__name__}: {exc}")

    REF_PATH.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {len(updated)} brand signatures -> {REF_PATH}")
    return updated


if __name__ == "__main__":
    build_signatures(overwrite_existing=False)
