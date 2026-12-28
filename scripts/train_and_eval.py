"""QUY TRÌNH THỰC NGHIỆM CHUẨN KHOA HỌC (CANONICAL ZERO-CONFLICT, SCHEME-INVARIANT, 5-FOLD GROUP-CV, ZERO-LEAKAGE).

Nâng cấp toàn diện đạt chuẩn phản biện chặt chẽ:
1. Chuẩn hóa Canonical URL (bỏ scheme, www., hoa/thường, '/' thừa) trước khi khử trùng & cách ly 100% mâu thuẫn nhãn.
2. Tầng 1 bất biến hoàn toàn với giao thức http/https & hoa/thường (triệt tiêu shortcut scheme, giao SSL cho Tầng 2).
3. Chạy đủ 5-Fold StratifiedKFold vs 5-Fold StratifiedGroupKFold (Mean ± Std) cho cả 4 thuật toán (Random vs Host-Disjoint).
4. Hyperparameter Tuning (Group-CV nội bộ) + Threshold Tuning trên Validation (đúng slide ML.2 trang 10).
5. Đánh giá 5-Fold Group-CV trên các trang có HTTP 2xx và HTML, huấn luyện bộ tổng hợp trong từng fold.
6. Kiểm chứng thực tế ngoài đời trên tập Live OOD mới tinh (tự động lọc 0% trùng host với mọi dữ liệu cũ) và lưu CSV tái lập 100%.
"""

from __future__ import annotations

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
