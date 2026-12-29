"""Active-learning retraining pipeline: ingest approved feedback, retrain Layer 2 + Meta-Stacker + Layer 3 Fusion, and seal SHA-256 manifest.

Usage:
  - Fast refresh (Layer 2 + Stacker + Layer 3 Fusion + Manifest, ~15s):
      python -B scripts/retrain_with_feedback.py
  - Full retrain (also retrains Layer 1 URLDetector with approved user feedback, ~15m):
      python -B scripts/retrain_with_feedback.py --full
"""
from __future__ import annotations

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
from src.eval_charts import ensure_dark_eval_charts, ensure_live_eval_charts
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
    ensure_live_eval_charts(OUT_DIR, force=True)
    ensure_dark_eval_charts(OUT_DIR, force=True)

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
