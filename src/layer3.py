"""Conditional visual and text evidence. No direct requests to an inference service."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

import numpy as np

from src.layer2_inspector import (Layer2Report, WARNING_THRESHOLD, _SENSITIVE_PROMPT,
                                  _is_shared_free_hosting, external_destination)
from src.visual import snapshot, identify

MODELS = Path(__file__).resolve().parents[1] / "models"
DOMAINS = {
    "vietcombank": ("vietcombank.com.vn",),
    "bidv": ("bidv.com.vn",),
    "techcombank": ("techcombank.com", "techcombank.com.vn"),
    "mbbank": ("mbbank.com.vn",),
    "vietinbank": ("vietinbank.vn",),
    "acb": ("acb.com.vn",),
    "vpbank": ("vpbank.com.vn",),
    "momo": ("momo.vn",),
    "zalopay": ("zalopay.vn",),
    "vnpay": ("vnpay.vn",),
    "google": (
        "google.com", "google.com.vn", "google.co.uk", "google.co.jp", "google.co.in",
        "google.com.au", "google.com.sg", "google.de", "google.fr", "google.ca",
        "google.co.kr", "google.com.tw", "google.com.br", "deepmind.google",
    ),
    "github": ("github.com",),
    "python": ("python.org",),
    "microsoft": ("microsoft.com", "live.com"),
    "apple": ("apple.com", "icloud.com"),
    "paypal": ("paypal.com",),
    "wikipedia": ("wikipedia.org",),
    "pypi": ("pypi.org",),
}
# Examples of intent, not a labelled training set or a probability calibration.
RISK = (
    "Yêu cầu cung cấp mật khẩu và mã OTP để tránh bị khóa tài khoản.",
    "Xác minh danh tính ngay lập tức nếu không tài khoản sẽ bị đình chỉ.",
    "Yêu cầu nhập mã thẻ ngân hàng hoặc mã bảo mật để nhận thưởng.",
    "Please verify your account immediately to avoid suspension.",
    "Enter your password and verification code to unlock your account.",
    "Submit your card details to claim your prize.",
)
CONTROL = (
    "Không cung cấp mật khẩu và mã OTP cho bất kỳ ai. Cảnh giác lừa đảo.",
    "Hướng dẫn bảo vệ tài khoản, đổi mật khẩu và phòng chống lừa đảo.",
    "Đăng nhập vào tài khoản của bạn. Quên mật khẩu?",
    "Never share your password or one-time code with anyone.",
    "How to spot scams and protect your account.",
    "Sign in to your account. Forgot your password?",
)
BLOCKED = re.compile(r"appears to be from an automated process|verify you are human|"
                     r"checking your browser|enable javascript and cookies to continue|"
                     r"access denied|xác minh bạn là con người", re.I)


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    directory = MODELS / "minilm"
    tok = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tok.enable_truncation(max_length=128)
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(directory / "model_quint8_avx2.onnx"), opts,
                                   providers=["CPUExecutionProvider"])

    def embed(texts):
        tokens = tok.encode_batch(list(texts))
        ids = np.array([row.ids for row in tokens], dtype=np.int64)
        mask = np.array([row.attention_mask for row in tokens], dtype=np.int64)
        hidden = session.run(None, {"input_ids": ids, "attention_mask": mask,
                                    "token_type_ids": np.zeros_like(ids)})[0]
        vec = (hidden * mask[:, :, None]).sum(axis=1)
        return vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9)
    return embed, embed(RISK + CONTROL)


_GUIDANCE = re.compile(
    r"(?:cảnh báo|đề phòng|nhận diện).{0,55}(?:chiêu trò|thủ đoạn|lừa đảo|giả mạo)"
    r"|(?:nếu|khi).{0,45}(?:sai|thất bại)\s+(?:quá\s+)?\d+\s+lần", re.I)
_THREAT = re.compile(r"khóa|khoá|tạm ngưng|đình chỉ|vô hiệu hóa|suspend|lockout|blocked|disabled", re.I)
_NEGATED = re.compile(r"(?:không|đừng|chớ|tuyệt đối không|never|do not|don't)(?: bao giờ| được| nên)?\s*$", re.I)
_CUE = re.compile(r"otp|mật khẩu|xác (?:minh|thực)|verify|password|đình chỉ|suspend|khóa|khoá", re.I)


def direct_pressure(text):
    # Scope negation to the actual request, not a warning elsewhere on the page.
    for m in _SENSITIVE_PROMPT.finditer(text):
        start = max(text.rfind(c, 0, m.start()) for c in ".!?\n") + 1
        sentence = re.split(r"[.!?\n]", text[start:m.end()+130], maxsplit=1)[0]
        if _GUIDANCE.search(sentence):
            continue
        before = text[max(0, m.start()-60):m.start()]
        if _NEGATED.search(before) or re.search(r"(lừa đảo|giả mạo|scammers?)\s+(?:yêu cầu|ask)\s*(?:bạn|you to)?\s*$", before, re.I):
            continue
        if _THREAT.search(text[max(0,m.start()-130):m.end()+130]):
            return True
    return False


def intent(text):
    lines = [s.strip() for s in re.split(r"[\n.!?]+", text) if len(s.strip()) >= 5]
    if not lines:
        return 0., False
    embed, anchors = encoder()
    chunks = list(dict.fromkeys(line[i:i+300] for line in lines for i in range(0, len(line), 240)))
    if len(chunks) <= 64:
        samples = chunks
    else:
        # Screen the whole page for instructions, then spread the encoder budget
        # across cue-bearing passages AND the full range of positions.
        cues = [s for s in chunks if _CUE.search(s)]
        def evenly(seq, n):
            return [seq[i] for i in np.linspace(0,len(seq)-1,min(n,len(seq)),dtype=int)]
        samples = list(dict.fromkeys(evenly(cues, 40) + evenly(chunks, 64-min(40,len(cues)))))
    sim = np.vstack([embed(samples[i:i+8]) @ anchors.T for i in range(0,len(samples),8)])
    risk = sim[:, :len(RISK)].max(axis=1)
    neutral = sim[:, len(RISK):].max(axis=1)
    # A deadline plus a threatened consequence is stronger than urgency alone.
    pressure = np.array([bool(re.search(r"\b(ngay|lập tức|immediately|now)\b", s, re.I)
                              and re.search(r"khóa|tạm ngưng|đình chỉ|suspend|lockout", s, re.I))
                         for s in samples])
    guidance = np.array([bool(re.search(r"cảnh báo lừa đảo|cảnh giác|không (?:bao giờ )?(?:chia sẻ|cung cấp)"
                                        r"|never (?:share|give)|beware of|scam alert", s, re.I)
                              or _GUIDANCE.search(s))
                         for s in samples])
    triggered = (risk >= .64) & (risk - neutral >= np.where(pressure, .04, .08)) & ~guidance
    return float(risk[triggered].max() if triggered.any() else risk.max()), bool(triggered.any() or direct_pressure(text))


@dataclass
class Evidence:
    score: float
    error: str = ""
    signals: list[str] = field(default_factory=list)
    png: bytes = field(default=b"", repr=False)
    assets: int = 0
    sensitive: int = 0
    chars: int = 0
    semantic: float | None = None
    fused: float | None = None


@lru_cache(maxsize=4)
def _load_fusion_record(mtime_ns: int) -> dict:
    return json.loads((MODELS / "layer3_fusion.json").read_text(encoding="utf-8"))


def fusion(p1, report):
    path = MODELS / "layer3_fusion.json"
    record = _load_fusion_record(path.stat().st_mtime_ns)
    values = (p1, report.layer2_ml_prob, report.layer2_rule_risk)
    logit = record["intercept"] + np.dot(record["coefficients"], values)
    return 1 / (1 + math.exp(-logit))


def assess(view, report, p1, base, threshold):
    result = Evidence(base, png=view["png"], assets=view["assets"],
                      sensitive=view["sensitive"], chars=len(view["text"].strip()))
    if BLOCKED.search(view["text"][:1200]) or not (result.chars or result.sensitive):
        result.error = "Trang trống hoặc đang chặn truy cập tự động."
        return result
    parsed = urlsplit(report.final_url or report.url)
    host = (parsed.hostname or "").lower().rstrip(".")
    found = identify(view)
    foreign = False
    official = False
    for brand, (logo, layout) in found.items():
        matched = any(host == d or host.endswith("." + d) for d in DOMAINS[brand])
        foreign |= not matched
        official |= matched
        fmt = "logo" if logo >= .90 else "bố cục"
        result.signals.append(f"Khớp {fmt} {brand} ({max(logo,layout):.0%}). " +
                              ("Tên miền nằm trong danh sách đối chiếu." if matched else
                               "Tên miền ngoài danh sách đối chiếu."))
    if not found:
        result.signals.append("Không khớp mẫu hình ảnh nào trong thư viện hiện có.")
    try:
        result.semantic, urgent = intent(view["text"])
    except Exception as exc:
        urgent = direct_pressure(view["text"])
        result.signals.append(f"MiniLM không khả dụng ({type(exc).__name__}). Kiểm tra scripts/setup_layer3.py.")
    if urgent:
        result.signals.append("Nội dung gần với yêu cầu xác minh gấp hoặc cung cấp thông tin nhạy cảm.")
    external = any(external_destination(report.final_url or report.url, a) for a in view["actions"] if a)
    if external:
        result.signals.append("Biểu mẫu có ô nhạy cảm trỏ đến tên miền đăng ký khác.")
    if result.sensitive:
        result.signals.append(f"Thấy {result.sensitive} ô mật khẩu, mã xác thực hoặc thông tin thẻ.")
    if report.layer2_ml_prob is not None and (MODELS / "layer3_fusion.json").exists():
        result.fused = fusion(p1, report)

    # Reweight only when there is corroboration. Never clear an existing hard alert.
    score = base
    if result.sensitive and (urgent or foreign or external):
        score = max(base, .80, result.fused or 0.)
        result.signals.append("Nâng cảnh báo vì có ô nhạy cảm kèm dấu hiệu bất thường.")
    elif urgent or (foreign and any(v[1] >= .96 for v in found.values())):
        score = max(base, WARNING_THRESHOLD)
    elif (official and not foreign and not result.sensitive and result.semantic is not None
          and parsed.scheme == "https" and report.ssl_valid is True
          and host.removeprefix("www.") == (report.hostname or "").lower().rstrip(".").removeprefix("www.")
          and not report.hard_security_alert and not _is_shared_free_hosting(host)
          and report.layer2_rule_risk < .35 and result.fused is not None and base < threshold):
        score = min(base, max(report.layer2_ml_prob, (base + result.fused) / 2))
        if score < base:
            result.signals.append("Giảm điểm nhờ mẫu hình khớp tên miền và mô hình tổng hợp đồng thuận.")
    result.score = round(score, 4) if score != base else base
    return result


def inspect_layer3(report: Layer2Report, p1: float, base: float, threshold: float,
                   *, fetch_assets=True) -> Evidence:
    if not report.has_web_data or not report.snapshot_html:
        return Evidence(base, error="Không có HTML hợp lệ để dựng trang.")
    try:
        view = snapshot(report.final_url or report.url, report.snapshot_html, fetch_assets=fetch_assets)
        return assess(view, report, p1, base, threshold)
    except Exception as exc:
        return Evidence(base, error=f"Không thể phân tích bản dựng ({type(exc).__name__}).")
