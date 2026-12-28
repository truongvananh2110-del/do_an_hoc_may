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
