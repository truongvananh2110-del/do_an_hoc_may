# -*- coding: utf-8 -*-
"""Auto-updating evaluation chart renderer for Tab 4, Active Learning retrain, and slides.

Automatically regenerates `02_roc_and_cm_unseen_host.png` and
`03_zero_leakage_5fold_ablation.png` whenever the underlying CSV/JSON artifacts
(`layer2_and_stacking_ablation.csv`, `l2_5fold_oof_predictions.csv`, `summary.json`)
are newer than the saved PNGs (e.g., after every Active Learning retrain round).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix, roc_auc_score, roc_curve


def _is_stale(outputs: list[Path], sources: list[Path]) -> bool:
    existing_sources = [p for p in sources if p.exists()]
    if not existing_sources:
        return False
    latest_src = max(p.stat().st_mtime_ns for p in existing_sources)
    for out in outputs:
        if not out.exists() or out.stat().st_mtime_ns < latest_src:
            return True
    return False


def ensure_live_eval_charts(eval_dir: Path, force: bool = False) -> bool:
    """Regenerate dynamic Layer-2/Stacking evaluation charts if CSVs are newer.

    Returns True if charts were regenerated, False if already up-to-date.
    """
    ab_csv = eval_dir / "layer2_and_stacking_ablation.csv"
    oof_csv = eval_dir / "l2_5fold_oof_predictions.csv"
    summary_json = eval_dir / "summary.json"
    out_roc_cm = eval_dir / "02_roc_and_cm_unseen_host.png"
    out_ablation = eval_dir / "03_zero_leakage_5fold_ablation.png"

    if not ab_csv.exists() or not oof_csv.exists():
        return False
    if not force and not _is_stale([out_roc_cm, out_ablation], [ab_csv, oof_csv, summary_json]):
        return False

    ab_df = pd.read_csv(ab_csv)
    oof_df = pd.read_csv(oof_csv)
    summary = json.loads(summary_json.read_text(encoding="utf-8")) if summary_json.exists() else {}
    n_oof = len(oof_df)

    # ------------------------------------------------------------------
    # Chart 03: 5-Fold Group-OOF Ablation (Tầng 1 vs Tầng 2 vs Stacking)
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(11.0, 4.8), dpi=160)
    labels = ab_df["Cau_Hinh"].tolist()
    f1s = ab_df["F1_Score"].astype(float).tolist()
    aucs = ab_df["ROC_AUC"].astype(float).tolist()
    y_pos = np.arange(len(labels))
    colors = ["#EF4444", "#3B82F6", "#10B981", "#6366F1", "#7C3AED"]

    bars = ax.barh(y_pos, f1s, color=colors[: len(labels)], height=0.55)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.8)
    ax.invert_yaxis()
    ax.set_xlim(0.0, 1.18)
    ax.set_xlabel(f"F1-Score (Nested 5-Fold Group-OOF trên {n_oof:,} mẫu web)")
    ax.set_title("Đánh giá 5-Fold Group-OOF Không Rò Rỉ: Tầng 1 vs Tầng 2 vs Stacking", fontweight="bold")
    ax.grid(axis="x", linestyle=":", alpha=0.55)
    for bar, f1v, aucv in zip(bars, f1s, aucs):
        ax.text(
            f1v + 0.012,
            bar.get_y() + bar.get_height() / 2,
            f"F1={f1v:.4f} | AUC={aucv:.4f}",
            va="center",
            fontsize=8.6,
            fontweight="bold",
        )
    fig.tight_layout()
    fig.savefig(out_ablation, dpi=160)
    plt.close(fig)

    # ------------------------------------------------------------------
    # Chart 02: Live ROC Curves + Layer 1 CM + Live Stacking OOF CM
    # ------------------------------------------------------------------
    y_true = oof_df["y_true"].astype(int).to_numpy()
    fpr_l1, tpr_l1, _ = roc_curve(y_true, oof_df["p1_url"].astype(float).to_numpy())
    auc_l1 = roc_auc_score(y_true, oof_df["p1_url"].astype(float).to_numpy())
    fpr_l2, tpr_l2, _ = roc_curve(y_true, oof_df["p2_web_ml_oof"].astype(float).to_numpy())
    auc_l2 = roc_auc_score(y_true, oof_df["p2_web_ml_oof"].astype(float).to_numpy())
    fpr_s, tpr_s, _ = roc_curve(y_true, oof_df["p_stacking_oof"].astype(float).to_numpy())
    auc_s = roc_auc_score(y_true, oof_df["p_stacking_oof"].astype(float).to_numpy())

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4), dpi=160)

    axes[0].plot(fpr_l1, tpr_l1, color="#2563EB", lw=2.0, label=f"Tầng 1 URL OOF (AUC={auc_l1:.4f})")
    axes[0].plot(fpr_l2, tpr_l2, color="#16A34A", lw=2.1, label=f"Tầng 2 5-Fold OOF (AUC={auc_l2:.4f})")
    axes[0].plot(fpr_s, tpr_s, color="#7C3AED", lw=2.4, linestyle="--", label=f"Stacking 5-Fold OOF (AUC={auc_s:.4f})")
    axes[0].plot([0, 1], [0, 1], "k:", lw=1)
    axes[0].set_title(f"Đường cong ROC OOF\n(0% trùng miền gốc, n={n_oof:,})", fontweight="bold")
    axes[0].set_xlabel("False Positive Rate")
    axes[0].set_ylabel("True Positive Rate")
    axes[0].legend(loc="lower right", fontsize=7.8)
    axes[0].grid(alpha=0.4)

    l1_meta = summary.get("layer1_unseen_host_eval", {})
    cm1 = np.array(
        [
            [int(l1_meta.get("TN", 21753)), int(l1_meta.get("FP", 882))],
            [int(l1_meta.get("FN", 2844)), int(l1_meta.get("TP", 14522))],
        ]
    )
    n_l1 = int(l1_meta.get("Test_Rows", int(cm1.sum())))
    ConfusionMatrixDisplay(cm1, display_labels=["An toàn", "Độc hại"]).plot(
        ax=axes[1], cmap="Blues", colorbar=False, values_format=",d"
    )
    axes[1].set_title(f"Tầng 1 Unseen-Host\n(n={n_l1:,})", fontweight="bold")

    cm_s = confusion_matrix(y_true, oof_df["pred_stacking"].astype(int).to_numpy())
    ConfusionMatrixDisplay(cm_s, display_labels=["An toàn", "Độc hại"]).plot(
        ax=axes[2], cmap="Greens", colorbar=False, values_format=",d"
    )
    axes[2].set_title(f"Stacking 5-Fold Group-OOF\n(n={n_oof:,} web sống)", fontweight="bold")

    fig.tight_layout()
    fig.savefig(out_roc_cm, dpi=160)
    plt.close(fig)
    return True


def ensure_dark_eval_charts(eval_dir: Path, force: bool = False) -> dict[str, Path]:
    """Generate 4 sleek SOC Dark-Mode charts (auto-synced from latest CSVs) for app.py.

    Keeps the original light-background PNGs in `eval_dir` untouched for the Word Report & PPTX.
    """
    dark_dir = eval_dir / "dark"
    dark_dir.mkdir(parents=True, exist_ok=True)

    rvh_csv = eval_dir / "random_vs_host_5fold.csv"
    ab_csv = eval_dir / "layer2_and_stacking_ablation.csv"
    oof_csv = eval_dir / "l2_5fold_oof_predictions.csv"
    rob_csv = eval_dir / "robustness_unseen_host.csv"
    summary_json = eval_dir / "summary.json"

    outs = {
        "cv": dark_dir / "01_dark_cv.png",
        "ablation": dark_dir / "02_dark_ablation.png",
        "roc_cm": dark_dir / "03_dark_roc_cm.png",
        "robustness": dark_dir / "04_dark_robustness.png",
    }
    sources = [rvh_csv, ab_csv, oof_csv, rob_csv, summary_json]
    if not force and not _is_stale(list(outs.values()), sources):
        return outs

    BG = "#0F172A"
    PANEL = "#111827"
    FG = "#E2E8F0"
    MUTED = "#94A3B8"
    GRID = "#1E293B"

    def style_ax(ax):
        ax.set_facecolor(PANEL)
        ax.tick_params(colors=MUTED, labelsize=8.5)
        ax.xaxis.label.set_color(FG)
        ax.yaxis.label.set_color(FG)
        ax.title.set_color("#F8FAFC")
        for sp in ax.spines.values():
            sp.set_color("#334155")

    # 1) 5-Fold Random vs Root-Domain CV
    if rvh_csv.exists():
        rvh = pd.read_csv(rvh_csv)
        algos = rvh["Thuat_Toan"].drop_duplicates().tolist()
        rand_f1, host_f1 = [], []
        for a in algos:
            sub = rvh[rvh["Thuat_Toan"] == a]
            r_row = sub[sub["Che_Do_Chia"].str.startswith("Random")]
            h_row = sub[~sub["Che_Do_Chia"].str.startswith("Random")]
            rand_f1.append(float(r_row["F1_Mean"].iloc[0]) if not r_row.empty else 0.0)
            host_f1.append(float(h_row["F1_Mean"].iloc[0]) if not h_row.empty else 0.0)

        fig, ax = plt.subplots(figsize=(7.6, 4.1), dpi=160, facecolor=BG)
        style_ax(ax)
        x = np.arange(len(algos))
        w = 0.36
        b1 = ax.bar(x - w / 2, rand_f1, width=w, color="#38BDF8", alpha=0.85, label="Chia Ngẫu nhiên (trùng 59,6% host)")
        b2 = ax.bar(x + w / 2, host_f1, width=w, color="#3B82F6", label="Tách Miền gốc eTLD+1 (0% rò rỉ)")
        ax.set_xticks(x)
        ax.set_xticklabels([a.replace(" (150 cây)", "") for a in algos], fontsize=8.5, color=FG)
        ax.set_ylim(0.70, 0.98)
        ax.set_ylabel("F1-Score (5-Fold CV)", fontsize=9)
        ax.set_title("1. So sánh 4 Thuật toán Tầng 1 (Chống rò rỉ eTLD+1)", fontsize=10.5, fontweight="bold", pad=10)
        ax.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
        ax.set_axisbelow(True)
        for rect, val in zip(b1, rand_f1):
            ax.text(rect.get_x() + rect.get_width() / 2, val + 0.006, f"{val:.4f}", ha="center", fontsize=7.8, color="#BAE6FD")
        for rect, val in zip(b2, host_f1):
            ax.text(rect.get_x() + rect.get_width() / 2, val + 0.006, f"{val:.4f}", ha="center", fontsize=8.0, fontweight="bold", color="#F8FAFC")
        leg = ax.legend(loc="upper left", frameon=True, facecolor=BG, edgecolor="#334155", fontsize=8.0)
        for t in leg.get_texts():
            t.set_color(FG)
        fig.tight_layout()
        fig.savefig(outs["cv"], dpi=160, facecolor=BG)
        plt.close(fig)

    # 2) 5-Fold Group-OOF Ablation (live n_oof)
    n_oof = 0
    if ab_csv.exists() and oof_csv.exists():
        ab_df = pd.read_csv(ab_csv)
        oof_df = pd.read_csv(oof_csv)
        n_oof = len(oof_df)
        short_labels = ["1. Chỉ Luật cứng", "2. Chỉ Tầng 1 (URL)", "3. Chỉ Tầng 2 (Web)", "4. Trung bình 50/50", "5. Stacking Meta"]
        labels = short_labels[: len(ab_df)]
        f1s = ab_df["F1_Score"].astype(float).tolist()
        aucs = ab_df["ROC_AUC"].astype(float).tolist()

        fig, ax = plt.subplots(figsize=(7.6, 4.1), dpi=160, facecolor=BG)
        style_ax(ax)
        y_pos = np.arange(len(labels))
        colors = ["#F87171", "#38BDF8", "#34D399", "#818CF8", "#A78BFA"]
        bars = ax.barh(y_pos, f1s, color=colors[: len(labels)], height=0.55)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=8.8, color=FG)
        ax.invert_yaxis()
        ax.set_xlim(0.0, 1.15)
        ax.set_xlabel(f"F1-Score (Nested 5-Fold OOF · {n_oof:,} web sống)", fontsize=9)
        ax.set_title("2. Hiệu quả Kết hợp Đa tầng (Stacking Ablation)", fontsize=10.5, fontweight="bold", pad=10)
        ax.grid(axis="x", color=GRID, linestyle="--", alpha=0.8)
        ax.set_axisbelow(True)
        for bar, f1v, aucv in zip(bars, f1s, aucs):
            ax.text(f1v + 0.015, bar.get_y() + bar.get_height() / 2, f"F1={f1v:.4f} | AUC={aucv:.4f}", va="center", fontsize=8.2, fontweight="bold", color="#F8FAFC")
        fig.tight_layout()
        fig.savefig(outs["ablation"], dpi=160, facecolor=BG)
        plt.close(fig)

        # 3) Live ROC + Stacking Confusion Matrix
        y_true = oof_df["y_true"].astype(int).to_numpy()
        fpr_l1, tpr_l1, _ = roc_curve(y_true, oof_df["p1_url"].astype(float).to_numpy())
        auc_l1 = roc_auc_score(y_true, oof_df["p1_url"].astype(float).to_numpy())
        fpr_l2, tpr_l2, _ = roc_curve(y_true, oof_df["p2_web_ml_oof"].astype(float).to_numpy())
        auc_l2 = roc_auc_score(y_true, oof_df["p2_web_ml_oof"].astype(float).to_numpy())
        fpr_s, tpr_s, _ = roc_curve(y_true, oof_df["p_stacking_oof"].astype(float).to_numpy())
        auc_s = roc_auc_score(y_true, oof_df["p_stacking_oof"].astype(float).to_numpy())

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 4.1), dpi=160, facecolor=BG, gridspec_kw={"width_ratios": [1.25, 1.0]})
        style_ax(ax1)
        ax1.plot(fpr_l1, tpr_l1, color="#38BDF8", lw=1.9, label=f"Tầng 1 (AUC={auc_l1:.4f})")
        ax1.plot(fpr_l2, tpr_l2, color="#34D399", lw=2.0, label=f"Tầng 2 (AUC={auc_l2:.4f})")
        ax1.plot(fpr_s, tpr_s, color="#C084FC", lw=2.4, linestyle="--", label=f"Stacking (AUC={auc_s:.4f})")
        ax1.plot([0, 1], [0, 1], color="#475569", linestyle=":", lw=1.1)
        ax1.set_title(f"3a. Đường cong ROC ({n_oof:,} web)", fontsize=10.0, fontweight="bold", pad=8)
        ax1.set_xlabel("False Positive Rate", fontsize=8.5)
        ax1.set_ylabel("True Positive Rate", fontsize=8.5)
        ax1.grid(color=GRID, linestyle="--", alpha=0.8)
        leg1 = ax1.legend(loc="lower right", frameon=True, facecolor=BG, edgecolor="#334155", fontsize=7.6)
        for t in leg1.get_texts():
            t.set_color(FG)

        style_ax(ax2)
        cm_s = confusion_matrix(y_true, oof_df["pred_stacking"].astype(int).to_numpy())
        ax2.imshow(cm_s, cmap="YlGn", alpha=0.90)
        ax2.set_xticks([0, 1])
        ax2.set_yticks([0, 1])
        ax2.set_xticklabels(["An toàn", "Độc hại"], color=FG, fontsize=8.5)
        ax2.set_yticklabels(["An toàn", "Độc hại"], color=FG, fontsize=8.5)
        ax2.set_xlabel("Dự đoán", fontsize=8.5)
        ax2.set_ylabel("Thực tế", fontsize=8.5)
        ax2.set_title(f"3b. Ma trận Stacking ({n_oof:,})", fontsize=10.0, fontweight="bold", pad=8)
        thresh = cm_s.max() / 2.0
        for r_i in range(2):
            for c_i in range(2):
                val = cm_s[r_i, c_i]
                ax2.text(c_i, r_i, f"{val:,}", ha="center", va="center", fontsize=11, fontweight="bold", color="#FFFFFF" if val > thresh else "#0F172A")

        fig.tight_layout()
        fig.savefig(outs["roc_cm"], dpi=160, facecolor=BG)
        plt.close(fig)

    # 4) Robustness 6 scenarios
    if rob_csv.exists():
        rob_df = pd.read_csv(rob_csv)
        short = ["Gốc", "Đảo\nhttp/https", "Hoa &\nGạch", "Nhái\nchữ", "Thêm\nQuery", "Né tránh\nQuery"][: len(rob_df)]
        fig, ax = plt.subplots(figsize=(7.6, 4.1), dpi=160, facecolor=BG)
        style_ax(ax)
        x = np.arange(len(short))
        w = 0.36
        b1 = ax.bar(x - w / 2, rob_df["F1_Score"], width=w, color="#38BDF8", label="F1-Score")
        b2 = ax.bar(x + w / 2, rob_df["Recall"], width=w, color="#34D399", label="Recall")
        ax.set_xticks(x)
        ax.set_xticklabels(short, fontsize=8.4, color=FG)
        ax.set_ylim(0.75, 1.02)
        ax.set_ylabel("Điểm số (0.0 – 1.0)", fontsize=9)
        ax.set_title("4. Kiểm thử Độ bền 6 Kịch bản (4.000 URL miền mới)", fontsize=10.5, fontweight="bold", pad=10)
        ax.grid(axis="y", color=GRID, linestyle="--", alpha=0.8)
        ax.set_axisbelow(True)
        for rect, val in zip(b1, rob_df["F1_Score"]):
            ax.text(rect.get_x() + rect.get_width() / 2, val + 0.006, f"{val:.4f}", ha="center", fontsize=7.6, fontweight="bold", color="#BAE6FD")
        for rect, val in zip(b2, rob_df["Recall"]):
            ax.text(rect.get_x() + rect.get_width() / 2, val + 0.006, f"{val:.4f}", ha="center", fontsize=7.6, color="#A7F3D0")
        leg = ax.legend(loc="lower right", frameon=True, facecolor=BG, edgecolor="#334155", fontsize=8.0)
        for t in leg.get_texts():
            t.set_color(FG)
        fig.tight_layout()
        fig.savefig(outs["robustness"], dpi=160, facecolor=BG)
        plt.close(fig)

    return outs
