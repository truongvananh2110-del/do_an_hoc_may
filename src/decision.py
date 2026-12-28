"""Run the URL and static web models once, then request extra evidence selectively."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from src import layer2_inspector as web, layer3

Mode = Literal["auto", "url", "static", "full"]


@dataclass
class Decision:
    base: float
    score: float
    level: str
    reasons: list[str]
    evidence: layer3.Evidence | None


def deep_check_reasons(p1: float, report: web.Layer2Report, base: float, threshold: float) -> list[str]:
    if not report.has_web_data:
        return []
    reasons = []
    p2 = report.layer2_ml_prob
    if p2 is not None and (p1 >= threshold) != (p2 >= threshold):
        reasons.append("Điểm URL và điểm web nằm ở hai phía của ngưỡng cảnh báo.")
    if report.brand_title_mismatch or report.typosquat_similarity >= .76:
        reasons.append("Tên miền hoặc tiêu đề có dấu hiệu mạo danh thương hiệu.")
    if report.has_password_form or report.has_sensitive_input or report.sensitive_request:
        reasons.append("Trang có ô nhập hoặc yêu cầu liên quan đến mật khẩu, OTP hay thẻ.")
    if web.WARNING_THRESHOLD <= base < threshold:
        reasons.append("Điểm tổng hợp nằm trong vùng cần xem xét.")
    elif not reasons and web.verdict_level(base, p1, report, threshold) == "review":
        reasons.append("Có cảnh báo bảo mật cần đối chiếu với nội dung trang.")
    return reasons


def decide(p1: float, report: web.Layer2Report | None, meta_model=None,
           threshold: float = web.DEFAULT_THRESHOLD, mode: Mode = "auto") -> Decision:
    """Consume the temporary HTML even when rendering is skipped or fails."""
    try:
        base = web.combine_two_layers(p1, report, meta_model)
        if report is None or not report.has_web_data:
            return Decision(base, base, web.verdict_level(base, p1, report, threshold), [], None)

        reasons = deep_check_reasons(p1, report, base, threshold)
        if mode == "full" and not reasons:
            reasons.append("Bạn đã chọn luôn kiểm tra sâu.")
        evidence = None
        if reasons and mode in ("auto", "full"):
            # Automatic runs stay offline after the original HTML request.
            evidence = layer3.inspect_layer3(report, p1, base, threshold, fetch_assets=mode == "full")
        score = evidence.score if evidence and not evidence.error else base
        level = web.verdict_level(score, p1, report, threshold)
        if level == "low" and evidence and (evidence.error or evidence.semantic is None):
            level = "review"
        return Decision(base, score, level, reasons, evidence)
    finally:
        if report is not None:
            report.snapshot_html = ""
