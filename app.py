"""Giao diện Web Demo Hệ thống Phát hiện URL Độc hại 3 Tầng (Đọc động 100% từ outputs/clean_eval/ + XAI cục bộ)."""

from __future__ import annotations

from datetime import datetime
import html as html_lib
import importlib
import json
from pathlib import Path
import sys

import matplotlib
import numpy as np
import pandas as pd
import streamlit as st

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Streamlit can retain imported modules across a model update while no client
# is connected. Refresh the dependency chain once when a release changes.
from src import features, layer2_inspector
from src.eval_charts import ensure_dark_eval_charts, ensure_live_eval_charts

ROOT = Path(__file__).resolve().parent
EVAL_DIR = ROOT / "outputs/clean_eval"


def _sync_policy_modules():
    path = EVAL_DIR / "summary.json"
    if not path.exists():
        return
    expected = json.loads(path.read_text(encoding="utf-8")).get("policy_version")
    if not expected or layer2_inspector.POLICY_VERSION == expected:
        return
    importlib.reload(features)
    importlib.reload(layer2_inspector)
    for name in ("src.evidence_models", "src.layer3", "src.decision"):
        if name in sys.modules:
            importlib.reload(sys.modules[name])
    if layer2_inspector.POLICY_VERSION != expected:
        st.error("Phiên bản mã và báo cáo không khớp. Kiểm tra lại bản triển khai trước khi phân tích.")
        st.stop()


_sync_policy_modules()

from src.features import FEATURE_NAMES, extract_url_features  # noqa: E402
from src.decision import Decision, decide
from src.feedback_pipeline import (
    add_user_feedback,
    load_feedback_df,
    safe_load_joblib,
    update_feedback_status,
    verify_model_integrity,
)
from src.layer3 import Evidence
from src.layer2_inspector import (
    DEFAULT_THRESHOLD,
    POLICY_VERSION,
    Layer2Report,
    inspect_url_layer2,
    validate_url_input,
)

MODEL_PATH = ROOT / "models/phishing_detector.joblib"
LAYER2_MODEL_PATH = ROOT / "models/layer2_detector.joblib"
META_MODEL_PATH = ROOT / "models/meta_stacker.joblib"
BRAND_SIG_PATH = ROOT / "models/brand_signatures.json"
FEEDBACK_PATH = ROOT / "data/feedback_urls.csv"

_RISK_ONLY_SCALE: dict[str, float] = {
    "typosquat_similarity": 3.5,
    "has_ip_address": 3.0,
    "has_shortener": 2.2,
    "brand_in_subdomain_or_path": 2.8,
    "suspicious_tld": 2.4,
    "num_at": 2.5,
    "suspicious_keyword_count": 1.2,
}


def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at top right, #13203A 0%, #0B1120 45%, #070B14 100%);
            color: #E2E8F0;
        }
        section[data-testid="stSidebar"] {
            background: #0D1424;
            border-right: 1px solid rgba(148, 163, 184, 0.14);
        }
        .block-container {
            padding-top: 3.1rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
        }
        /* Hero Banner */
        .hero-card {
            background: linear-gradient(135deg, #0F172A 0%, #172554 52%, #1E3A8A 100%);
            border-radius: 16px;
            padding: 1.55rem 1.85rem;
            color: #F8FAFC;
            margin-bottom: 1.25rem;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.45);
            border: 1px solid rgba(96, 165, 250, 0.25);
        }
        .hero-title {
            font-size: 1.65rem;
            font-weight: 800;
            letter-spacing: -0.02em;
            margin: 0 0 0.35rem 0;
            color: #FFFFFF;
            line-height: 1.25;
        }
        .hero-sub {
            font-size: 0.95rem;
            color: #CBD5E1;
            margin: 0 0 0.95rem 0;
        }
        .badge-row {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
        }
        .pill {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            background: rgba(15, 23, 42, 0.55);
            border: 1px solid rgba(148, 163, 184, 0.28);
            color: #E2E8F0;
            padding: 0.24rem 0.75rem;
            border-radius: 999px;
            font-size: 0.80rem;
            font-weight: 600;
        }
        .pill-ok {
            background: rgba(16, 185, 129, 0.18);
            border-color: rgba(52, 211, 153, 0.45);
            color: #6EE7B7;
        }
        /* Dark bordered containers */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background: rgba(15, 23, 42, 0.72);
            border: 1px solid rgba(148, 163, 184, 0.18) !important;
            border-radius: 14px !important;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
        }
        /* Verdict Banner (Dark SOC Style) */
        .verdict-card {
            border-radius: 14px;
            padding: 1.15rem 1.35rem;
            margin: 0.8rem 0 1.0rem 0;
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-left: 6px solid;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.32);
        }
        .verdict-high {
            background: linear-gradient(90deg, rgba(127, 29, 29, 0.42) 0%, rgba(30, 20, 32, 0.85) 100%);
            border-left-color: #EF4444;
            color: #FECACA;
        }
        .verdict-review {
            background: linear-gradient(90deg, rgba(120, 53, 15, 0.42) 0%, rgba(28, 25, 23, 0.85) 100%);
            border-left-color: #F59E0B;
            color: #FDE68A;
        }
        .verdict-low {
            background: linear-gradient(90deg, rgba(6, 78, 59, 0.45) 0%, rgba(15, 23, 42, 0.88) 100%);
            border-left-color: #10B981;
            color: #A7F3D0;
        }
        .verdict-unverified {
            background: linear-gradient(90deg, rgba(51, 65, 85, 0.45) 0%, rgba(15, 23, 42, 0.88) 100%);
            border-left-color: #94A3B8;
            color: #E2E8F0;
        }
        .verdict-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.5rem;
        }
        .verdict-heading {
            font-size: 1.18rem;
            font-weight: 800;
            margin: 0;
            color: #FFFFFF;
        }
        .verdict-score-badge {
            font-size: 1.02rem;
            font-weight: 800;
            padding: 0.25rem 0.8rem;
            border-radius: 999px;
            background: rgba(15, 23, 42, 0.65);
            border: 1px solid rgba(255, 255, 255, 0.16);
            color: #FFFFFF;
        }
        .verdict-desc {
            font-size: 0.92rem;
            margin: 0.4rem 0 0.75rem 0;
            opacity: 0.95;
        }
        .gauge-track {
            position: relative;
            height: 11px;
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.12);
            overflow: visible;
        }
        .gauge-fill {
            height: 100%;
            border-radius: 999px;
            transition: width 0.3s ease;
        }
        .gauge-thr {
            position: absolute;
            top: -4px;
            bottom: -4px;
            width: 2.5px;
            background: #F8FAFC;
            border-radius: 2px;
            box-shadow: 0 0 6px rgba(255, 255, 255, 0.65);
        }
        .gauge-labels {
            display: flex;
            justify-content: space-between;
            font-size: 0.76rem;
            margin-top: 0.38rem;
            opacity: 0.88;
            font-weight: 600;
        }
        /* Pipeline Stepper */
        .step-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
            margin: 0.45rem 0 1.05rem 0;
        }
        .step-box {
            background: #111827;
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 12px;
            padding: 0.85rem 1.05rem;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
        }
        .step-kicker {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #93C5FD;
            margin-bottom: 0.22rem;
        }
        .step-val {
            font-size: 1.30rem;
            font-weight: 800;
            color: #F8FAFC;
            margin-bottom: 0.15rem;
        }
        .step-sub {
            font-size: 0.81rem;
            color: #94A3B8;
        }
        /* Info Card */
        .info-panel {
            background: #0F172A;
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 12px;
            padding: 0.95rem 1.1rem;
        }
        .info-row {
            display: flex;
            justify-content: space-between;
            gap: 0.75rem;
            padding: 0.40rem 0;
            border-bottom: 1px dashed rgba(148, 163, 184, 0.18);
            font-size: 0.88rem;
        }
        .info-row:last-child {
            border-bottom: none;
        }
        .info-key {
            color: #94A3B8;
            font-weight: 600;
            white-space: nowrap;
        }
        .info-val {
            color: #F1F5F9;
            font-weight: 600;
            text-align: right;
            word-break: break-word;
        }
        .sig-chip {
            background: rgba(30, 41, 59, 0.85);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-left: 3.5px solid #3B82F6;
            border-radius: 8px;
            padding: 0.48rem 0.75rem;
            margin-top: 0.42rem;
            font-size: 0.85rem;
            color: #E2E8F0;
        }
        /* Polish default metric cards & tabs in Dark Mode */
        div[data-testid="stMetric"] {
            background: #111827;
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 12px;
            padding: 0.8rem 1.0rem;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.22);
        }
        /* Clean Sidebar Navigation Menu */
        section[data-testid="stSidebar"] div[role="radiogroup"] {
            gap: 0.35rem;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label {
            background: rgba(15, 23, 42, 0.55);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 10px;
            padding: 0.55rem 0.85rem;
            transition: all 0.15s ease;
            font-weight: 600;
            color: #CBD5E1;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
            border-color: rgba(59, 130, 246, 0.55);
            background: rgba(30, 58, 138, 0.35);
            color: #F8FAFC;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
            background: linear-gradient(135deg, rgba(29, 78, 216, 0.38), rgba(15, 23, 42, 0.85));
            border-color: #3B82F6;
            color: #FFFFFF;
            box-shadow: 0 2px 10px rgba(37, 99, 235, 0.25);
        }
        div[data-testid="stTabs"] button[role="tab"] {
            font-weight: 600;
            padding: 0.55rem 0.95rem;
            border-radius: 8px 8px 0 0;
            color: #CBD5E1;
        }
        div[data-testid="stTabs"] button[aria-selected="true"] {
            color: #60A5FA;
        }
        .sidebar-card {
            background: #111827;
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 10px;
            padding: 0.75rem 0.9rem;
            margin-bottom: 0.8rem;
            font-size: 0.84rem;
            color: #E2E8F0;
            line-height: 1.55;
        }
        .hist-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.4rem;
            padding: 0.34rem 0;
            border-bottom: 1px solid rgba(148, 163, 184, 0.14);
            font-size: 0.80rem;
        }
        .hist-item:last-child { border-bottom: none; }
        .hist-url {
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            max-width: 170px;
            color: #CBD5E1;
        }
        @media (max-width: 768px) {
            .step-grid { grid-template-columns: 1fr; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_resource
def load_model(revision):
    return safe_load_joblib(MODEL_PATH)


@st.cache_resource
def load_layer2_model(revision):
    if LAYER2_MODEL_PATH.exists():
        return safe_load_joblib(LAYER2_MODEL_PATH)
    return None


@st.cache_resource
def load_meta_model(revision):
    if META_MODEL_PATH.exists():
        return safe_load_joblib(META_MODEL_PATH)
    return None


@st.cache_data(ttl=30)
def load_integrity_and_brands(revisions: tuple[int, ...]) -> tuple[list[tuple[bool, str]], int]:
    statuses = [verify_model_integrity(mp) for mp in (MODEL_PATH, LAYER2_MODEL_PATH, META_MODEL_PATH)]
    brand_cnt = len(json.loads(BRAND_SIG_PATH.read_text(encoding="utf-8"))) if BRAND_SIG_PATH.exists() else 0
    return statuses, brand_cnt


@st.cache_data(ttl=15)
def load_clean_eval_artifacts() -> dict | None:
    summary_path = EVAL_DIR / "summary.json"
    if not summary_path.exists():
        return None
    data: dict = {"summary": json.loads(summary_path.read_text(encoding="utf-8"))}
    fstats = EVAL_DIR / "feature_stats.json"
    data["feature_stats"] = json.loads(fstats.read_text(encoding="utf-8")) if fstats.exists() else {}
    l3_bench = EVAL_DIR / "layer3_benchmark.json"
    data["layer3_benchmark"] = json.loads(l3_bench.read_text(encoding="utf-8")) if l3_bench.exists() else None
    for key, fname in [
        ("random_vs_host", "random_vs_host_5fold.csv"),
        ("tuning", "hyperparameter_tuning.csv"),
        ("l1_per_type", "layer1_per_type.csv"),
        ("error_analysis", "error_analysis.csv"),
        ("l2_group_cv", "layer2_group_cv.csv"),
        ("ablation", "layer2_and_stacking_ablation.csv"),
        ("robustness", "robustness_unseen_host.csv"),
        ("live_ood", "live_ood_verified.csv"),
        ("layer3_bench_df", "layer3_benchmark.csv"),
    ]:
        p = EVAL_DIR / fname
        data[key] = pd.read_csv(p) if p.exists() else pd.DataFrame()
    return data


def render_verdict(level: str, score: float, p1: float, l2: Layer2Report | None, threshold: float) -> None:
    pct = max(0.0, min(100.0, score * 100.0))
    thr_pct = max(1.0, min(99.0, threshold * 100.0))

    if level == "unverified":
        cls, fill = "verdict-unverified", "#64748B"
        heading = "⚪ Chưa xác minh được nội dung trang web"
        reason = l2.fetch_error if (l2 and l2.fetch_error) else "Không đọc được HTML hợp lệ từ máy chủ."
        if p1 >= threshold:
            desc = f"{reason} Riêng chuỗi URL đã có điểm rủi ro cao ({p1:.1%}) — không nên nhập thông tin cá nhân."
        else:
            desc = f"{reason} Hiện mới chỉ có điểm phân tích từ chuỗi URL ({p1:.1%})."
    elif level == "high":
        cls, fill = "verdict-high", "#DC2626"
        heading = "🚨 CẢNH BÁO NGUY CƠ CAO"
        desc = "Phát hiện nhiều dấu hiệu lừa đảo hoặc giả mạo. Không nhập mật khẩu, mã OTP hay thông tin thẻ."
    elif level == "review":
        cls, fill = "verdict-review", "#D97706"
        heading = "⚠️ CẦN KIỂM TRA THÊM"
        desc = "Có tín hiệu đáng ngờ hoặc kết quả giữa các tầng chưa thống nhất. Hãy kiểm tra kỹ tên miền trước khi thao tác."
        if l2 is not None and p1 >= threshold and score < threshold:
            desc += f" (Điểm chuỗi URL là {p1:.1%}, cao hơn điểm tổng hợp {score:.1%}.)"
    else:
        cls, fill = "verdict-low", "#059669"
        heading = "✅ RỦI RO THẤP"
        desc = "Chưa phát hiện dấu hiệu giả mạo đáng ngại ở thời điểm kiểm tra. Vẫn nên đối chiếu đúng địa chỉ chính thức."

    if l2 is None and level != "unverified":
        desc += " (Đang ở chế độ Chỉ URL, chưa kiểm tra mã nguồn website.)"

    safe_desc = html_lib.escape(desc)
    st.markdown(
        f"""
        <div class="verdict-card {cls}">
            <div class="verdict-top">
                <div class="verdict-heading">{heading}</div>
                <div class="verdict-score-badge">Điểm rủi ro: {score:.1%}</div>
            </div>
            <div class="verdict-desc">{safe_desc}</div>
            <div class="gauge-track">
                <div class="gauge-fill" style="width:{pct:.1f}%; background:{fill};"></div>
                <div class="gauge-thr" style="left:{thr_pct:.1f}%;" title="Ngưỡng cảnh báo {threshold:.0%}"></div>
            </div>
            <div class="gauge-labels">
                <span>0% An toàn</span>
                <span>Ngưỡng cảnh báo: {threshold:.0%}</span>
                <span>100% Nguy cơ cao</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pipeline_stepper(p1: float, l2: Layer2Report | None, result: Decision, mode: str) -> None:
    l1_sub = "Lexical 23 + TF-IDF SVD 150"

    if l2 is None:
        l2_val, l2_sub = "Đã tắt", "Chế độ Chỉ URL"
    elif not l2.has_web_data:
        l2_val = "Chưa xác minh"
        l2_sub = html_lib.escape((l2.fetch_error or "Không có HTML")[:48])
    else:
        l2_val = f"{l2.layer2_ml_prob:.1%}" if l2.layer2_ml_prob is not None else "Chỉ luật"
        ssl_tag = "TLS OK" if l2.ssl_valid is True else ("TLS Lỗi" if l2.ssl_valid is False else "Thiếu TLS")
        l2_sub = f"HTTP {l2.http_status or '?'} · {ssl_tag} · Luật {l2.layer2_rule_risk:.0%}"

    if result.evidence is not None:
        if result.evidence.error:
            l3_val = "Lỗi dựng trang"
            l3_sub = "Giữ điểm 2 tầng & gắn review"
        else:
            l3_val = f"{result.score:.1%}"
            sem_txt = f"MiniLM {result.evidence.semantic:.2f}" if result.evidence.semantic is not None else "Chromium Sandbox"
            l3_sub = f"Đã kích hoạt · {sem_txt}"
    else:
        l3_val = "Bỏ qua" if mode in ("auto", "full") else "Đã tắt"
        if mode in ("auto", "full"):
            l3_sub = "Chưa có HTML hợp lệ" if (l2 is None or not l2.has_web_data) else "Hai tầng đã thống nhất an toàn"
        else:
            l3_sub = "Không bật kiểm tra sâu"

    st.markdown(
        f"""
        <div class="step-grid">
            <div class="step-box">
                <div class="step-kicker">Tầng 1 · Phân loại URL</div>
                <div class="step-val">{p1:.1%}</div>
                <div class="step-sub">{l1_sub}</div>
            </div>
            <div class="step-box">
                <div class="step-kicker">Tầng 2 · Web, DNS &amp; TLS</div>
                <div class="step-val">{l2_val}</div>
                <div class="step-sub">{l2_sub}</div>
            </div>
            <div class="step-box">
                <div class="step-kicker">Tầng 3 · Chromium &amp; MiniLM</div>
                <div class="step-val">{l3_val}</div>
                <div class="step-sub">{l3_sub}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def save_feedback(url: str, sub_type: str) -> int:
    return add_user_feedback(url, sub_type, FEEDBACK_PATH)


def compute_lexical_contributions(feat_vals: list[float], feat_stats: dict) -> list[tuple[str, float]]:
    """Compute sign-consistent lexical feature contributions without variance-ratio sign flips."""
    items: list[tuple[str, float]] = []
    for fname, val in zip(FEATURE_NAMES, feat_vals):
        if fname in _RISK_ONLY_SCALE:
            if val > 0:
                score = float(min(3.5, val * _RISK_ONLY_SCALE[fname]))
                items.append((f"[URL] {fname}={val:.2f}", score))
            continue
        st_f = feat_stats.get(fname) if feat_stats else None
        if not st_f:
            continue
        b_m, b_s = float(st_f["benign_mean"]), float(st_f["benign_std"])
        m_m, m_s = float(st_f["malicious_mean"]), float(st_f["malicious_std"])
        if abs(m_m - b_m) < 1e-4:
            continue
        pooled_std = float(np.sqrt(0.5 * (b_s * b_s + m_s * m_s)))
        mid = 0.5 * (b_m + m_m)
        sign = 1.0 if m_m > b_m else -1.0
        direction = float(np.clip(((val - mid) / max(pooled_std, 1e-3)) * sign, -3.0, 3.0))
        if abs(direction) >= 0.35:
            items.append((f"[URL] {fname}={val:.2f}", direction))
    return items


def render_local_explanation_chart(feat_vals: list[float], feat_stats: dict, p1: float, l2: Layer2Report | None) -> None:
    """Biểu đồ giải thích cục bộ: chỉ rõ yếu tố nào của URL này đẩy rủi ro TĂNG (đỏ) hay GIẢM (xanh)."""
    items: list[tuple[str, float]] = compute_lexical_contributions(feat_vals, feat_stats)

    if l2 is not None:
        if l2.typosquat_similarity >= 0.76:
            items.append((f"[L2] Nhái thương hiệu ({l2.typosquat_similarity:.0%})", 3.5))
        if l2.ssl_valid is True and l2.ssl_age_days is not None:
            if l2.ssl_age_days >= 180:
                items.append((f"[L2] SSL hợp lệ lâu năm ({l2.ssl_age_days} ngày)", -2.6))
            elif l2.ssl_age_days <= 30:
                items.append((f"[L2] SSL mới cấp ({l2.ssl_age_days} ngày)", 1.6))
        elif l2.ssl_valid is False:
            items.append(("[L2] Chứng chỉ SSL lỗi/không hợp lệ", 2.8))
        if l2.has_password_form and l2.external_form_action:
            items.append(("[L2] Form mật khẩu gửi ra miền ngoài", 3.4))
        if l2.layer2_ml_prob is not None:
            items.append((f"[L2] AI Web/SSL ({l2.layer2_ml_prob:.0%})", float((l2.layer2_ml_prob - 0.5) * 6.0)))
    items.append((f"[L1] AI URL ({p1:.0%})", float((p1 - 0.5) * 5.0)))

    items.sort(key=lambda kv: abs(kv[1]), reverse=True)
    top = items[:9]
    if not top:
        return

    labels = [k for k, _ in top]
    vals = [v for _, v in top]
    colors = ["#EF4444" if v > 0 else "#10B981" for v in vals]

    fig, ax = plt.subplots(figsize=(7.8, 3.9), dpi=150)
    fig.patch.set_facecolor("#0F172A")
    ax.set_facecolor("#111827")
    y_pos = np.arange(len(labels))
    bars = ax.barh(y_pos, vals, color=colors, height=0.58, edgecolor="none", alpha=0.92)
    ax.axvline(0.0, color="#64748B", linewidth=1.2)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.8, color="#E2E8F0")
    ax.tick_params(axis="x", colors="#94A3B8")
    ax.invert_yaxis()
    max_abs = max(abs(v) for v in vals) + 0.72
    ax.set_xlim(-max_abs, max_abs)
    for bar, v in zip(bars, vals):
        offset = 0.08 if v >= 0 else -0.08
        ha = "left" if v >= 0 else "right"
        ax.text(
            v + offset,
            bar.get_y() + bar.get_height() / 2,
            f"{v:+.2f}",
            va="center",
            ha=ha,
            fontsize=8.0,
            fontweight="bold",
            color="#FCA5A5" if v > 0 else "#6EE7B7",
        )
    ax.set_xlabel("← Nghiêng về AN TOÀN (Xanh)   |   Đẩy nguy cơ ĐỘC HẠI TĂNG (Đỏ) →", fontsize=8.6, color="#CBD5E1")
    ax.set_title("Giải thích cục bộ (XAI): Mức đóng góp của đặc trưng URL và tín hiệu Web", fontsize=10.2, fontweight="bold", color="#F8FAFC", pad=10)
    ax.grid(axis="x", linestyle="--", alpha=0.25, color="#64748B")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#334155")
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)
    st.caption(
        "Đối chiếu 23 đặc trưng từ vựng URL và tín hiệu Tầng 2 với phân phối tập huấn luyện "
        "(không phải giá trị SHAP chính xác cho nhánh 150 chiều TF-IDF+SVD)."
    )


def render_infra_panel(p1: float, l2: Layer2Report | None) -> None:
    if l2 is None:
        st.markdown(
            """
            <div class="info-panel">
                <div class="info-row"><span class="info-key">Chế độ hiện tại</span><span class="info-val">Chỉ phân tích chuỗi URL</span></div>
                <div class="info-row"><span class="info-key">Điểm AI Tầng 1</span><span class="info-val">"""
            + f"{p1:.1%}"
            + """</span></div>
                <div class="info-row"><span class="info-key">Thanh tra DNS/TLS/HTML</span><span class="info-val">Chưa bật</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption("Chuyển sang chế độ Tự động hoặc Chỉ hai tầng để xem chứng chỉ TLS, địa chỉ IP và phân tích mã nguồn trang.")
        return

    if l2.ssl_valid is True:
        ssl_txt = f"Hợp lệ · {l2.ssl_issuer or 'CA'} ({l2.ssl_age_days} ngày)"
    elif l2.ssl_valid is False:
        ssl_txt = "Lỗi xác thực / Không hợp lệ"
    else:
        ssl_txt = "Chưa xác minh được"

    rows = [
        ("Tên miền gốc", l2.hostname or "—"),
        ("Địa chỉ IP", f"{l2.resolved_ip or 'Không phân giải'} ({'Nội bộ' if l2.is_private_ip else 'Công khai'})"),
        ("Trạng thái HTTP", f"HTTP {l2.http_status}" if l2.http_status else (l2.fetch_error or "Không kết nối")),
        ("Chứng chỉ TLS", ssl_txt),
        ("Điểm AI Tầng 2 / Luật", f"{l2.layer2_ml_prob:.1%} / {l2.layer2_rule_risk:.1%}" if l2.layer2_ml_prob is not None else f"— / {l2.layer2_rule_risk:.1%}"),
        ("Tiêu đề trang", (l2.page_title[:65] + "…") if len(l2.page_title or "") > 65 else (l2.page_title or "—")),
    ]
    rows_html = "".join(
        f'<div class="info-row"><span class="info-key">{html_lib.escape(k)}</span>'
        f'<span class="info-val">{html_lib.escape(str(v))}</span></div>'
        for k, v in rows
    )
    st.markdown(f'<div class="info-panel">{rows_html}</div>', unsafe_allow_html=True)

    if l2.signals:
        st.markdown("**Tín hiệu thanh tra phát hiện:**")
        sigs_html = "".join(f'<div class="sig-chip">{html_lib.escape(s)}</div>' for s in l2.signals[:6])
        st.markdown(sigs_html, unsafe_allow_html=True)


def render_evidence(result: Evidence, base: float, brand_cnt: int) -> None:
    st.markdown("**Phân tích sâu Tầng 3 (Chromium ngoại tuyến · Hình ảnh · MiniLM ONNX)**")
    if result.error:
        st.info(result.error + " Hệ thống giữ nguyên điểm hai tầng và đánh dấu cần xem xét nếu điểm thấp.")
        return
    left, right, sem_col = st.columns(3)
    left.metric("Điểm trước Tầng 3", f"{base:.1%}")
    right.metric(
        "Điểm sau Tầng 3",
        f"{result.score:.1%}",
        f"{(result.score - base) * 100:+.1f} điểm %",
        delta_color="inverse",
    )
    sem_col.metric(
        "Ngữ nghĩa MiniLM",
        f"{result.semantic:.2f}" if result.semantic is not None else "—",
        f"{result.chars:,} ký tự · {brand_cnt} thương hiệu",
    )
    for signal in result.signals:
        st.write("- " + signal)


NAV_PAGES = [
    "🔍 Quét URL",
    "📊 Biểu đồ Trực quan",
    "🧪 Bảng Thực nghiệm",
    "🔄 Tầng 3 & Phản hồi",
]


def render_sidebar(tuned_thr: float, eval_data: dict | None, sha_ok_cnt: int, brand_cnt: int) -> str:
    with st.sidebar:
        st.markdown("### 🛡️ URL Guard · 3 Tầng")
        st.caption(f"Chính sách `{POLICY_VERSION}` · Cục bộ CPU")

        page = st.radio(
            "Chức năng",
            NAV_PAGES,
            index=0,
            key="nav_page",
            label_visibility="collapsed",
        )

        st.divider()
        n_web = eval_data["summary"]["layer2_stacking_meta"]["n_total_oof_pages"] if eval_data else 0
        st.markdown(
            f"""
            <div class="sidebar-card">
                <div><strong>SHA-256:</strong> {'✅' if sha_ok_cnt == 3 else '⚠️'} {sha_ok_cnt}/3 mô hình</div>
                <div><strong>Ngưỡng τ:</strong> <code>{tuned_thr:.0%}</code> · <strong>Logo:</strong> {brand_cnt} mẫu</div>
                <div><strong>Kho web sống:</strong> <code>{n_web:,}</code> trang</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        history: list[dict] = st.session_state.get("scan_history", [])
        if history:
            st.markdown("#### 🕒 Vừa quét")
            icon_map = {"high": "🔴", "review": "🟡", "low": "🟢", "unverified": "⚪"}
            rows_html = "".join(
                f'<div class="hist-item">'
                f'<span class="hist-url" title="{html_lib.escape(h["url"])}">{icon_map.get(h["level"], "⚪")} {html_lib.escape(h["url"])}</span>'
                f'<strong>{h["score"]:.0%}</strong></div>'
                for h in history[:6]
            )
            st.markdown(f'<div class="sidebar-card">{rows_html}</div>', unsafe_allow_html=True)
            if st.button("🗑️ Xóa lịch sử", width="stretch"):
                st.session_state["scan_history"] = []
                st.rerun()

    return page


def main() -> None:
    st.set_page_config(
        page_title="Hệ thống Phát hiện URL Độc hại 3 Tầng",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()

    if not MODEL_PATH.exists():
        st.error(f"Chưa thấy model tại `{MODEL_PATH}`. Hãy chạy `python scripts/train_and_eval.py` trước.")
        return

    model_revs = tuple(mp.stat().st_mtime_ns if mp.exists() else 0 for mp in (MODEL_PATH, LAYER2_MODEL_PATH, META_MODEL_PATH))
    model = load_model((POLICY_VERSION, model_revs[0]))
    l2_model = load_layer2_model((POLICY_VERSION, model_revs[1]))
    meta_model = load_meta_model((POLICY_VERSION, model_revs[2]))
    eval_data = load_clean_eval_artifacts()

    tuned_thr = (
        float(eval_data["summary"]["layer1_unseen_host_eval"].get("Tuned_Threshold", DEFAULT_THRESHOLD))
        if eval_data
        else DEFAULT_THRESHOLD
    )
    sha_statuses, brand_cnt = load_integrity_and_brands(model_revs)
    sha_ok_cnt = sum(1 for ok, _ in sha_statuses if ok)

    # Sidebar Navigation controls what is rendered on main canvas (clean, uncluttered)
    active_page = render_sidebar(tuned_thr, eval_data, sha_ok_cnt, brand_cnt)

    # =========================================================================
    # PAGE 1: QUÉT URL (3 TẦNG) — Tối giản, tập trung, không rối chữ
    # =========================================================================
    if active_page == NAV_PAGES[0]:
        st.markdown(
            f"""
            <div class="hero-card" style="padding:18px 24px; margin-bottom:16px;">
                <div class="hero-title" style="font-size:1.55rem;">🛡️ Kiểm tra URL Độc hại &amp; Lừa đảo (3 Tầng)</div>
                <div class="badge-row" style="margin-top:8px;">
                    <span class="pill pill-ok">✓ SHA-256: {sha_ok_cnt}/3</span>
                    <span class="pill">Tầng 1: URL 173 chiều</span>
                    <span class="pill">Tầng 2: Web/SSL + Stacking</span>
                    <span class="pill">Tầng 3: Chromium + MiniLM</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.container(border=True):
            in_col, btn_col = st.columns([5.2, 1.3], vertical_alignment="bottom")
            url_input = in_col.text_input(
                "Nhập địa chỉ URL cần kiểm tra",
                placeholder="Dán đường dẫn vào đây (ví dụ: https://www.vietcombank.com.vn)",
                key="url_input_box",
            )
            run_clicked = btn_col.button("🔎 Phân tích URL", type="primary", width="stretch")
            if l2_model is None:
                st.warning("Thiếu mô hình web. Tầng 2 chỉ áp dụng các luật bảo mật.")

        mode = "auto"
        if run_clicked:
            clean_url = (url_input or "").strip()
            is_valid, err_msg = validate_url_input(clean_url)
            if not is_valid:
                st.error(f"❌ {err_msg}")
            else:
                p1 = float(model.predict_proba([clean_url])[0, 1])

                with st.spinner("Đang kiểm tra DNS, TLS và HTML tĩnh (Tầng 2)..."):
                    l2 = inspect_url_layer2(
                        clean_url,
                        timeout=3.0,
                        ml_model=l2_model,
                        capture_html=True,
                    )

                with st.spinner("Đang tổng hợp Meta-Stacking & kiểm tra Tầng 3 nếu cần..."):
                    result = decide(p1, l2, meta_model, tuned_thr, mode)

                hist = st.session_state.setdefault("scan_history", [])
                hist.insert(
                    0,
                    {
                        "url": clean_url,
                        "score": result.score,
                        "level": result.level,
                        "time": datetime.now().strftime("%H:%M:%S"),
                    },
                )
                del hist[12:]

                st.session_state["last_scan"] = {
                    "url": clean_url,
                    "mode": mode,
                    "p1": p1,
                    "l2": l2,
                    "result": result,
                    "feat_vals": extract_url_features(clean_url),
                }
                st.session_state["last_url"] = clean_url
                st.rerun()

        last_scan = st.session_state.get("last_scan")
        if last_scan:
            clean_url = last_scan["url"]
            scan_mode = last_scan["mode"]
            p1 = last_scan["p1"]
            l2 = last_scan["l2"]
            result = last_scan["result"]
            feat_vals = last_scan["feat_vals"]

            render_verdict(result.level, result.score, p1, l2, tuned_thr)
            render_pipeline_stepper(p1, l2, result, scan_mode)

            user_notes: list[str] = []
            if l2 is not None and l2.signals:
                user_notes.extend(l2.signals[:2])
            if result.evidence and not result.evidence.error:
                for sig in result.evidence.signals:
                    if not sig.startswith("Không khớp mẫu hình ảnh"):
                        user_notes.append(sig)
            if user_notes:
                chips = "".join(f'<div class="sig-chip">{html_lib.escape(s)}</div>' for s in user_notes[:3])
                st.markdown(chips, unsafe_allow_html=True)

            fstats = eval_data["feature_stats"] if eval_data else {}
            with st.expander("🔬 Xem phân tích kỹ thuật chuyên sâu (XAI, Hạ tầng, Tầng 3 & 23 đặc trưng)", expanded=False):
                col_xai, col_inf = st.columns([1.35, 1.0], gap="large")
                with col_xai:
                    render_local_explanation_chart(feat_vals, fstats, p1, l2)
                with col_inf:
                    st.markdown("**Thông tin hạ tầng & Bằng chứng Tầng 2**")
                    render_infra_panel(p1, l2)

                if result.evidence:
                    st.divider()
                    st.caption("Lý do kích hoạt Tầng 3: " + " ".join(result.reasons))
                    render_evidence(result.evidence, result.base, brand_cnt)
                elif scan_mode in ("auto", "full"):
                    st.caption(
                        "Bỏ qua Tầng 3 vì chưa có HTML hợp lệ."
                        if (l2 is None or not l2.has_web_data)
                        else "Tầng 3 không cần kích hoạt vì hai tầng đầu đã thống nhất."
                    )

                st.divider()
                st.markdown("**23 đặc trưng Lexical Tầng 1 đã trích xuất (bất biến `http/https`)**")
                feat_df = pd.DataFrame({"Đặc trưng URL": FEATURE_NAMES, "Giá trị": [round(v, 3) for v in feat_vals]})
                st.dataframe(feat_df, width="stretch", hide_index=True, height=260)

            fb_c1, fb_c2, fb_c3 = st.columns([2.6, 1.2, 1.2], vertical_alignment="center")
            fb_c1.caption(f"Phản hồi nhãn cho `{clean_url}`:")
            if fb_c2.button("🚨 Gắn nhãn Độc hại", width="stretch"):
                total = save_feedback(clean_url, "phishing")
                st.success(f"Đã lưu vào hàng đợi duyệt! Tổng kho: {total:,} URL.")
            if fb_c3.button("✅ Gắn nhãn An toàn", width="stretch"):
                total = save_feedback(clean_url, "benign")
                st.success(f"Đã lưu vào hàng đợi duyệt! Tổng kho: {total:,} URL.")
        return

    # =========================================================================
    # SHARED METADATA FOR ANALYTICS PAGES (Pages 2, 3, 4)
    # =========================================================================
    if eval_data is None:
        st.warning("Chưa tìm thấy `outputs/clean_eval/summary.json`. Hãy chạy `python scripts/train_and_eval.py` trước.")
        return

    s = eval_data["summary"]
    audit = s["data_audit"]
    rvh = s["random_vs_host_meta"]
    l1_ev = s["layer1_unseen_host_eval"]
    l2_meta = s["layer2_stacking_meta"]
    live_meta = s.get("live_ood_meta", {})
    l3b = eval_data.get("layer3_benchmark")

    # =========================================================================
    # PAGE 2: BIỂU ĐỒ TRỰC QUAN (SOC Dark Mode, tự động cập nhật liên tục)
    # =========================================================================
    if active_page == NAV_PAGES[1]:
        st.markdown("### 📊 Biểu đồ Trực quan Hiệu năng Hệ thống")
        st.caption(f"Tự động đồng bộ trực tiếp từ dữ liệu thực nghiệm mới nhất ({l2_meta['n_total_oof_pages']:,} web sống · 0% rò rỉ miền gốc).")

        hk1, hk2, hk3, hk4 = st.columns(4)
        hk1.metric("Tầng 1 · Unseen-Host F1", f"{l1_ev['F1_Score']:.4f}", f"AUC {l1_ev['ROC_AUC']:.4f} · 0% rò rỉ")
        hk2.metric(
            "Stacking · Nested 5-Fold",
            f"{eval_data['ablation'].iloc[-1]['Accuracy']:.2%}" if not eval_data["ablation"].empty else "—",
            f"F1 {eval_data['ablation'].iloc[-1]['F1_Score']:.4f} · {l2_meta['n_total_oof_pages']:,} web" if not eval_data["ablation"].empty else "",
        )
        if live_meta.get("full_system_metrics"):
            lmf = live_meta["full_system_metrics"]
            hk3.metric("Live OOD (88 URL sống)", f"{lmf['Accuracy']:.2%}", f"AUC {lmf['ROC_AUC']:.4f} · FP={lmf['FP']}")
        else:
            hk3.metric("Live OOD", "—", "Chưa chạy")
        if l3b:
            ma = l3b["auto_3layer_metrics"]
            hk4.metric("Benchmark Tầng 3 (24 ca)", f"Recall {ma['Recall']:.0%}", f"F1 {ma['F1_Score']:.4f} · FN={ma['FN']}")
        else:
            hk4.metric("Benchmark Tầng 3", "—", "Chưa chạy")

        ensure_live_eval_charts(EVAL_DIR, force=False)
        dark_charts = ensure_dark_eval_charts(EVAL_DIR, force=False)
        ca, cb = st.columns(2)
        if dark_charts["cv"].exists():
            ca.image(str(dark_charts["cv"]), width="stretch")
        if dark_charts["ablation"].exists():
            cb.image(str(dark_charts["ablation"]), width="stretch")
        cc, cd = st.columns(2)
        if dark_charts["roc_cm"].exists():
            cc.image(str(dark_charts["roc_cm"]), width="stretch")
        if dark_charts["robustness"].exists():
            cd.image(str(dark_charts["robustness"]), width="stretch")
        return

    # =========================================================================
    # PAGE 3: BẢNG THỰC NGHIỆM (Chi tiết số liệu đối chứng)
    # =========================================================================
    if active_page == NAV_PAGES[2]:
        st.markdown("### 🧪 Bảng Số liệu Thực nghiệm & Đối chứng")
        tab1, tab2, tab3, tab_err = st.tabs(
            [
                "🎯 Tầng 1 & Chống rò rỉ",
                f"🧩 Tầng 2 & Stacking ({l2_meta['n_total_oof_pages']:,} web)",
                "🛡️ Độ bền & Live OOD",
                "🔍 Phân tích Lỗi (30 ca)",
            ]
        )

        with tab1:
            ci = l1_ev["Bootstrap_95CI"]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("URL sạch 100%", f"{audit['clean_canonical_urls']:,}", f"Loại {audit['total_canonical_conflicts_removed']:,} xung đột")
            c2.metric("Rò rỉ host (Random → eTLD+1)", f"{rvh['random_mean_host_overlap_pct']}% → 0%", "0% trùng miền gốc")
            c3.metric("Accuracy (40.001 URL)", f"{l1_ev['Accuracy']:.2%}", f"95% CI: {ci['accuracy_ci95']}")
            c4.metric(f"F1-Score (τ={l1_ev['Tuned_Threshold']})", f"{l1_ev['F1_Score']:.4f}", f"AUC {l1_ev['ROC_AUC']:.4f} · ECE {l1_ev['ECE']:.4f}")

            st.markdown("**A. 5-Fold CV 4 thuật toán (Ngẫu nhiên vs Tách miền gốc eTLD+1):**")
            rvh_df = eval_data["random_vs_host"][
                ["Che_Do_Chia", "Thuat_Toan", "Acc_Mean_Std", "Prec_Mean_Std", "Rec_Mean_Std", "F1_Mean_Std", "AUC_Mean_Std", "Avg_Train_Sec"]
            ].rename(
                columns={
                    "Che_Do_Chia": "Chế độ chia",
                    "Thuat_Toan": "Thuật toán",
                    "Acc_Mean_Std": "Accuracy",
                    "Prec_Mean_Std": "Precision",
                    "Rec_Mean_Std": "Recall",
                    "F1_Mean_Std": "F1-Score",
                    "AUC_Mean_Std": "ROC-AUC",
                    "Avg_Train_Sec": "Giây",
                }
            )
            st.dataframe(rvh_df, width="stretch", hide_index=True)

            st.markdown("**B. Tỷ lệ đoán đúng theo 4 nhóm URL (40.001 URL miền mới):**")
            l1_type_df = eval_data["l1_per_type"].rename(
                columns={
                    "Nhom_URL": "Nhóm URL",
                    "So_Mau_Test": "Số mẫu",
                    "So_Host_Duy_Nhat": "Số host",
                    "Doan_Dung": "Đoán đúng",
                    "Doan_Sai": "Đoán sai",
                    "Ty_Le_Dung_Pct": "Tỷ lệ đúng (%)",
                }
            )
            st.dataframe(l1_type_df, width="stretch", hide_index=True)

            with st.expander("⚙️ Chi tiết dò siêu tham số nội bộ (3-Fold Group-CV)"):
                tune_df = eval_data["tuning"][
                    ["Cau_Hinh", "learning_rate", "max_leaf_nodes", "min_samples_leaf", "l2_reg", "GroupCV3_F1", "GroupCV3_Rec", "GroupCV3_AUC", "Avg_Sec"]
                ].rename(
                    columns={
                        "Cau_Hinh": "Cấu hình",
                        "learning_rate": "LR",
                        "max_leaf_nodes": "Số lá",
                        "min_samples_leaf": "Mẫu/lá",
                        "l2_reg": "L2",
                        "GroupCV3_F1": "F1 (3-Fold)",
                        "GroupCV3_Rec": "Recall",
                        "GroupCV3_AUC": "ROC-AUC",
                        "Avg_Sec": "Giây",
                    }
                )
                st.dataframe(tune_df, width="stretch", hide_index=True)

        with tab2:
            mw = l2_meta["meta_weights"]
            mc1 = l2_meta["mcnemar_stacking_vs_l1"]
            mc2 = l2_meta["mcnemar_stacking_vs_l2"]
            mc3 = l2_meta["mcnemar_stacking_vs_avg"]
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Tập web sống OOF", f"{l2_meta['n_total_oof_pages']:,} web", f"{l2_meta['n_unique_hosts']:,} host")
            k2.metric("McNemar (vs T1)", f"χ² = {mc1['chi2']}", f"p = {mc1['p_value']:.2e}")
            k3.metric("McNemar (vs T2)", f"χ² = {mc2['chi2']}", f"p = {mc2['p_value']:.2e}")
            k4.metric("McNemar (vs 50/50)", f"χ² = {mc3['chi2']}", f"p = {mc3['p_value']:.2e}")

            ab_df = eval_data["ablation"][
                ["Cau_Hinh", "Accuracy", "Precision", "Recall", "F1_Score", "ROC_AUC", "Brier", "ECE", "FP", "FN"]
            ].rename(columns={"Cau_Hinh": "Cấu hình", "F1_Score": "F1-Score", "ROC_AUC": "ROC-AUC"})
            st.dataframe(ab_df, width="stretch", hide_index=True)

            st.latex(
                rf"P(\text{{Độc hại}}) = \sigma\!\left({mw['p1_url']:+.4f}\cdot p_{{\text{{T1}}}} "
                rf"{mw['p2_web_ml']:+.4f}\cdot p_{{\text{{T2}}}} "
                rf"{mw['rule_risk']:+.4f}\cdot r_{{\text{{Rule}}}} {mw['intercept']:+.4f}\right)"
            )
            st.caption(
                f"Tỷ trọng: Tầng 1 ({mw['share_pct']['p1_url']}%) · "
                f"Tầng 2 ({mw['share_pct']['p2_web_ml']}%) · Luật ({mw['share_pct']['rule_risk']}%)."
            )

            with st.expander("📋 5-Fold Group-CV của 4 thuật toán riêng lẻ ở Tầng 2"):
                l2_df = eval_data["l2_group_cv"][
                    ["Thuat_Toan", "GroupCV5_Acc", "GroupCV5_Rec", "GroupCV5_F1", "GroupCV5_AUC"]
                ].rename(
                    columns={
                        "Thuat_Toan": "Thuật toán Tầng 2",
                        "GroupCV5_Acc": "Accuracy",
                        "GroupCV5_Rec": "Recall",
                        "GroupCV5_F1": "F1-Score",
                        "GroupCV5_AUC": "ROC-AUC",
                    }
                )
                st.dataframe(l2_df, width="stretch", hide_index=True)

        with tab3:
            st.markdown("**A. Kiểm thử Độ bền 6 kịch bản (4.000 URL miền mới):**")
            rob_df = eval_data["robustness"][
                ["Kich_Ban", "Accuracy", "Precision", "Recall", "F1_Score", "Delta_F1", "ROC_AUC"]
            ].rename(columns={"Kich_Ban": "Kịch bản biến đổi", "F1_Score": "F1-Score", "Delta_F1": "Δ F1", "ROC_AUC": "ROC-AUC"})
            st.dataframe(rob_df, width="stretch", hide_index=True)

            if live_meta.get("n_live_ood", 0) > 0 and live_meta.get("full_system_metrics"):
                lm1 = live_meta["layer1_only_metrics"]
                lmf = live_meta["full_system_metrics"]
                st.markdown(f"**B. Live OOD ({live_meta['n_live_ood']} URL sống mới tinh, 0% trùng kho):**")
                lc1, lc2, lc3, lc4 = st.columns(4)
                lc1.metric("Chỉ Tầng 1", f"{lm1['Accuracy']:.2%}", f"F1={lm1['F1_Score']:.4f} · FP={lm1['FP']}")
                lc2.metric("Toàn hệ thống", f"{lmf['Accuracy']:.2%}", f"F1={lmf['F1_Score']:.4f} · FP={lmf['FP']}")
                lc3.metric("Giảm báo nhầm", f"{lm1['FP']} → {lmf['FP']}", f"+{(lmf['Accuracy'] - lm1['Accuracy']) * 100:.2f}% Acc")
                lc4.metric("ROC-AUC OOD", f"{lmf['ROC_AUC']:.4f}", f"Precision {lmf['Precision']:.2%}")

                live_df = eval_data["live_ood"][["url", "source", "y_true", "p1_url", "p2_ml", "final_prob", "verdict", "top_signal"]].copy()
                live_df["y_true"] = live_df["y_true"].map({0: "Lành tính", 1: "Độc hại"})
                live_df = live_df.rename(
                    columns={
                        "url": "URL",
                        "source": "Nguồn",
                        "y_true": "Nhãn thật",
                        "p1_url": "Tầng 1",
                        "p2_ml": "Tầng 2",
                        "final_prob": "Điểm cuối",
                        "verdict": "Kết luận",
                        "top_signal": "Tín hiệu nổi bật",
                    }
                )
                st.dataframe(live_df, width="stretch", hide_index=True, height=340)

        with tab_err:
            err_df = eval_data["error_analysis"].copy()
            if "y" in err_df.columns:
                err_df["y"] = err_df["y"].map({0: "Lành tính", 1: "Độc hại"})
            if "pred" in err_df.columns:
                err_df["pred"] = err_df["pred"].map({0: "Lành tính", 1: "Độc hại"})
            err_df = err_df.rename(
                columns={
                    "sub_type": "Nhóm gốc",
                    "host": "Tên miền",
                    "y": "Nhãn thật",
                    "pred": "Dự đoán",
                    "prob": "Xác suất",
                    "Loai_Loi": "Loại lỗi",
                }
            )
            st.dataframe(err_df, width="stretch", hide_index=True, height=440)
        return

    # =========================================================================
    # PAGE 4: TẦNG 3 BENCHMARK & HÀNG ĐỢI ACTIVE LEARNING
    # =========================================================================
    if active_page == NAV_PAGES[3]:
        st.markdown("### 🔄 Tầng 3 (Chromium + MiniLM) & Hàng đợi Active Learning")
        if l3b:
            ms, ma = l3b["static_2layer_metrics"], l3b["auto_3layer_metrics"]
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Chỉ 2 tầng (Static)", f"F1 {ms['F1_Score']:.4f}", f"Recall {ms['Recall']:.1%} · FN={ms['FN']}")
            b2.metric("Tự động 3 tầng", f"F1 {ma['F1_Score']:.4f}", f"Recall {ma['Recall']:.1%} · FN={ma['FN']}")
            b3.metric("Tỷ lệ kích hoạt T3", f"{l3b['layer3_trigger_rate_pct']}%", f"n = {l3b['n_cases']} kịch bản")
            b4.metric("Độ trễ trung vị", f"{l3b['median_latency_ms']:.0f} ms", f"FP={ma['FP']} · TP={ma['TP']}")

            with st.expander("📋 Xem chi tiết 24 kịch bản Benchmark Tầng 3"):
                b_df = eval_data["layer3_bench_df"][
                    ["case_id", "category", "y_true", "score_static_2layer", "score_auto_3layer", "layer3_triggered", "elapsed_ms"]
                ].copy()
                b_df["y_true"] = b_df["y_true"].map({0: "Lành tính", 1: "Độc hại"})
                b_df["layer3_triggered"] = b_df["layer3_triggered"].map({True: "Có", False: "Không"})
                b_df = b_df.rename(
                    columns={
                        "case_id": "Mã ca",
                        "category": "Kịch bản",
                        "y_true": "Nhãn",
                        "score_static_2layer": "2 Tầng",
                        "score_auto_3layer": "3 Tầng",
                        "layer3_triggered": "Chạy T3",
                        "elapsed_ms": "Độ trễ (ms)",
                    }
                )
                st.dataframe(b_df, width="stretch", hide_index=True, height=340)
        else:
            st.info("Chưa có `outputs/clean_eval/layer3_benchmark.json`.")

        st.divider()
        st.markdown("**Hàng đợi Phản hồi Active Learning (`data/feedback_urls.csv`):**")
        fb_df = load_feedback_df(FEEDBACK_PATH)
        user_fb = fb_df[fb_df["source"] == "user_feedback"]
        f1, f2, f3, f4 = st.columns(4)
        f1.metric("Tổng kho phản hồi", f"{len(fb_df):,}")
        f2.metric("Chờ duyệt (pending)", int((user_fb["status"] == "pending").sum()))
        f3.metric("Đã duyệt (approved)", int((user_fb["status"] == "approved").sum()))
        f4.metric("Đã từ chối (rejected)", int((user_fb["status"] == "rejected").sum()))

        pending_fb = user_fb[user_fb["status"] == "pending"]
        if not pending_fb.empty:
            selected_url = st.selectbox("Chọn URL người dùng đóng góp để duyệt:", pending_fb["url"].tolist())
            ac1, ac2 = st.columns(2)
            if ac1.button("✅ Duyệt đưa vào tái huấn luyện (approved)", width="stretch"):
                update_feedback_status(selected_url, "approved", FEEDBACK_PATH)
                st.success("Đã chuyển sang trạng thái `approved`.")
                st.rerun()
            if ac2.button("🗑️ Từ chối (rejected)", width="stretch"):
                update_feedback_status(selected_url, "rejected", FEEDBACK_PATH)
                st.warning("Đã chuyển sang trạng thái `rejected`.")
                st.rerun()
        st.caption(
            f"Toàn vẹn SHA-256: {sha_ok_cnt}/3 tệp hợp lệ · "
            "Chạy `python -B scripts/retrain_with_feedback.py` để học tiếp và tự cập nhật biểu đồ."
        )


if __name__ == "__main__":
    main()
