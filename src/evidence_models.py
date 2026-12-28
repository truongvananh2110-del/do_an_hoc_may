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
