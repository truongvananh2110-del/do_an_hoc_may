# -*- coding: utf-8 -*-
"""Generate 2 publication-grade figures for the expanded 65-page report:
1) fig_4_4_idn_homograph.png  - Before vs After IDN Greek/Cyrillic/Punycode fix
2) fig_5_4_active_learning.png - Before vs After 2 Active Learning retrain rounds
"""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = Path(r"C:\Users\Lenovo\Downloads\do_an_hoc_may-main\do_an_hoc_may-main\docs\report_figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.9


def make_idn_fig():
    labels = [
        "fαcebook.com\n(α Hy Lạp)",
        "gοοgle.com\n(ο Hy Lạp)",
        "xn--ggle-0nda.com\n(Punycode DNS)",
        "pаypal.com\n(а Cyrillic)",
        "vietcοmbank.com.vn\n(ο Hy Lạp)",
        "xn--vietcmbank-lqh.com.vn\n(Punycode NH VN)",
    ]
    before = [20.8, 32.0, 47.4, 51.4, 94.0, 95.2]
    after = [80.0, 85.9, 83.6, 92.9, 98.1, 99.6]

    y = np.arange(len(labels))
    h = 0.35

    fig, ax = plt.subplots(figsize=(9.2, 4.8), dpi=220)
    b1 = ax.barh(y - h / 2, before, height=h, color="#94A3B8", label="Trước nâng cấp giải mã IDN/Punycode")
    b2 = ax.barh(y + h / 2, after, height=h, color="#DC2626", label="Sau nâng cấp giải mã IDN/Punycode")

    ax.axvline(64.0, color="#1D4ED8", linestyle="--", linewidth=1.4, label="Ngưỡng cảnh báo Tầng 1 (τ = 64%)")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9.2)
    ax.set_xlim(0, 114)
    ax.set_xlabel("Xác suất độc hại Tầng 1 (%)", fontsize=10, fontweight="bold", color="#0F172A")
    ax.set_title("Hiệu quả vá lỗ hổng tấn công IDN Homograph (Hy Lạp / Cyrillic / Punycode)", fontsize=11.5, fontweight="bold", color="#0F294A", pad=12)
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    ax.set_axisbelow(True)

    for rect, val in zip(b1, before):
        ax.text(val + 1.2, rect.get_y() + rect.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.5, color="#475569")
    for rect, val in zip(b2, after):
        ax.text(val + 1.2, rect.get_y() + rect.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.8, fontweight="bold", color="#991B1B")

    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.6)
    plt.tight_layout()
    out = OUT_DIR / "fig_4_4_idn_homograph.png"
    fig.savefig(out, dpi=220)
    plt.close(fig)
    print("Saved:", out)


def make_al_fig():
    labels = [
        "fakinthefunk.net/#download",
        "log1n-shipmoney.com/",
        "collablad.online/",
        "rotools.app/shaders",
        "121ae2.rialona.at/...php",
        "www.invitenest.vu/",
        "www.expertapp.vu/",
        "allfile...amplifyapp.com/",
        "g5.lu/y4w9e",
    ]
    before = [0.7, 13.7, 31.8, 35.2, 42.5, 64.5, 77.8, 78.5, 94.1]
    after = [86.6, 86.3, 92.6, 96.9, 96.5, 79.5, 87.9, 99.1, 98.7]

    y = np.arange(len(labels))
    h = 0.36

    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=220)
    b1 = ax.barh(y - h / 2, before, height=h, color="#64748B", label="Trước tái huấn luyện (1.762 trang sống)")
    b2 = ax.barh(y + h / 2, after, height=h, color="#0F766E", label="Sau 2 vòng Active Learning (1.780 trang sống)")

    ax.axvline(64.0, color="#DC2626", linestyle="--", linewidth=1.3, label="Ngưỡng cảnh báo cao (64%)")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9.0)
    ax.set_xlim(0, 114)
    ax.set_xlabel("Điểm rủi ro tổng hợp toàn hệ thống (%)", fontsize=10, fontweight="bold", color="#0F172A")
    ax.set_title("Cải thiện khả năng phát hiện 9 trang Phishing sống giàu HTML/HTTPS sau 2 vòng Active Learning", fontsize=11.0, fontweight="bold", color="#0F294A", pad=12)
    ax.grid(axis="x", linestyle=":", alpha=0.6)
    ax.set_axisbelow(True)

    for rect, val in zip(b1, before):
        ax.text(val + 1.0, rect.get_y() + rect.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.3, color="#475569")
    for rect, val in zip(b2, after):
        ax.text(val + 1.0, rect.get_y() + rect.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.6, fontweight="bold", color="#065F46")

    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.5)
    plt.tight_layout()
    out = OUT_DIR / "fig_5_4_active_learning.png"
    fig.savefig(out, dpi=220)
    plt.close(fig)
    print("Saved:", out)


if __name__ == "__main__":
    make_idn_fig()
    make_al_fig()
