"""Generate high-DPI (300 DPI) academic diagrams, empirical charts, and live UI screenshots for the formal report."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

OUT = ROOT / "docs/report_figures"
EVAL = ROOT / "outputs/clean_eval"

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#334155"
plt.rcParams["axes.linewidth"] = 0.9


def _box(ax, x, y, w, h, text, fc="#EFF6FF", ec="#1E40AF", tc="#0F172A", fs=9.2, bold=False, lw=1.4):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.015,rounding_size=0.02",
        facecolor=fc, edgecolor=ec, linewidth=lw,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2, y + h / 2, text,
        ha="center", va="center", fontsize=fs,
        fontweight="bold" if bold else "normal", color=tc,
        linespacing=1.28,
    )


def _arrow(ax, x1, y1, x2, y2, color="#334155", label="", lx=None, ly=None, lw=1.5):
    arr = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13, linewidth=lw, color=color)
    ax.add_patch(arr)
    if label:
        ax.text(
            lx if lx is not None else (x1 + x2) / 2,
            ly if ly is not None else (y1 + y2) / 2,
            label, ha="center", va="center", fontsize=8.2, color="#1E293B",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88),
        )


def make_fig_1_1_gb_residual() -> None:
    p = np.linspace(0.01, 0.99, 300)
    r_pos = 1.0 - p
    r_neg = 0.0 - p
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.1), dpi=300)

    z = np.linspace(-6, 6, 300)
    sig = 1.0 / (1.0 + np.exp(-z))
    ax1.plot(z, sig, color="#1D4ED8", lw=2.4, label=r"$\sigma(F(x)) = \frac{1}{1+e^{-F(x)}}$")
    ax1.axhline(0.64, color="#DC2626", ls="--", lw=1.3, label=r"Ngưỡng $\tau = 0.64$ (Tầng 1)")
    ax1.axhline(0.35, color="#D97706", ls=":", lw=1.3, label=r"Ngưỡng xem xét $\tau_{warn} = 0.35$")
    ax1.set_title("Hàm ánh xạ Sigmoid từ điểm log-odds F(x)", fontsize=10.5, fontweight="bold")
    ax1.set_xlabel("Log-odds F(x)")
    ax1.set_ylabel("Xác suất dự đoán p(x)")
    ax1.grid(ls=":", alpha=0.55)
    ax1.legend(fontsize=8.2, loc="lower right")

    ax2.plot(p, r_pos, color="#DC2626", lw=2.4, label="Mẫu độc hại (y = 1): r = 1 - p > 0")
    ax2.plot(p, r_neg, color="#16A34A", lw=2.4, label="Mẫu lành tính (y = 0): r = -p < 0")
    ax2.axhline(0.0, color="#334155", lw=1.0)
    ax2.fill_between(p, 0, r_pos, color="#FEE2E2", alpha=0.45)
    ax2.fill_between(p, 0, r_neg, color="#DCFCE7", alpha=0.45)
    ax2.set_title("Phần dư âm gradient r = y - p định hướng cây tiếp theo", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Xác suất hiện tại p(x)")
    ax2.set_ylabel("Phần dư r = y - p(x)")
    ax2.grid(ls=":", alpha=0.55)
    ax2.legend(fontsize=8.2, loc="upper right")

    fig.tight_layout()
    fig.savefig(OUT / "fig_1_1_gb_residual.png")
    plt.close(fig)


def make_fig_2_1_architecture() -> None:
    fig, ax = plt.subplots(figsize=(11.8, 6.4), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.965, "KIẾN TRÚC TỔNG THỂ HỆ THỐNG PHÁT HIỆN URL ĐỘC HẠI 3 TẦNG (web-evidence-v4)",
            ha="center", va="center", fontsize=12, fontweight="bold", color="#0F172A")

    _box(ax, 0.02, 0.78, 0.22, 0.13, "URL đầu vào\nvalidate_url_input()\nIDNA • Cổng • Cú pháp", fc="#F1F5F9", ec="#475569", fs=8.8, bold=True)
    _box(ax, 0.29, 0.77, 0.33, 0.15, "TẦNG 1: URLDetector (Phân loại URL)\nCanonical URL + PSL (eTLD+1)\n23 Lexical + 150 Char TF-IDF/SVD\nDual HistGradientBoosting + Nhánh gốc", fc="#DBEAFE", ec="#1D4ED8", fs=8.8, bold=True)
    _box(ax, 0.68, 0.77, 0.30, 0.15, "TẦNG 2: Thanh tra Web An toàn\nDNS Dual-Stack (IPv4/IPv6) + Pin IP\nTLS (certifi CA) + HTML tĩnh ≤ 512KB\nWebDetector (RF+ET+HGB Monotone)", fc="#DCFCE7", ec="#15803D", fs=8.8, bold=True)

    _arrow(ax, 0.24, 0.845, 0.29, 0.845)
    _arrow(ax, 0.62, 0.845, 0.68, 0.845, label="p1", ly=0.875)

    _box(ax, 0.24, 0.51, 0.43, 0.16, "TỔNG HỢP META-STACKING & LUẬT BẢO VỆ\nLogisticRegression(C=1, cw={0:1, 1:2})\nĐầu vào chuẩn hóa: [p1, p2_ml, r_rule]\nBảo vệ hậu kiểm: miền đích redirect, free hosting,\ntyposquat ≥ 0.99, form mật khẩu ngoài miền", fc="#EDE9FE", ec="#6D28D9", fs=8.6, bold=True)
    _arrow(ax, 0.455, 0.77, 0.455, 0.67, label="p1", lx=0.425)
    _arrow(ax, 0.74, 0.77, 0.63, 0.67, label="HTTP 2xx + HTML\n(p2, r_rule)", lx=0.69, ly=0.72)

    _box(ax, 0.74, 0.52, 0.24, 0.14, "Chưa xác minh\n(unverified)\nKhi lỗi DNS/TLS, 403/404\nhoặc không có HTML", fc="#FEF3C7", ec="#B45309", fs=8.4)
    _arrow(ax, 0.86, 0.77, 0.86, 0.66, color="#B45309", label="Thiếu HTML", lx=0.915, ly=0.715)

    _box(ax, 0.02, 0.22, 0.45, 0.19, "TẦNG 3: KIỂM TRA SÂU CÓ ĐIỀU KIỆN (Auto / Full)\nKích hoạt: mâu thuẫn L1/L2 • mạo danh • ô nhạy cảm • 35%–τ\n• Chromium Offline Sandbox + chống JS Prototype Pollution\n• Visual Hash đối chiếu 14 thương hiệu (8 VN + 6 Quốc tế)\n• MiniLM-L12-v2 ONNX INT8 (6 câu rủi ro vs 6 câu đối chứng)", fc="#FCE7F3", ec="#BE185D", fs=8.3, bold=True)
    _arrow(ax, 0.36, 0.51, 0.26, 0.41, color="#BE185D", label="Có nghi vấn", lx=0.27, ly=0.465)

    _box(ax, 0.55, 0.23, 0.43, 0.17, "PHÂN MỨC 4 TRẠNG THÁI & GIẢI THÍCH XAI (app.py)\nlow • review • high • unverified\n• Biểu đồ XAI cục bộ (hướng dấu chuẩn hóa, chống đảo dấu)\n• SHA-256 Model Integrity (model_manifest.json)\n• Vòng lặp Active Learning: pending → approved → retrain", fc="#ECFEFF", ec="#0E7490", fs=8.4, bold=True)
    _arrow(ax, 0.54, 0.51, 0.70, 0.40, label="Đủ tin cậy", lx=0.66, ly=0.465)
    _arrow(ax, 0.47, 0.315, 0.55, 0.315, color="#BE185D", label="Đối chứng", ly=0.35)

    _box(ax, 0.02, 0.03, 0.96, 0.11, "QUY TRÌNH HUẤN LUYỆN & KIỂM ĐỊNH KHÔNG RÒ RỈ (scripts/train_and_eval.py & retrain_with_feedback.py)\n1.200.537 URL gốc → 599.096 URL sạch (loại 94.742 xung đột) • Tách Group-CV theo miền gốc eTLD+1 (0% trùng)\n1.762 web Tầng 2 cắt trần ≤ 5 mẫu/miền gốc + root_domain_weights • 58/58 Unit & Integration Tests PASS", fc="#F8FAFC", ec="#64748B", fs=8.6)

    fig.tight_layout()
    fig.savefig(OUT / "fig_2_1_architecture_3layer.png")
    plt.close(fig)


def make_fig_2_2_layer1() -> None:
    fig, ax = plt.subplots(figsize=(11.0, 4.6), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "CHI TIẾT PIPELINE TRÍCH XUẤT ĐẶC TRƯNG 173 CHIỀU & BỘ PHÂN LOẠI TẦNG 1",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color="#0F172A")

    _box(ax, 0.02, 0.38, 0.18, 0.28, "URL thô\n↓\ncanonicalize_url()\nBỏ http/https, www.,\ncổng mặc định,\ntham số utm_*/fbclid", fc="#F1F5F9", ec="#475569", fs=8.5, bold=True)

    _box(ax, 0.25, 0.60, 0.26, 0.25, "Nhánh A: 23 Đặc trưng Lexical\n• Độ dài, ký tự, tỷ lệ số, Entropy\n• PSL eTLD+1, IP, Shortener, TLD\n• Homoglyph + Typosquatting\n• Biên từ thương hiệu\n→ StandardScaler (23 chiều)", fc="#DBEAFE", ec="#1D4ED8", fs=8.3)
    _box(ax, 0.25, 0.15, 0.26, 0.27, "Nhánh B: Char N-gram TF-IDF\n• analyzer='char_wb', (3..5)-gram\n• max_features=10.000, sublinear_tf\n• TruncatedSVD(n_components=150)\n• StandardScaler\n→ 150 chiều ngữ cảnh chuỗi", fc="#DCFCE7", ec="#15803D", fs=8.3)

    _arrow(ax, 0.20, 0.58, 0.25, 0.72)
    _arrow(ax, 0.20, 0.46, 0.25, 0.29)

    _box(ax, 0.56, 0.38, 0.17, 0.28, "FeatureUnion\nGhép 173 chiều\nfloat32\n↓\nSoft Voting:\nHGB_tuned\n+ HGB_reg", fc="#EDE9FE", ec="#6D28D9", fs=8.5, bold=True)
    _arrow(ax, 0.51, 0.72, 0.56, 0.56)
    _arrow(ax, 0.51, 0.29, 0.56, 0.48)

    _box(ax, 0.78, 0.24, 0.20, 0.56, "URLDetector Wrapper\n\n1. Typosquat ≥ 0.99:\n   p1 = max(p1, 0.80)\n\n2. Miền thương hiệu\n   sai TLD (mbbank.ai):\n   p1 = max(p1, 0.70)\n\n3. Miền gốc hậu tố hiếm:\n   Nhánh Logistic roots_\n   (+424 host Tranco)\n\n→ Điểm p1 ∈ [0, 1]", fc="#FEF3C7", ec="#B45309", fs=8.3, bold=True)
    _arrow(ax, 0.73, 0.52, 0.78, 0.52)

    fig.tight_layout()
    fig.savefig(OUT / "fig_2_2_layer1_pipeline.png")
    plt.close(fig)


def make_fig_3_1_security() -> None:
    fig, ax = plt.subplots(figsize=(11.0, 4.5), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.5, 0.94, "CƠ CHẾ PHÒNG THỦ BẢO MẬT ĐA LỚP: CHỐNG SSRF, ZIP BOMB & PROTOTYPE POLLUTION",
            ha="center", va="center", fontsize=11.3, fontweight="bold", color="#0F172A")

    _box(ax, 0.02, 0.54, 0.30, 0.31, "1. Kiểm soát Đầu vào & SSRF\n• Chặn userinfo (user:pass@)\n• Chỉ mở cổng {80,443,8000,8080,8443}\n• getaddrinfo(): kiểm TẤT CẢ IPv4/IPv6\n• Chặn 127.0.0.1, ::1, 169.254.169.254\n• Tắt ProxyHandler({}) mặc định", fc="#FEE2E2", ec="#B91C1C", fs=8.2)
    _box(ax, 0.35, 0.54, 0.30, 0.31, "2. Ghim IP & Kiểm tra sau Redirect\n• _PinnedHTTP/HTTPSHandler nối thẳng IP\n• Triệt tiêu DNS Rebinding (TOCTOU)\n• Kho CA certifi (khắc phục lỗi Windows)\n• Tối đa 5 redirect, kiểm DNS từng hop\n• Kiểm lại TLS & free hosting ở final_url", fc="#DBEAFE", ec="#1D4ED8", fs=8.2)
    _box(ax, 0.68, 0.54, 0.30, 0.31, "3. Chống Zip Bomb & Model Tamper\n• Giới hạn HTML ≤ 512KB cả sau giải nén\n• Từ chối file nhị phân (byte 0x00)\n• Xác thực SHA-256 model_manifest.json\n  trước mọi lệnh joblib.load()\n• Tải MiniLM ONNX kiểm tra SHA-256", fc="#DCFCE7", ec="#15803D", fs=8.2)

    _arrow(ax, 0.32, 0.695, 0.35, 0.695)
    _arrow(ax, 0.65, 0.695, 0.68, 0.695)

    _box(ax, 0.02, 0.08, 0.96, 0.36, "4. Cách ly Tầng 3 (render_worker.py + Dockerfile)\n• Tiến trình con độc lập (python -B -I), giới hạn cưỡng bức 18 giây (os._exit(124)), chạy không quyền root trong Docker\n• Chromium Sandbox + offline=True + MAP * ~NOTFOUND + CSP nghiêm ngặt (form-action 'none'; connect-src 'none')\n• Chống JS Prototype Pollution: add_init_script() đóng băng mọi native DOM/RegExp API dưới token ngẫu nhiên theo phiên\n• Chống phishing dựng DOM trễ: quét tại 550ms và tự đợi thêm 700ms nếu trang trống / chưa có ô nhạy cảm", fc="#FCE7F3", ec="#BE185D", fs=8.6)

    fig.tight_layout()
    fig.savefig(OUT / "fig_3_1_security_layer3.png")
    plt.close(fig)


def make_fig_5_1_live_and_l3() -> None:
    s = json.loads((EVAL / "summary.json").read_text(encoding="utf-8"))
    l3 = json.loads((EVAL / "layer3_benchmark.json").read_text(encoding="utf-8"))
    m1 = s["live_ood_meta"]["layer1_only_metrics"]
    mf = s["live_ood_meta"]["full_system_metrics"]
    s2 = l3["static_2layer_metrics"]
    a3 = l3["auto_3layer_metrics"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.4, 4.4), dpi=300)

    metrics = ["Accuracy", "Precision", "Recall", "F1_Score", "ROC_AUC"]
    labels = ["Accuracy", "Precision", "Recall", "F1-Score", "ROC-AUC"]
    x = np.arange(len(metrics))
    w = 0.36
    v1 = [m1[k] for k in metrics]
    vf = [mf[k] for k in metrics]
    b1 = ax1.bar(x - w / 2, v1, width=w, color="#93C5FD", label="Chỉ Tầng 1 (FP=5, FN=12)")
    b2 = ax1.bar(x + w / 2, vf, width=w, color="#1D4ED8", label="Toàn hệ thống (FP=1, FN=11)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8.8)
    ax1.set_ylim(0.55, 1.08)
    ax1.set_ylabel("Giá trị chỉ số")
    ax1.set_title(f"A. Live OOD thực tế (n={s['live_ood_meta']['n_live_ood']} URL sống, 0% trùng)", fontsize=10, fontweight="bold")
    ax1.grid(axis="y", ls=":", alpha=0.55)
    ax1.legend(loc="lower right", fontsize=8)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.3f}", ha="center", fontsize=7.6, fontweight="bold")

    m3 = ["Accuracy", "Precision", "Recall", "F1_Score"]
    l3_labels = ["Accuracy", "Precision", "Recall", "F1-Score"]
    x2 = np.arange(len(m3))
    vs = [s2[k] for k in m3]
    va = [a3[k] for k in m3]
    c1 = ax2.bar(x2 - w / 2, vs, width=w, color="#A7F3D0", label=f"Chỉ 2 tầng (FN={s2['FN']}, FP={s2['FP']})")
    c2 = ax2.bar(x2 + w / 2, va, width=w, color="#059669", label=f"Tự động 3 tầng (FN={a3['FN']}, FP={a3['FP']})")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(l3_labels, fontsize=8.8)
    ax2.set_ylim(0.55, 1.08)
    ax2.set_ylabel("Giá trị chỉ số")
    ax2.set_title(f"B. Benchmark Tầng 3 (n={l3['n_cases']} kịch bản Chromium+MiniLM)", fontsize=10, fontweight="bold")
    ax2.grid(axis="y", ls=":", alpha=0.55)
    ax2.legend(loc="lower right", fontsize=8)
    for bars in (c1, c2):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.012, f"{h:.3f}", ha="center", fontsize=7.8, fontweight="bold")

    fig.tight_layout()
    fig.savefig(OUT / "fig_5_1_live_ood_and_l3.png")
    plt.close(fig)


def make_fig_5_2_threshold_tradeoff() -> None:
    df = pd.read_csv(EVAL / "l2_5fold_oof_predictions.csv")
    y = df["y_true"].to_numpy()
    p = df["p_stacking_oof"].to_numpy()
    thrs = np.linspace(0.15, 0.85, 71)
    fps, fns, f1s = [], [], []
    for t in thrs:
        pred = (p >= t).astype(int)
        fps.append(int(((y == 0) & (pred == 1)).sum()))
        fns.append(int(((y == 1) & (pred == 0)).sum()))
        f1s.append(f1_score(y, pred))

    fig, ax1 = plt.subplots(figsize=(9.6, 4.2), dpi=300)
    ax1.plot(thrs, fps, color="#DC2626", lw=2.2, label="Số báo nhầm (FP)")
    ax1.plot(thrs, fns, color="#2563EB", lw=2.2, label="Số bỏ sót (FN)")
    ax1.axvline(0.35, color="#D97706", ls=":", lw=1.4, label="Ngưỡng xem xét (0.35)")
    ax1.axvline(0.50, color="#475569", ls="--", lw=1.4, label="Ngưỡng chuẩn OOF (0.50)")
    ax1.axvline(0.64, color="#7C3AED", ls="-.", lw=1.4, label="Ngưỡng cao Tầng 1 (0.64)")
    ax1.set_xlabel("Ngưỡng phân loại trên điểm Stacking")
    ax1.set_ylabel("Số lượng lỗi (mẫu)", color="#0F172A")
    ax1.grid(ls=":", alpha=0.5)

    ax2 = ax1.twinx()
    ax2.plot(thrs, f1s, color="#16A34A", lw=2.2, ls="-", label="F1-Score")
    ax2.set_ylabel("F1-Score", color="#16A34A")
    ax2.set_ylim(0.50, 0.80)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", fontsize=8.0)
    ax1.set_title("Đánh đổi Báo nhầm (FP), Bỏ sót (FN) và F1-Score theo ngưỡng Stacking (n=1.762 web)", fontsize=10.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "fig_5_2_threshold_tradeoff.png")
    plt.close(fig)


def capture_live_ui_screenshots() -> None:
    """Temporarily launch Streamlit on port 8521 and capture crisp screenshots via Playwright."""
    from playwright.sync_api import sync_playwright

    port = 8521
    proc = subprocess.Popen(
        [
            sys.executable, "-B", "-m", "streamlit", "run", str(ROOT / "app.py"),
            f"--server.port={port}", "--server.address=127.0.0.1", "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(40):
            try:
                with urlopen(url + "/_stcore/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.5)
        time.sleep(1.5)

        with sync_playwright() as p:
            browser = None
            for ch in ("chrome", "msedge", None):
                try:
                    browser = p.chromium.launch(channel=ch, headless=True)
                    break
                except Exception:
                    if ch is None:
                        raise
            ctx = browser.new_context(viewport={"width": 1360, "height": 960}, device_scale_factor=2)
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle")
            page.wait_for_timeout(1800)

            # Screenshot 1: Analyze https://claucle.com (URL mode -> shows High Risk + Fixed XAI chart)
            inp = page.get_by_label("Nhập URL cần kiểm tra:")
            inp.fill("https://claucle.com")
            page.get_by_text("Chỉ URL", exact=True).click()
            page.wait_for_timeout(400)
            page.get_by_role("button", name="Phân tích URL").click()
            page.wait_for_timeout(3500)
            page.screenshot(path=str(OUT / "fig_ui_claucle_xai.png"), full_page=False)

            # Screenshot 2: Analyze https://vietcombank.com.vn (Auto mode -> Low risk + SSL valid)
            inp.fill("https://vietcombank.com.vn")
            page.get_by_text("Tự động", exact=True).click()
            page.wait_for_timeout(400)
            page.get_by_role("button", name="Phân tích URL").click()
            page.wait_for_timeout(6000)
            page.screenshot(path=str(OUT / "fig_ui_vietcombank_auto.png"), full_page=False)

            # Screenshot 3: Tab 6 (Layer 3 Benchmark & SHA-256 & Active Learning Queue)
            tab6 = page.get_by_role("tab", name="🔄 Tầng 3 Benchmark & Phản hồi")
            tab6.scroll_into_view_if_needed()
            tab6.click()
            page.wait_for_timeout(1500)
            page.evaluate("window.scrollBy(0, 480)")
            page.wait_for_timeout(500)
            page.screenshot(path=str(OUT / "fig_ui_tab6_benchmark.png"), full_page=False)

            browser.close()
        print("Captured 3 live Streamlit UI screenshots (2x Retina DPI)!")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make_fig_1_1_gb_residual()
    make_fig_2_1_architecture()
    make_fig_2_2_layer1()
    make_fig_3_1_security()
    make_fig_5_1_live_and_l3()
    make_fig_5_2_threshold_tradeoff()
    print("Generated 6 high-DPI Matplotlib diagrams & charts!")
    capture_live_ui_screenshots()


if __name__ == "__main__":
    main()
