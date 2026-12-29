"""Lexical & security URL feature extraction and Scikit-Learn custom transformer."""

from __future__ import annotations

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
_UNICODE_CONFUSABLE_TRANS = str.maketrans(
    {
        # Greek homoglyphs
        "\u03b1": "a",  # α
        "\u03b2": "b",  # β
        "\u03b5": "e",  # ε
        "\u03b7": "n",  # η
        "\u03b9": "i",  # ι
        "\u03ba": "k",  # κ
        "\u03bd": "v",  # ν
        "\u03bf": "o",  # ο
        "\u03c1": "p",  # ρ
        "\u03c2": "c",  # ς
        "\u03c3": "o",  # σ
        "\u03c4": "t",  # τ
        "\u03c5": "u",  # υ
        "\u03c7": "x",  # χ
        "\u03c9": "w",  # ω
        # Cyrillic homoglyphs
        "\u0430": "a",  # а
        "\u0432": "b",  # в
        "\u0441": "c",  # с
        "\u0435": "e",  # е
        "\u0451": "e",  # ё
        "\u04bb": "h",  # һ
        "\u0456": "i",  # і
        "\u0457": "i",  # ї
        "\u0458": "j",  # ј
        "\u043a": "k",  # к
        "\u04cf": "l",  # ӏ
        "\u043c": "m",  # м
        "\u043e": "o",  # о
        "\u0440": "p",  # р
        "\u0455": "s",  # ѕ
        "\u0442": "t",  # т
        "\u0443": "y",  # у
        "\u0445": "x",  # х
        "\u0501": "d",  # ԁ
        "\u0261": "g",  # ɡ
        "\u0578": "n",  # ո
    }
)
_HOMOGLYPH_TRANS = str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "$": "s"})


def _decode_idn_label(label: str) -> str:
    """Decode Punycode (xn--...) domain labels into Unicode for homograph inspection."""
    if label.startswith("xn--"):
        try:
            return label.encode("ascii").decode("idna").lower()
        except (UnicodeError, ValueError):
            return label
    return label


def _normalize_homoglyphs(label: str) -> str:
    """Decode IDN Punycode and fold Greek/Cyrillic/ASCII visual lookalikes for typo checks."""
    decoded = _decode_idn_label(label.lower())
    folded = decoded.translate(_UNICODE_CONFUSABLE_TRANS).translate(_HOMOGLYPH_TRANS)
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
    unicode_folded = _decode_idn_label(sld).translate(_UNICODE_CONFUSABLE_TRANS)
    sld_len = len(unicode_folded)
    for brand in POPULAR_BRANDS:
        if len(brand) < 4:
            continue
        if abs(sld_len - len(brand)) <= 2:
            ratio = SequenceMatcher(None, unicode_folded, brand).ratio()
            if ratio > best:
                best = ratio
                best_brand = brand
                if best >= 0.95:
                    break
    if (best >= 0.84 or (best >= 0.80 and best_brand and unicode_folded[0] == best_brand[0])) and best_brand:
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
    decoded_sub = ".".join(_decode_idn_label(part) for part in sub.split(".")) if sub else ""
    decoded_sld = _decode_idn_label(sld)
    folded_str = (f"{decoded_sub}.{decoded_sld}" if decoded_sub else decoded_sld).translate(_UNICODE_CONFUSABLE_TRANS)
    tokens = set(re.split(r"[-_.]", folded_str))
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
