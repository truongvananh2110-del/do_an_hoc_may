"""Giao diện Web Demo Hệ thống Phát hiện URL Độc hại (Đọc động 100% từ outputs/clean_eval/ + Giải thích cục bộ từng URL)."""

from __future__ import annotations

from datetime import datetime
import importlib
import json
import os
from pathlib import Path
import sys
import threading

import joblib
import matplotlib
import numpy as np
import pandas as pd
import streamlit as st

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Streamlit can retain imported modules across a model update while no client
# is connected. Refresh the dependency chain once when a release changes.
from src import features, layer2_inspector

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
from src.decision import decide
from src.feedback_pipeline import (
    add_user_feedback,
    load_feedback_df,
    safe_load_joblib,
    update_feedback_status,
    verify_model_integrity,
)
from src.layer3 import Evidence
from src.layer2_inspector import (
    DEFAULT_THRESHOLD, POLICY_VERSION, Layer2Report,
    inspect_url_layer2, validate_url_input,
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
    if level == "unverified":
        st.warning("Không đủ dữ liệu để xác minh website. " + (l2.fetch_error or "Không đọc được HTML."))
        if p1 >= threshold:
            st.warning(f"Riêng chuỗi URL có điểm rủi ro cao ({p1:.1%}). Không nhập thông tin cá nhân.")
        else:
            st.info("Chỉ có điểm từ chuỗi URL. Chưa thể xác nhận nội dung trang.")
        return
    if level == "high":
        st.error(f"Nguy cơ cao ({score:.1%}). Không nhập thông tin cá nhân.")
    elif level == "review":
        st.warning("Cần kiểm tra thêm. Có dấu hiệu đáng ngờ hoặc các nguồn thông tin chưa thống nhất.")
        if l2 is not None and p1 >= threshold and score < threshold:
            st.caption(f"Điểm từ chuỗi URL là {p1:.1%}, cao hơn điểm tổng hợp {score:.1%}.")
    else:
        st.success(f"Rủi ro thấp ({score:.1%}). Kết quả này không bảo đảm trang chính chủ.")
    if l2 is None:
        st.caption("Đang phân tích chuỗi URL. Chưa kiểm tra nội dung website.")


def save_feedback(url: str, sub_type: str) -> int:
    return add_user_feedback(url, sub_type, FEEDBACK_PATH)


def _render_df_markdown(df: pd.DataFrame) -> None:
    """Hiển thị DataFrame dạng Markdown tự xuống dòng, không bị cắt ngang."""
    if df.empty:
        st.info("Chưa có dữ liệu bảng này.")
        return
    headers = [str(c).replace("\r", " ").replace("\n", " ").replace("|", "\\|") for c in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for _, row in df.iterrows():
        cells = [
            (
                "—"
                if pd.isna(row[c])
                else str(row[c]).replace("\r", " ").replace("\n", " ").replace("|", "\\|")
            )
            for c in df.columns
        ]
        lines.append("| " + " | ".join(cells) + " |")
    st.markdown("\n".join(lines))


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

    # Add explicit Layer-2 infrastructure evidence bars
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
    colors = ["#DC2626" if v > 0 else "#16A34A" for v in vals]

    fig, ax = plt.subplots(figsize=(9.2, 3.8), dpi=140)
    y_pos = np.arange(len(labels))
    ax.barh(y_pos, vals, color=colors, height=0.58)
    ax.axvline(0.0, color="#334155", linewidth=1.2)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.8)
    ax.invert_yaxis()
    ax.set_xlabel("← Nghiêng về AN TOÀN (Xanh)   |   Đẩy nguy cơ ĐỘC HẠI TĂNG (Đỏ) →", fontsize=8.8)
    ax.set_title("Giải thích cục bộ: So sánh đặc trưng URL và tín hiệu web với dữ liệu đã học", fontsize=10.5, fontweight="bold")
    ax.grid(axis="x", linestyle=":", alpha=0.5)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)
    st.caption(
        "Biểu đồ đối chiếu 23 đặc trưng từ vựng URL và tín hiệu Tầng 2 với phân phối tập huấn luyện "
        "(không phải giá trị SHAP chính xác cho nhánh 150 chiều TF-IDF+SVD)."
    )


def render_evidence(result: Evidence, base: float) -> None:
    with st.expander("Tầng 3 · Giao diện và nội dung", expanded=True):
        if result.error:
            st.info(result.error + " Giữ điểm hai tầng và đánh dấu cần xem xét nếu điểm thấp.")
        else:
            left, right = st.columns(2)
            left.metric("Trước khi xét giao diện", f"{base:.1%}")
            right.metric("Sau khi xét giao diện", f"{result.score:.1%}",
                         f"{(result.score - base)*100:+.1f} điểm phần trăm", delta_color="inverse")
            brand_cnt = len(json.loads(BRAND_SIG_PATH.read_text(encoding="utf-8"))) if BRAND_SIG_PATH.exists() else 0
            st.caption(f"Đã đọc {result.chars:,} ký tự và tải {result.assets} tài nguyên cùng nguồn. "
                       f"Đối chiếu hình ảnh với {brand_cnt} thương hiệu tham chiếu (VN & Quốc tế).")
            for signal in result.signals:
                st.write("• " + signal)
            if result.semantic is not None:
                st.caption(f"Độ tương đồng ngữ nghĩa với câu mẫu cảnh báo {result.semantic:.2f}. "
                           "MiniLM cũng đối chiếu với hướng dẫn an toàn và đăng nhập thông thường.")
            if result.fused is not None:
                st.caption(f"Điểm mô hình tổng hợp thử nghiệm {result.fused:.1%}. "
                           "Chỉ dùng để điều chỉnh khi có bằng chứng bổ sung.")
        if result.png:
            st.image(result.png, width=640, caption="Ảnh bản dựng giới hạn. Trang thật có thể hiển thị khác.")


def main() -> None:
    st.set_page_config(page_title="Hybrid Phishing URL Detector (Zero-Leakage)", page_icon="🛡️", layout="wide")
    st.title("🛡️ Hệ thống Phát hiện URL Độc hại & Đánh giá Tổng quát hóa Tên miền Mới")
    st.caption("Kiểm tra URL và mã nguồn website. Tự động xem thêm giao diện và nội dung khi cần đối chiếu.")

    if not MODEL_PATH.exists():
        st.error(f"Chưa thấy model tại `{MODEL_PATH}`. Hãy chạy `python scripts/train_and_eval.py` trước.")
        return

    model = load_model((POLICY_VERSION, MODEL_PATH.stat().st_mtime_ns))
    l2_model = load_layer2_model((POLICY_VERSION, LAYER2_MODEL_PATH.stat().st_mtime_ns if LAYER2_MODEL_PATH.exists() else 0))
    meta_model = load_meta_model((POLICY_VERSION, META_MODEL_PATH.stat().st_mtime_ns if META_MODEL_PATH.exists() else 0))
    eval_data = load_clean_eval_artifacts()

    url_input = st.text_input("Nhập URL cần kiểm tra:", placeholder="https://example.com hoặc https://claucle.com")
    modes = {"auto": "Tự động", "url": "Chỉ URL", "static": "Chỉ hai tầng", "full": "Luôn kiểm tra sâu"}
    mode = st.radio("Chế độ kiểm tra", list(modes), format_func=modes.get, horizontal=True)
    if mode == "auto":
        st.caption("Tầng 3 chỉ chạy khi có nghi vấn. Trình duyệt tạm dựng bản HTML ngoại tuyến, "
                   "có chạy JavaScript nội tuyến và không tải thêm tài nguyên.")
    elif mode == "full":
        st.caption("Nếu có HTML, Tầng 3 sẽ tải thêm một số tài nguyên HTTPS cùng nguồn và chạy "
                   "JavaScript trong trình duyệt tạm. Có thể mất thêm 5–25 giây.")
    if mode != "url" and l2_model is None:
        st.warning("Thiếu mô hình web. Tầng 2 chỉ áp dụng các luật bảo mật.")
    tuned_thr = float(eval_data["summary"]["layer1_unseen_host_eval"].get("Tuned_Threshold", DEFAULT_THRESHOLD)) if eval_data else DEFAULT_THRESHOLD

    if st.button("Phân tích URL", type="primary"):
        clean_url = url_input.strip()
        is_valid, err_msg = validate_url_input(clean_url)
        if not is_valid:
            st.error(f"❌ {err_msg}")
            return

        p1 = float(model.predict_proba([clean_url])[0, 1])

        l2: Layer2Report | None = None
        if mode != "url":
            with st.spinner("Đang kiểm tra DNS, SSL và phân tích mã nguồn trang (Tầng 2)..."):
                l2 = inspect_url_layer2(clean_url, timeout=3.0, ml_model=l2_model,
                                        capture_html=mode in ("auto", "full"))

        with st.spinner("Đang tổng hợp điểm và đối chiếu giao diện nếu cần…"):
            result = decide(p1, l2, meta_model, tuned_thr, mode)
        final_score = result.score
        render_verdict(result.level, final_score, p1, l2, tuned_thr)

        c1, c2, c3 = st.columns(3)
        c1.metric("Điểm URL", f"{p1:.1%}")
        web_score = l2.layer2_ml_prob if l2 and l2.has_web_data else None
        c2.metric("Điểm mô hình web", f"{web_score:.1%}" if web_score is not None else ("Chưa bật" if l2 is None else "Không có"))
        c3.metric("Điểm tổng hợp", f"{final_score:.1%}" if l2 and l2.has_web_data else ("Chưa xác minh" if l2 else "Chỉ xét URL"))
        st.caption(f"Ngưỡng nguy cơ cao {tuned_thr:.0%}. Các điểm dùng để cảnh báo, không phải xác suất đã kiểm chứng.")

        if result.evidence:
            st.caption("Lý do kiểm tra sâu · " + " ".join(result.reasons))
            render_evidence(result.evidence, result.base)
        elif mode in ("auto", "full"):
            st.caption("Bỏ qua Tầng 3 vì chưa có HTML hợp lệ." if not l2.has_web_data
                       else "Hai tầng đã thống nhất và không có dấu hiệu cần kiểm tra sâu.")
        feat_vals = extract_url_features(clean_url)
        fstats = eval_data["feature_stats"] if eval_data else {}
        with st.expander("🧠 Giải thích cục bộ: Vì sao AI đưa ra kết luận này?", expanded=True):
            render_local_explanation_chart(feat_vals, fstats, p1, l2)
            if l2 is not None:
                if l2.layer2_ml_prob is not None:
                    st.write(f"- **Điểm AI Tầng 2 (ML học từ web sống):** `{l2.layer2_ml_prob:.1%}` | **Luật bảo mật:** `{l2.layer2_rule_risk:.1%}`")
                st.write(f"- **IP phân giải:** `{l2.resolved_ip or 'Không phân giải được'}` (LAN/Nội bộ: `{l2.is_private_ip}`)")
                if l2.ssl_valid is not None:
                    ssl_txt = f"Hợp lệ ({l2.ssl_issuer or 'N/A'}, cấp cách đây {l2.ssl_age_days} ngày)" if l2.ssl_valid else "Không hợp lệ / Lỗi SSL"
                    st.write(f"- **Chứng chỉ SSL/TLS:** {ssl_txt}")
                else:
                    st.write("Chưa xác minh được chứng chỉ TLS.")
                if l2.page_title:
                    st.write(f"- **Tiêu đề trang (`<title>`):** `{l2.page_title}`")
                if l2.fetch_error:
                    st.write(f"- **Trạng thái tải HTML:** `{l2.fetch_error}`")
                for sig in l2.signals:
                    st.write(f"- {sig}")

        feat_df = pd.DataFrame({"Đặc trưng URL (Tầng 1 — Bất biến http/https)": FEATURE_NAMES, "Giá trị": [round(v, 3) for v in feat_vals]})
        with st.expander("Xem chi tiết 23 đặc trưng Tầng 1 đã trích xuất"):
            st.dataframe(feat_df, width="stretch", hide_index=True)

        st.session_state["last_url"] = clean_url

    if "last_url" in st.session_state:
        st.divider()
        st.caption(f"Đóng góp nhãn cho `{st.session_state['last_url']}` vào `data/feedback_urls.csv`:")
        b1, b2 = st.columns(2)
        if b1.button("🚨 Lưu nhãn Độc hại (phishing)"):
            total = save_feedback(st.session_state["last_url"], "phishing")
            st.success(f"Đã lưu! Hiện có {total:,} URL trong data/feedback_urls.csv.")
        if b2.button("✅ Lưu nhãn An toàn (benign)"):
            total = save_feedback(st.session_state["last_url"], "benign")
            st.success(f"Đã lưu! Hiện có {total:,} URL trong data/feedback_urls.csv.")

    st.divider()
    st.subheader("📊 Kết quả thực nghiệm & Vòng lặp Phản hồi")
    st.caption(f"Chính sách {POLICY_VERSION}. Các bảng lịch sử đánh giá URL & HTML tĩnh; "
               "Tab 6 hiển thị benchmark định lượng Tầng 3, toàn vẹn SHA-256 và hàng đợi phản hồi.")
    if eval_data is None:
        st.warning("Chưa tìm thấy `outputs/clean_eval/summary.json`. Hãy chạy `python scripts/train_and_eval.py` để tạo kết quả đánh giá.")
        return

    s = eval_data["summary"]
    audit = s["data_audit"]
    rvh = s["random_vs_host_meta"]
    l1_ev = s["layer1_unseen_host_eval"]
    l2_meta = s["layer2_stacking_meta"]
    live_meta = s.get("live_ood_meta", {})
    if s.get("refresh_mode") == "incremental":
        st.caption(f"Giữ mô hình URL nền và tập kiểm thử cũ. Nhánh tên miền dùng thêm "
                   f"{l1_ev['Extra_Reference_Hosts']} host Tranco tách khỏi tập kiểm thử. "
                   "Bảng so sánh cách chia và dò tham số là kết quả huấn luyện nền. "
                   "Tầng 2 chỉ đánh giá mẫu có HTTP 2xx và HTML.")
    if live_meta and live_meta.get("policy_version") != POLICY_VERSION:
        st.info("Bảng kiểm thử web được lưu trước khi thay đổi cách tính điểm. Các số liệu cũ chưa phản ánh bản đang chạy.")

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "🧹 Canonical Data & 5-Fold Random vs Host",
            "🎯 Tuning & Tầng 1 Unseen-Host",
            f"🧪 Nested 5-Fold Stacking ({l2_meta['n_total_oof_pages']:,} web)",
            "🛡️ Robustness & Live OOD CSV",
            "🔍 Error Analysis & 4 Biểu đồ động",
            "🔄 Tầng 3 Benchmark & Phản hồi",
        ]
    )

    with tab1:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Canonical URL mâu thuẫn đã loại", f"{audit['total_canonical_conflicts_removed']:,}")
        c2.metric("Canonical URL sạch 100%", f"{audit['clean_canonical_urls']:,}", f"{audit['clean_unique_hosts']:,} host")
        c3.metric("Trùng host TB (Random 5-Fold)", f"{rvh['random_mean_host_overlap_pct']}%")
        c4.metric("Trùng host (Host-Disjoint 5-Fold)", f"{rvh['host_disjoint_mean_host_overlap_pct']}%", "0% rò rỉ host")

        st.markdown("**So sánh 4 thuật toán qua ĐỦ 5-Fold CV (`Mean ± Std`, 60,000 URL sạch bất biến giao thức):**")
        _render_df_markdown(eval_data["random_vs_host"][["Che_Do_Chia", "Thuat_Toan", "Acc_Mean_Std", "Prec_Mean_Std", "Rec_Mean_Std", "F1_Mean_Std", "AUC_Mean_Std", "Avg_Train_Sec"]])

    with tab2:
        ci = l1_ev["Bootstrap_95CI"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Accuracy (Unseen Hosts)", f"{l1_ev['Accuracy']:.2%}", f"95% CI: {ci['accuracy_ci95']}")
        m2.metric("F1-Score (thr=" + str(l1_ev["Tuned_Threshold"]) + ")", f"{l1_ev['F1_Score']:.4f}", f"95% CI: {ci['f1_ci95']}")
        m3.metric("ROC-AUC / ECE", f"{l1_ev['ROC_AUC']:.4f}", f"ECE = {l1_ev['ECE']:.4f}")
        m4.metric("Quy mô tập Test độc lập", f"{l1_ev['Test_Rows']:,} URL", f"{l1_ev['Test_Unique_Hosts']:,} host mới")

        st.markdown("**A. Dò siêu tham số nội bộ (3-Fold Group-CV trong tập Train — Slide ML.2 trang 10):**")
        _render_df_markdown(eval_data["tuning"][["Cau_Hinh", "learning_rate", "max_leaf_nodes", "min_samples_leaf", "l2_reg", "GroupCV3_F1", "GroupCV3_Rec", "GroupCV3_AUC", "Avg_Sec"]])
        st.markdown("")
        st.markdown("**B. Hiệu năng từng nhóm tấn công trên tập Unseen-Host (0% trùng host, bất biến `http/https`):**")
        _render_df_markdown(eval_data["l1_per_type"])

    with tab3:
        mw = l2_meta["meta_weights"]
        mc1 = l2_meta["mcnemar_stacking_vs_l1"]
        mc2 = l2_meta["mcnemar_stacking_vs_l2"]
        mc3 = l2_meta["mcnemar_stacking_vs_avg"]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Quy mô Nested 5-Fold OOF", f"{l2_meta['n_total_oof_pages']:,} web", f"{l2_meta['n_unique_hosts']:,} host (0 trùng)")
        k2.metric("McNemar (Stacking vs L1)", f"χ² = {mc1['chi2']}", f"p = {mc1['p_value']:.2e}")
        k3.metric("McNemar (Stacking vs L2)", f"χ² = {mc2['chi2']}", f"p = {mc2['p_value']:.2e}")
        k4.metric("McNemar (Stacking vs Avg)", f"χ² = {mc3['chi2']}", f"p = {mc3['p_value']:.2e}")

        st.markdown(f"**A. Kiểm định chéo theo host trên {l2_meta['n_total_oof_pages']:,} trang có HTML**")
        if "distribution" in s:
            st.caption("Mỗi host có cùng tổng trọng số trong một lớp khi huấn luyện. "
                       "Mô hình web bỏ độ dài HTML, tuổi chứng chỉ, thời hạn còn lại và cờ chứng chỉ mới. "
                       "Các chỉ số theo dòng vẫn chịu ảnh hưởng của host có nhiều URL.")
            st.dataframe(pd.DataFrame(s["distribution"]), width="stretch", hide_index=True)
        _render_df_markdown(eval_data["l2_group_cv"][["Thuat_Toan", "GroupCV5_Acc", "GroupCV5_Rec", "GroupCV5_F1", "GroupCV5_AUC"]])
        st.markdown("")
        st.markdown(f"**B. So sánh công bằng Nested 5-Fold Group-OOF trên TOÀN BỘ {l2_meta['n_total_oof_pages']:,} web sống (0% rò rỉ host):**")
        _render_df_markdown(eval_data["ablation"][["Cau_Hinh", "GroupCV5_F1_Mean_Std", "Accuracy", "Precision", "Recall", "F1_Score", "ROC_AUC", "Brier", "ECE", "FN", "FP"]])

        st.caption("Phương trình dùng ba đầu vào đã chuẩn hóa theo trung bình và độ lệch chuẩn của tập huấn luyện.")
        st.latex(
            rf"P(\text{{Độc hại}}) = \sigma\!\left({mw['p1_url']:+.4f}\cdot p_{{\text{{Tầng 1}}}} "
            rf"{mw['p2_web_ml']:+.4f}\cdot p_{{\text{{Tầng 2 ML}}}} "
            rf"{mw['rule_risk']:+.4f}\cdot r_{{\text{{Rule}}}} {mw['intercept']:+.4f}\right)"
        )
        st.caption(
            f"Trọng số tự học cân bằng: Tầng 2 ML ({mw['share_pct']['p2_web_ml']}%) | "
            f"Tầng 1 URL ({mw['share_pct']['p1_url']}%) | Luật cứng ({mw['share_pct']['rule_risk']}%). "
            f"Tệp kiểm chứng toàn bộ {l2_meta['n_total_oof_pages']:,} dự đoán OOF: `outputs/clean_eval/l2_5fold_oof_predictions.csv`."
        )

    with tab4:
        st.markdown("**A. Kiểm thử Độ bền trên Tên miền Chưa từng gặp (Robustness Study — Bất biến tuyệt đối `http/https` & Hoa/Thường):**")
        _render_df_markdown(eval_data["robustness"][["Kich_Ban", "Accuracy", "Precision", "Recall", "F1_Score", "Delta_F1", "ROC_AUC"]])
        st.markdown("")
        if live_meta.get("scope") == "paired_static":
            st.markdown("**B. So sánh v3 và v4 trên cùng phản hồi HTTPS**")
            st.caption(f"{live_meta['n_benign']} URL đối chứng và {live_meta['n_malicious']} URL do OpenPhish gắn nhãn. "
                       "Không chạy JavaScript, không theo chuyển hướng. Điểm nhị phân dùng ngưỡng 47% và "
                       "dùng điểm URL khi thiếu HTML. Bảng bên dưới tách riêng ca chưa xác minh.")
            rows = []
            for label, data in s["paired_live"].items():
                for group, col in [("Toàn bộ", "full_system_metrics"),("Chỉ trang có HTML","verified_metrics")]:
                    m = data[col]
                    rows.append({"Phiên bản":label,"Phạm vi":group, "Số mẫu":sum(m[k] for k in ("TN","FP","FN","TP")),
                                 "Accuracy":m["Accuracy"],"Recall":m["Recall"],"F1":m["F1_Score"],"FP":m["FP"],"FN":m["FN"]})
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
            st.dataframe(pd.crosstab(eval_data["live_ood"].y_true, eval_data["live_ood"].verdict), width="stretch")
            st.dataframe(eval_data["live_ood"][["sample_id","source","y_true","p1_url","p2_ml","final_prob","verdict"]],width="stretch",hide_index=True)
        elif live_meta.get("scope") == "benign_smoke":
            st.markdown("**B. Kiểm tra trực tiếp trên các trang công khai có nhãn lành tính**")
            st.caption(f"Có {live_meta['n_live_ood']} trang, {live_meta['n_unverified']} trang chưa xác minh. "
                       "Mẫu này chỉ dùng để kiểm tra báo nhầm, chưa đo được tỷ lệ phát hiện trang độc hại.")
            st.dataframe(eval_data["live_ood"][["url","p1_url","p2_ml","final_prob","verdict"]], width="stretch", hide_index=True)
        elif live_meta.get("n_live_ood", 0) > 0:
            lm1 = live_meta["layer1_only_metrics"]
            lmf = live_meta["full_system_metrics"]
            st.markdown(
                f"**B. Kiểm chứng Thực tế Ngoài đời (`outputs/clean_eval/live_ood_verified.csv`, n = {live_meta['n_live_ood']} URL sống, 0% trùng mọi tập dữ liệu cũ):**"
            )
            if live_meta.get("policy_version") == POLICY_VERSION:
                st.caption(f"Có {live_meta['n_unverified']} URL thiếu HTML. Thống kê nhị phân dùng điểm URL cho các ca này, ngưỡng {live_meta['threshold_used']:.0%}.")
            lc1, lc2, lc3, lc4 = st.columns(4)
            lc1.metric("Chỉ Tầng 1 (Acc / F1)", f"{lm1['Accuracy']:.2%}", f"F1={lm1['F1_Score']:.4f} | FP={lm1['FP']}")
            lc2.metric("Hệ thống (Acc / F1)", f"{lmf['Accuracy']:.2%}", f"F1={lmf['F1_Score']:.4f} | FP={lmf['FP']}")
            lc3.metric("Cải thiện Accuracy", f"+{(lmf['Accuracy'] - lm1['Accuracy'])*100:.2f}%", f"Giảm FP: {lm1['FP']} → {lmf['FP']}")
            lc4.metric("95% CI F1 (Live OOD)", str(live_meta.get("bootstrap_95ci_full", {}).get("f1_ci95", "—")), "0% trùng host")
            st.dataframe(
                eval_data["live_ood"][["url", "source", "y_true", "p1_url", "p2_ml", "final_prob", "verdict", "ssl_age_days", "top_signal"]],
                width="stretch",
                hide_index=True,
            )

    with tab5:
        st.markdown("**A. 4 Biểu đồ sinh động 100% từ dữ liệu thực nghiệm sạch:**")
        charts = [
            EVAL_DIR / "01_random_vs_host_5fold.png",
            EVAL_DIR / "03_zero_leakage_5fold_ablation.png",
            EVAL_DIR / "02_roc_and_cm_unseen_host.png",
            EVAL_DIR / "04_robustness_unseen_host.png",
        ]
        if all(c.exists() for c in charts):
            ca, cb = st.columns(2)
            ca.image(str(charts[0]), width="stretch")
            cb.image(str(charts[1]), width="stretch")
            cc, cd = st.columns(2)
            cc.image(str(charts[2]), width="stretch")
            cd.image(str(charts[3]), width="stretch")
        st.markdown("")
        st.markdown("**B. Phân tích các ca Mô hình ĐOÁN SAI thực tế trên tập Unseen-Host (Error Analysis — minh bạch giới hạn):**")
        st.dataframe(eval_data["error_analysis"], width="stretch", hide_index=True)

    with tab6:
        st.markdown("**A. Đánh giá Định lượng Chế độ Tự động có Tầng 3 (Chromium Sandbox + Visual + MiniLM ONNX):**")
        l3b = eval_data.get("layer3_benchmark")
        if l3b:
            ms, ma = l3b["static_2layer_metrics"], l3b["auto_3layer_metrics"]
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Chỉ 2 tầng (F1 / Rec)", f"{ms['F1_Score']:.4f}", f"Rec={ms['Recall']:.1%} | FN={ms['FN']}")
            b2.metric("Tự động 3 tầng (F1 / Rec)", f"{ma['F1_Score']:.4f}", f"Rec={ma['Recall']:.1%} | FN={ma['FN']}")
            b3.metric("Tỷ lệ kích hoạt Tầng 3", f"{l3b['layer3_trigger_rate_pct']}%", f"n={l3b['n_cases']} kịch bản")
            b4.metric("Độ trễ trung vị", f"{l3b['median_latency_ms']:.0f} ms", f"FP={ma['FP']} | TP={ma['TP']}")
            st.dataframe(eval_data["layer3_bench_df"], width="stretch", hide_index=True)
        else:
            st.info("Chưa có `outputs/clean_eval/layer3_benchmark.json`. Chạy `python -B scripts/eval_layer3_benchmark.py`.")

        st.divider()
        st.markdown("**B. Toàn vẹn Mô hình (SHA-256) & Hàng đợi Phản hồi Active Learning (`data/feedback_urls.csv`):**")
        sig_rows = []
        for mp in (MODEL_PATH, LAYER2_MODEL_PATH, META_MODEL_PATH):
            ok_sig, msg_sig = verify_model_integrity(mp)
            sig_rows.append({"Tệp mô hình": mp.name, "Toàn vẹn SHA-256": "✅ Hợp lệ" if ok_sig else "❌ Lỗi", "Chi tiết": msg_sig})
        st.dataframe(pd.DataFrame(sig_rows), width="stretch", hide_index=True)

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
            if ac1.button("✅ Duyệt đưa vào tái huấn luyện (approved)"):
                update_feedback_status(selected_url, "approved", FEEDBACK_PATH)
                st.success("Đã chuyển sang trạng thái `approved`.")
                st.rerun()
            if ac2.button("🗑️ Từ chối (rejected)"):
                update_feedback_status(selected_url, "rejected", FEEDBACK_PATH)
                st.warning("Đã chuyển sang trạng thái `rejected`.")
                st.rerun()
        st.caption(
            "Chỉ các nhãn có trạng thái `approved` mới được đưa vào huấn luyện qua "
            "`python -B scripts/retrain_with_feedback.py` (nhanh cho Tầng 2/Stacker) hoặc thêm `--full` (cả Tầng 1)."
        )


if __name__ == "__main__":
    main()
