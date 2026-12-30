"""Build a clean, publication-grade 15-slide 16:9 VKU presentation deck (.pptx) from verified metrics."""
from __future__ import annotations

import csv
import json
from pathlib import Path
import shutil
import zipfile

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT.parent
EVAL = ROOT / "outputs/clean_eval"
FIG = ROOT / "docs/report_figures"
MODELS = ROOT / "models"
TEMPLATE_DOCX = PARENT / "Bao_cao_Hoc_may_24NS_Mo_dau.docx"

OUT_MAIN = PARENT / "Slide_Thuyet_trinh_Do_an_Hoc_may.pptx"
OUT_DOCS = ROOT / "docs" / "Slide_Thuyet_trinh_Do_an_Hoc_may.pptx"

# Copy Dark Mode UI preview into docs/report_figures/ if available
SCRATCH_DARK = Path(r"C:\Users\Lenovo\.gemini\antigravity\brain\a04d61e0-cfcb-41ad-bcd0-71f30c6a874a\scratch\ui_dark_preview.png")
UI_DARK_FIG = FIG / "fig_ui_dark_dashboard.png"
if SCRATCH_DARK.exists():
    shutil.copy2(SCRATCH_DARK, UI_DARK_FIG)

# Palette — Clean Academic Navy & Slate
NAVY_DARK = RGBColor(0x0B, 0x19, 0x2C)
NAVY = RGBColor(0x0F, 0x27, 0x44)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_LIGHT = RGBColor(0xDB, 0xEA, 0xFE)
BG_LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
TEXT_MUTED = RGBColor(0x47, 0x55, 0x69)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)
ROW_ALT = RGBColor(0xF1, 0xF5, 0xF9)
GREEN_BG = RGBColor(0xDC, 0xFC, 0xE7)
GREEN_TXT = RGBColor(0x06, 0x5F, 0x46)
RED_BG = RGBColor(0xFE, 0xE2, 0xE2)
RED_TXT = RGBColor(0x99, 0x1B, 0x1B)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)
AMBER_BG = RGBColor(0xFE, 0xF3, 0xC7)
FONT_NAME = "Segoe UI"


def extract_vku_logo(out_path: Path) -> Path | None:
    if not TEMPLATE_DOCX.exists():
        return None
    with zipfile.ZipFile(TEMPLATE_DOCX) as z:
        # image1.png in template is the official VKU logo
        for name in ("word/media/image1.png", "word/media/image2.png"):
            if name in z.namelist():
                out_path.write_bytes(z.read(name))
                return out_path
    return None


def read_csv(name: str) -> list[dict]:
    with (EVAL / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def f_num(val: float | str, d: int = 4) -> str:
    return f"{float(val):.{d}f}".replace(".", ",")


def f_int(val: int | float | str) -> str:
    return f"{int(round(float(val))):,}".replace(",", ".")


def f_pct(val: float | str, d: int = 2) -> str:
    return f_num(float(val) * 100.0, d) + "%"


def set_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left: float, top: float, width: float, height: float,
             fill_color: RGBColor, border_color: RGBColor | None = None,
             radius: bool = False) -> object:
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    if radius and shp.adjustments:
        shp.adjustments[0] = 0.06
    return shp


def add_textbox(slide, left: float, top: float, width: float, height: float, text: str = "",
                size: float = 13.0, bold: bool = False, italic: bool = False,
                color: RGBColor = TEXT_DARK, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.03)
    tf.margin_bottom = Inches(0.03)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.name = FONT_NAME
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = color
    return tb


def add_bullets(slide, left: float, top: float, width: float, height: float,
                items: list[tuple[str, str]], size: float = 12.5, space_after: float = 7.0,
                color: RGBColor = TEXT_DARK, lead_color: RGBColor = NAVY):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18
        r0 = p.add_run()
        r0.text = "▪ "
        r0.font.name = FONT_NAME
        r0.font.size = Pt(size)
        r0.font.bold = True
        r0.font.color.rgb = BLUE
        if lead:
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT_NAME
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color
        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT_NAME
        r2.font.size = Pt(size)
        r2.font.color.rgb = color
    return tb


def add_image_fit(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float,
                  border: bool = True) -> None:
    if not img_path.exists():
        return
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    w = max_w
    h = w / ratio
    if h > max_h:
        h = max_h
        w = h * ratio
    x = left + (max_w - w) / 2.0
    y = top + (max_h - h) / 2.0
    if border:
        add_rect(slide, x - 0.04, y - 0.04, w + 0.08, h + 0.08, WHITE, BORDER, radius=False)
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_table(slide, left: float, top: float, width: float, height: float,
              headers: list[str], rows: list[list[str]], col_ratios: list[float],
              font_size: float = 9.5, left_cols: int = 1, highlight_rows: set[int] | None = None) -> None:
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = shape.table
    total_r = sum(col_ratios)
    for j, r in enumerate(col_ratios):
        tbl.columns[j].width = Inches(width * r / total_r)

    for i, row_vals in enumerate([headers] + rows):
        is_hdr = (i == 0)
        is_hi = bool(highlight_rows and (i - 1) in highlight_rows)
        for j, val in enumerate(row_vals):
            cell = tbl.cell(i, j)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.06)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.fill.solid()
            if is_hdr:
                cell.fill.fore_color.rgb = NAVY
            elif is_hi:
                cell.fill.fore_color.rgb = GREEN_BG
            else:
                cell.fill.fore_color.rgb = ROW_ALT if i % 2 == 0 else WHITE

            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if is_hdr else (PP_ALIGN.LEFT if j < left_cols else PP_ALIGN.RIGHT)
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT_NAME
            r.font.size = Pt(font_size)
            r.font.bold = is_hdr or is_hi
            if is_hdr:
                r.font.color.rgb = WHITE
            elif is_hi:
                r.font.color.rgb = GREEN_TXT
            else:
                r.font.color.rgb = TEXT_DARK


def add_formula_box(slide, left: float, top: float, width: float, height: float,
                    title: str, segments: list[tuple[str, str]], note: str = "",
                    accent: RGBColor = BLUE, eq_size: float = 12.0) -> None:
    """Render a crisp mathematical formula card using Cambria Math and native PowerPoint sub/sup."""
    add_rect(slide, left, top, width, height, WHITE, BORDER, radius=True)
    add_rect(slide, left, top, 0.08, height, accent, None, radius=False)
    add_textbox(slide, left + 0.16, top + 0.06, width - 0.24, 0.28, title, size=10.5, bold=True, color=NAVY)

    # Shaded math strip
    strip_h = 0.52 if note else max(0.50, height - 0.42)
    add_rect(slide, left + 0.16, top + 0.36, width - 0.28, strip_h, ROW_ALT, None, radius=True)
    tb = slide.shapes.add_textbox(Inches(left + 0.20), Inches(top + 0.38), Inches(width - 0.36), Inches(strip_h - 0.04))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    for txt, mode in segments:
        r = p.add_run()
        r.text = txt
        r.font.name = "Cambria Math"
        r.font.size = Pt(eq_size)
        r.font.italic = True
        r.font.bold = False
        r.font.color.rgb = TEXT_DARK
        if mode == "sub":
            r._r.get_or_add_rPr().set("baseline", "-25000")
        elif mode == "sup":
            r._r.get_or_add_rPr().set("baseline", "30000")

    if note:
        add_textbox(slide, left + 0.16, top + 0.38 + strip_h + 0.04, width - 0.28, height - strip_h - 0.46,
                    note, size=9.6, italic=True, color=TEXT_MUTED)


def add_kpi_card(slide, left: float, top: float, width: float, height: float,
                 kicker: str, value: str, sub: str, accent: RGBColor = BLUE) -> None:
    add_rect(slide, left, top, width, height, WHITE, BORDER, radius=True)
    add_rect(slide, left, top, 0.08, height, accent, None, radius=False)
    add_textbox(slide, left + 0.16, top + 0.07, width - 0.22, 0.25, kicker, size=9.5, bold=True, color=TEXT_MUTED)
    add_textbox(slide, left + 0.16, top + 0.30, width - 0.22, 0.42, value, size=20.0, bold=True, color=NAVY)
    add_textbox(slide, left + 0.16, top + 0.72, width - 0.22, 0.30, sub, size=9.2, color=TEXT_MUTED)


def add_chrome(slide, section_tag: str, title: str, slide_num: int, total: int, notes_text: str) -> None:
    set_bg(slide, BG_LIGHT)
    # Top Navy header bar
    add_rect(slide, 0.0, 0.0, 13.333, 0.92, NAVY, None)
    add_rect(slide, 0.0, 0.92, 13.333, 0.05, BLUE, None)
    add_textbox(slide, 0.45, 0.08, 6.0, 0.24, section_tag.upper(), size=9.5, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))
    add_textbox(slide, 0.45, 0.31, 12.4, 0.52, title, size=21.0, bold=True, color=WHITE)

    # Bottom footer bar
    add_rect(slide, 0.0, 7.12, 13.333, 0.38, WHITE, BORDER)
    add_textbox(slide, 0.45, 7.17, 9.5, 0.26,
                "Đồ án Học máy (Lớp 24NS · VKU) — Hệ thống Phát hiện URL Độc hại 3 Tầng (web-evidence-v4)",
                size=9.0, color=TEXT_MUTED)
    add_textbox(slide, 11.4, 7.17, 1.5, 0.26, f"Trang {slide_num} / {total}",
                size=9.5, bold=True, color=NAVY, align=PP_ALIGN.RIGHT)

    if notes_text:
        slide.notes_slide.notes_text_frame.text = notes_text


def build_deck() -> None:
    s = json.loads((EVAL / "summary.json").read_text(encoding="utf-8"))
    l3b = json.loads((EVAL / "layer3_benchmark.json").read_text(encoding="utf-8"))
    rvh = read_csv("random_vs_host_5fold.csv")
    tune = read_csv("hyperparameter_tuning.csv")
    l1_type = read_csv("layer1_per_type.csv")
    ab = read_csv("layer2_and_stacking_ablation.csv")
    rob = read_csv("robustness_unseen_host.csv")

    a = s["data_audit"]
    l1 = s["layer1_unseen_host_eval"]
    l2m = s["layer2_stacking_meta"]
    live = s["live_ood_meta"]
    mw = l2m["meta_weights"]

    logo_path = extract_vku_logo(FIG / "vku_logo.png")

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    TOTAL = 16

    # =========================================================================
    # SLIDE 1: TRANG BÌA VKU
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    set_bg(sl, NAVY_DARK)
    add_rect(sl, 0.0, 0.0, 0.28, 7.5, BLUE)
    add_rect(sl, 0.28, 0.0, 0.07, 7.5, AMBER)
    add_rect(sl, 0.85, 0.45, 11.7, 1.05, RGBColor(0x13, 0x26, 0x42), RGBColor(0x2B, 0x4C, 0x7E), radius=True)
    if logo_path and logo_path.exists():
        add_rect(sl, 1.05, 0.56, 1.65, 0.83, WHITE, None, radius=True)
        add_image_fit(sl, logo_path, 1.10, 0.59, 1.55, 0.77, border=False)
    add_textbox(sl, 2.9, 0.56, 9.3, 0.42, "TRƯỜNG ĐẠI HỌC CÔNG NGHỆ THÔNG TIN & TRUYỀN THÔNG VIỆT – HÀN (VKU)",
                size=13.5, bold=True, color=WHITE)
    add_textbox(sl, 2.9, 0.98, 9.3, 0.36, "KHOA KỸ THUẬT MÁY TÍNH & ĐIỆN TỬ  ·  BÁO CÁO ĐỒ ÁN HỌC PHẦN HỌC MÁY",
                size=11.0, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))

    add_textbox(sl, 0.85, 1.85, 11.8, 0.36, "ĐỀ TÀI NGHIÊN CỨU & TRIỂN KHAI", size=12.0, bold=True, color=AMBER)
    add_textbox(sl, 0.85, 2.22, 11.8, 1.65,
                "XÂY DỰNG HỆ THỐNG PHÁT HIỆN URL LỪA ĐẢO VÀ MÃ ĐỘC ĐA TẦNG\n"
                "KẾT HỢP GRADIENT BOOSTING, ĐẶC TRƯNG LEXICAL – TF-IDF,\n"
                "THANH TRA WEB AN TOÀN VÀ PHÂN TÍCH NGỮ NGHĨA",
                size=24.0, bold=True, color=WHITE)

    # Highlight badges
    for idx, txt in enumerate([
        "0% Rò rỉ miền gốc (eTLD+1)",
        "Phòng thủ SSRF & IDN Homograph",
        "Chromium + MiniLM ONNX",
        "59/59 Tests PASS · SHA-256",
    ]):
        add_rect(sl, 0.85 + idx * 2.96, 4.02, 2.82, 0.42, RGBColor(0x1E, 0x3A, 0x8A), RGBColor(0x60, 0xA5, 0xFA), radius=True)
        add_textbox(sl, 0.85 + idx * 2.96, 4.07, 2.82, 0.32, txt, size=10.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER)

    # Team & Advisor Box
    add_rect(sl, 0.85, 4.72, 7.2, 2.18, RGBColor(0x13, 0x26, 0x42), RGBColor(0x2B, 0x4C, 0x7E), radius=True)
    add_textbox(sl, 1.08, 4.82, 6.8, 0.32, "NHÓM SINH VIÊN THỰC HIỆN (LỚP 24NS)", size=11.0, bold=True, color=AMBER)
    add_textbox(sl, 1.08, 5.16, 6.8, 1.65,
                "1. Trần Văn Khánh Toàn  —  24NS065          4. Nguyễn Thị Thanh Huyền  —  24NS026\n"
                "2. Lê Đức Tình              —  24NS064          5. Phạm Anh Tú                   —  24NS067\n"
                "3. Trương Văn Anh         —  24NS002",
                size=11.8, color=WHITE)

    add_rect(sl, 8.28, 4.72, 4.27, 2.18, RGBColor(0x13, 0x26, 0x42), RGBColor(0x2B, 0x4C, 0x7E), radius=True)
    add_textbox(sl, 8.50, 4.82, 3.85, 0.32, "GIẢNG VIÊN HƯỚNG DẪN", size=11.0, bold=True, color=AMBER)
    add_textbox(sl, 8.50, 5.22, 3.85, 0.45, "ThS. Nguyễn Đỗ Công Pháp", size=15.0, bold=True, color=WHITE)
    add_textbox(sl, 8.50, 6.18, 3.85, 0.38, "Đà Nẵng, tháng 12 năm 2026", size=11.5, italic=True, color=RGBColor(0xCB, 0xD5, 0xE1))
    sl.notes_slide.notes_text_frame.text = (
        "Chào thầy và các bạn. Hôm nay nhóm sinh viên lớp 24NS xin trình bày đồ án Học máy: "
        "Xây dựng hệ thống phát hiện URL lừa đảo và mã độc đa tầng (web-evidence-v4)."
    )

    # =========================================================================
    # SLIDE 2: LÝ DO CHỌN ĐỀ TÀI & BÀI TOÁN CẦN GIẢI QUYẾT
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "01 · Lý do chọn đề tài", "Vì sao chọn đề tài? Bối cảnh thực tế và 3 lỗ hổng cần giải quyết", 2, TOTAL,
               "Mở đầu bằng bối cảnh tấn công phishing tại VN (ngân hàng, VNeID, ví điện tử) và chỉ rõ 3 vấn đề thực tế mà cách làm cũ chưa giải quyết được.")

    # Left card: Thực trạng
    add_rect(sl, 0.45, 1.22, 6.05, 3.95, WHITE, BORDER, radius=True)
    add_rect(sl, 0.45, 1.22, 6.05, 0.46, BLUE, None, radius=False)
    add_textbox(sl, 0.62, 1.29, 5.7, 0.34, "1. Bối cảnh tấn công thực tế ngày càng tinh vi", size=13.5, bold=True, color=WHITE)
    add_bullets(sl, 0.62, 1.82, 5.7, 3.2, [
        ("URL là cửa ngõ tấn công chính: ", "Phishing ngân hàng, ví điện tử, VNeID, mã độc và defacement đều bắt đầu từ một đường dẫn gửi qua tin nhắn/MXH."),
        ("Blacklist phản ứng chậm: ", "Tên miền lừa đảo chỉ sống vài giờ, dùng hosting miễn phí có HTTPS xanh (Vercel, Netlify, GitHub Pages)."),
        ("Kỹ thuật giả mạo đánh lừa mắt người: ", "Nhái mặt chữ ASCII (claucle.com, rnicrosoft.com), ký tự Hy Lạp/Cyrillic (gοοgle.com, vietcοmbank.com.vn) và form dựng ẩn bằng JavaScript."),
    ], size=12.2, space_after=10.0)

    # Right card: 3 lỗ hổng cách làm cũ
    add_rect(sl, 6.82, 1.22, 6.05, 3.95, WHITE, BORDER, radius=True)
    add_rect(sl, 6.82, 1.22, 6.05, 0.46, RGBColor(0xB9, 0x1C, 0x1C), None, radius=False)
    add_textbox(sl, 6.99, 1.29, 5.7, 0.34, "2. Ba lỗ hổng phổ biến ở các mô hình Học máy cũ", size=13.5, bold=True, color=WHITE)
    add_bullets(sl, 6.99, 1.82, 5.7, 3.2, [
        ("Rò rỉ dữ liệu do chia ngẫu nhiên: ", "Nhiều URL cùng tên miền rơi vào cả Train và Test (59,57% trùng host) khiến điểm F1 cao ảo."),
        ("Học đường tắt (Shortcut Learning): ", "Lệ thuộc http/https hoặc kích thước HTML (1 chiến dịch wcomhost.com chiếm 73,5% mẫu độc hại trước khi cắt trần)."),
        ("Thiếu an toàn & giải thích: ", "Tự động quét web lạ dễ dính lỗ hổng SSRF vào mạng nội bộ; mô hình 'hộp đen' không giải thích được vì sao cảnh báo."),
    ], size=12.2, space_after=10.0)

    # Bottom Goal strip
    add_rect(sl, 0.45, 5.40, 12.42, 1.48, BLUE_LIGHT, BLUE, radius=True)
    add_textbox(sl, 0.68, 5.50, 12.0, 0.32, "MỤC TIÊU CỦA ĐỀ TÀI (HỆ THỐNG WEB-EVIDENCE-V4)", size=12.0, bold=True, color=NAVY)
    add_textbox(sl, 0.68, 5.84, 12.0, 0.92,
                "Xây dựng hệ thống phát hiện URL độc hại 3 tầng có điều kiện: (1) Tầng 1 phân loại chuỗi URL bất biến giao thức & chống IDN Homograph; "
                "(2) Tầng 2 thanh tra DNS/TLS/HTML an toàn chống SSRF + Meta-Stacking tách miền gốc eTLD+1 (0% rò rỉ); "
                "(3) Tầng 3 chạy Chromium ngoại tuyến + so khớp 14 logo + MiniLM ONNX khi nghi vấn, kèm XAI cục bộ và vòng lặp Active Learning.",
                size=12.2, color=TEXT_DARK)

    # =========================================================================
    # SLIDE 3: DỮ LIỆU & QUY TRÌNH LÀM SẠCH CHỐNG RÒ RỈ
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "02 · Dữ liệu & Chống rò rỉ", "Kiểm toán Dữ liệu và Quy trình Chống Rò rỉ theo Miền gốc (eTLD+1)", 3, TOTAL,
               "Trước khi nói về thuật toán, nhóm chứng minh dữ liệu được làm sạch nghiêm ngặt: loại 94.742 xung đột nhãn, tách 0% trùng miền gốc eTLD+1, và cắt trần Tầng 2 xóa sự áp đảo của wcomhost.com.")

    add_table(
        sl, 0.45, 1.20, 7.65, 5.65,
        ["Kho dữ liệu / Bước xử lý", "Quy mô", "Mục đích kiểm toán"],
        [
            ["Gộp 2 nguồn Kaggle URL thô", f_int(a["raw_combined_rows"]), "Phishing, Defacement, Malware, Benign"],
            ["Loại Canonical URL xung đột nhãn", f"−{f_int(a['total_canonical_conflicts_removed'])}", "Bỏ hoàn toàn URL mang 2 nhãn trái ngược"],
            ["Kho URL Tầng 1 sạch 100%", f_int(a["clean_canonical_urls"]), f"{f_int(a['clean_unique_hosts'])} host duy nhất"],
            ["Tách bỏ trùng miền gốc Tầng 2", f"−{f_int(a['l1_rows_excluded_for_zero_l2_host_overlap'])}", "Bảo đảm 0% rò rỉ giữa Tầng 1 & Tầng 2"],
            ["Tập Train / Test Tầng 1 (eTLD+1)", f"{f_int(l1['Train_Rows'])} / {f_int(l1['Test_Rows'])}", f"+ {l1['Extra_Reference_Hosts']} host Tranco tham chiếu tách riêng"],
            ["Kho web Tầng 2 (sau cắt trần + AL)", "1.780 trang sống", "1.685 miền gốc (≤ 5 mẫu/miền gốc)"],
            ["Kho đối chứng & Phản hồi", "6.315 dòng", "Tranco + PhishDB + OpenPhish + User AL"],
            ["Tập Live OOD thực tế (độc lập)", "88 URL sống", "44 lành tính + 44 OpenPhish (0% trùng)"],
            ["Bộ Benchmark định lượng Tầng 3", "24 kịch bản", "12 lành tính + 12 phishing/né tránh JS"],
        ],
        [36, 22, 42], font_size=10.0, left_cols=3, highlight_rows={2, 5, 7},
    )

    # Right 3 pillars
    add_rect(sl, 8.32, 1.20, 4.55, 1.75, WHITE, BORDER, radius=True)
    add_textbox(sl, 8.50, 1.28, 4.2, 0.30, "1. Chuẩn hóa Canonical URL", size=12.5, bold=True, color=BLUE)
    add_textbox(sl, 8.50, 1.60, 4.2, 1.25,
                "Bỏ giao thức http/https, chuẩn hóa www., chữ thường và lọc tham số tracking (utm_*, fbclid, gclid) trước khi khử trùng để mô hình không học mẹo giao thức.",
                size=11.0, color=TEXT_DARK)

    add_rect(sl, 8.32, 3.12, 4.55, 1.75, WHITE, BORDER, radius=True)
    add_textbox(sl, 8.50, 3.20, 4.2, 0.30, "2. Tách nhóm theo eTLD+1 (PSL)", size=12.5, bold=True, color=BLUE)
    add_textbox(sl, 8.50, 3.52, 4.2, 1.25,
                "Dùng PublicSuffixList tách đúng .com.vn, .co.uk... Gom toàn bộ tên miền con của cùng một miền gốc vào cùng 1 fold → 0% rò rỉ Subdomain Leakage.",
                size=11.0, color=TEXT_DARK)

    add_rect(sl, 8.32, 5.04, 4.55, 1.81, GREEN_BG, GREEN_TXT, radius=True)
    add_textbox(sl, 8.50, 5.12, 4.2, 0.30, "3. Xóa đường tắt HTML Tầng 2", size=12.5, bold=True, color=GREEN_TXT)
    add_textbox(sl, 8.50, 5.44, 4.2, 1.32,
                "Cắt trần ≤ 5 mẫu/miền gốc (xóa 73,5% áp đảo của wcomhost.com) + bổ sung phishing sống & trang login thật → trung vị HTML lớp độc hại tăng từ 122 B lên 19.904 B.",
                size=11.0, color=TEXT_DARK)

    # =========================================================================
    # SLIDE 4: KIẾN TRÚC TỔNG THỂ HỆ THỐNG 3 TẦNG
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "03 · Kiến trúc hệ thống", "Kiến trúc Phòng thủ 3 Tầng Có điều kiện (web-evidence-v4)", 4, TOTAL,
               "Giải thích luồng đi của một URL qua 3 vòng gác cổng: nhanh ở Tầng 1, thanh tra an toàn ở Tầng 2 + Stacking, và chỉ kích hoạt Chromium Tầng 3 khi có nghi vấn.")

    add_image_fit(sl, FIG / "fig_2_1_architecture_3layer.png", 0.45, 1.15, 8.45, 5.75, border=True)

    add_rect(sl, 9.10, 1.15, 3.78, 5.75, WHITE, BORDER, radius=True)
    add_textbox(sl, 9.28, 1.28, 3.45, 0.34, "Luồng quét 3 vòng gác cổng", size=13.5, bold=True, color=NAVY)
    add_bullets(sl, 9.28, 1.72, 3.45, 5.0, [
        ("Tầng 1 (vài ms): ", "Soi mặt chữ URL (173 chiều) + Dual-HGB + bắt nhái chữ ASCII/Hy Lạp/Cyrillic/Punycode → điểm p₁."),
        ("Tầng 2 (1–3s): ", "Chặn SSRF IPv4/IPv6, ghim IP, đọc TLS + HTML tĩnh (≤512 KB, không chạy JS) → ghép Stacking với Tầng 1."),
        ("Tầng 3 (có điều kiện): ", "Chỉ bật khi 2 tầng trái chiều hoặc có cờ nhạy cảm → Chromium ngoại tuyến + 14 Logo + MiniLM ONNX."),
        ("4 mức kết luận rõ ràng: ", "Nguy cơ cao (≥64%), Cần kiểm tra (35–63%), Rủi ro thấp (<35%), và Chưa xác minh (thiếu HTML / chặn SSRF)."),
    ], size=11.4, space_after=10.0)

    # =========================================================================
    # SLIDE 5: CƠ SỞ TOÁN HỌC & CÁC CÔNG THỨC THUẬT TOÁN CỐT LÕI (3 TẦNG)
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "04 · Cơ sở Toán học & Công thức", "4 Công thức Trọng tâm Xuyên suốt Hệ thống 3 Tầng", 5, TOTAL,
               "Trình bày gọn 4 công thức cốt lõi nhất của hệ thống: Entropy Shannon, TF-IDF + Truncated SVD ở Tầng 1, Gradient/Hessian của HistGradientBoosting ở Tầng 1–2, và kiểm định McNemar để chứng minh ý nghĩa thống kê.")

    # Clean 2x2 Grid (4 spacious, high-legibility core formula cards)
    add_formula_box(
        sl, 0.45, 1.24, 6.08, 2.64,
        "1. Entropy Shannon — Đo độ ngẫu nhiên tên miền (Tầng 1)",
        [
            ("H(s) = − Σ", ""), ("c ∈ Σ(s)", "sub"),
            (" p(c) · log", ""), ("2", "sub"), ("(p(c)),    p(c) = count(c, s) / |s|", ""),
        ],
        "Đo mức độ lộn xộn ký tự trong URL: tên miền quen thuộc (google.com) có H thấp (~2,85), còn tên miền sinh tự động DGA (x7k9m2p4.top) có H cao (>3,9).",
        accent=BLUE, eq_size=13.5,
    )
    add_formula_box(
        sl, 6.80, 1.24, 6.08, 2.64,
        "2. Sublinear TF-IDF (3–5 gram) & Truncated SVD (Tầng 1)",
        [
            ("tf", ""), ("sub", "sub"), (" = 1 + ln(tf);   idf(t) = ln((1+N)/(1+df)) + 1   |   Z = X · V", ""),
            ("k", "sub"), ("  (k = 150)", ""),
        ],
        "Cắt URL (đã bỏ http/https) thành mảnh 3–5 ký tự để bắt từ nhái (paypa1), lấy log chống nhồi chữ; chiếu ma trận thưa 10.000 cột xuống 150 chiều đặc (chỉ fit tập Train).",
        accent=BLUE, eq_size=12.0,
    )
    add_formula_box(
        sl, 0.45, 4.18, 6.08, 2.64,
        "3. HistGradientBoosting — Đạo hàm Log-Loss & Giá trị Lá (Tầng 1 & 2)",
        [
            ("g", ""), ("i", "sub"), (" = p", ""), ("i", "sub"), (" − y", ""), ("i", "sub"),
            (",   h", ""), ("i", "sub"), (" = p", ""), ("i", "sub"), ("(1 − p", ""), ("i", "sub"),
            (")   ⇒   w", ""), ("j", "sub"), ("*", "sup"), (" = − (Σ", ""), ("i∈Iⱼ", "sub"),
            (" g", ""), ("i", "sub"), (") / (Σ", ""), ("i∈Iⱼ", "sub"), (" h", ""), ("i", "sub"), (" + λ)", ""),
        ],
        "gᵢ là sai số dự đoán, hᵢ là độ bất định, λ là hệ số phạt L2 chống quá khớp. Gom 255 thùng histogram chạy nhanh và ép ràng buộc đơn điệu lá trái ≤ lá phải.",
        accent=NAVY, eq_size=12.5,
    )
    add_formula_box(
        sl, 6.80, 4.18, 6.08, 2.64,
        "4. Kiểm định Thống kê McNemar — Chứng minh Đa tầng (Tầng 2 & Stacking)",
        [
            ("χ", ""), ("2", "sup"), (" = (|b − c| − 1)", ""), ("2", "sup"),
            (" / (b + c)    ~    χ", ""), ("1", "sub"), ("2", "sup"),
        ],
        "b là số mẫu Stacking đoán đúng còn mô hình đối chứng sai; c là chiều ngược lại. Thực nghiệm đạt p < 10⁻⁶, khẳng định Stacking vượt trội có ý nghĩa thống kê.",
        accent=RGBColor(0x7C, 0x3A, 0xED), eq_size=14.0,
    )

    # =========================================================================
    # SLIDE 6: TẦNG 1 — THIẾT KẾ ĐẶC TRƯNG 173 CHIỀU & URLDETECTOR
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "05 · Thuật toán Tầng 1 (URL)", "Thiết kế Đặc trưng Lai 173 Chiều và Bộ phân loại URLDetector", 6, TOTAL,
               "Trình bày cách biểu diễn URL thành 173 chiều (23 Lexical + 150 TF-IDF SVD) và vì sao dùng cặp Dual-HistGradientBoosting kết hợp lớp bảo vệ URLDetector.")

    add_image_fit(sl, FIG / "fig_2_2_layer1_pipeline.png", 0.45, 1.15, 12.42, 3.05, border=True)

    add_rect(sl, 0.45, 4.38, 4.0, 2.52, WHITE, BORDER, radius=True)
    add_textbox(sl, 0.62, 4.46, 3.68, 0.30, "Nhánh A: 23 Đặc trưng Lexical", size=12.5, bold=True, color=BLUE)
    add_bullets(sl, 0.62, 4.80, 3.68, 2.02, [
        ("Cấu trúc & Entropy: ", "Độ dài, ký tự đặc biệt, tỷ lệ số, Entropy Shannon H(s)."),
        ("Bảo mật & IDN: ", "Nhái mặt chữ 56 thương hiệu (ASCII + Hy Lạp/Cyrillic/Punycode), biên từ chặt, TLD nhạy cảm, rút gọn link."),
    ], size=10.8, space_after=5.0)

    add_rect(sl, 4.66, 4.38, 4.0, 2.52, WHITE, BORDER, radius=True)
    add_textbox(sl, 4.83, 4.46, 3.68, 0.30, "Nhánh B: 150 TF-IDF + SVD", size=12.5, bold=True, color=BLUE)
    add_bullets(sl, 4.83, 4.80, 3.68, 2.02, [
        ("Char N-gram (3–5 ký tự): ", "Bắt cụm ẩn như .php, xacthuc, login, -ff.html với Sublinear TF."),
        ("Truncated SVD (k = 150): ", "Chiếu 10.000 chiều thưa xuống 150 chiều đặc (chỉ fit trên Train)."),
    ], size=10.8, space_after=5.0)

    add_rect(sl, 8.87, 4.38, 4.0, 2.52, WHITE, BORDER, radius=True)
    add_textbox(sl, 9.04, 4.46, 3.68, 0.30, "Dual-HGB & Lớp bao URLDetector", size=12.5, bold=True, color=BLUE)
    add_bullets(sl, 9.04, 4.80, 3.68, 2.02, [
        ("Soft Voting 2 HGB: ", "Ghép hgb_tuned + hgb_reg giảm phương sai; tăng tốc bằng 255 thùng histogram O(N)."),
        ("3 cơ chế suy luận: ", "Sàn ≥80% nhái mặt chữ/IDN; sàn ≥70% thương hiệu sai TLD; nhánh roots_ cho hậu tố hiếm."),
    ], size=10.8, space_after=5.0)

    # =========================================================================
    # SLIDE 6: CHỨNG MINH 1 — 5-FOLD CV RANDOM VS ROOT-DOMAIN (CHỌN HGB)
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "06 · Chứng minh Chọn Thuật toán Tầng 1", "5-Fold CV: Chứng minh Tác hại Chia Ngẫu nhiên & Sự vượt trội của HGB", 7, TOTAL,
               "Slide chứng minh cực kỳ thuyết phục: chia ngẫu nhiên trùng 59,57% host làm thổi phồng F1 thêm 0,034–0,046 điểm; ở chế độ tách miền gốc 0% rò rỉ, HistGradientBoosting vượt trội cả 3 thuật toán còn lại.")

    rvh_rows = [
        [
            "Ngẫu nhiên (59,6% trùng)" if r["Che_Do_Chia"].startswith("Random") else "Miền gốc (0% trùng)",
            r["Thuat_Toan"].replace(" (150 cây)", ""),
            r["Acc_Mean_Std"].replace(".", ","),
            r["F1_Mean_Std"].replace(".", ","),
            r["AUC_Mean_Std"].replace(".", ","),
            f_num(r["Avg_Train_Sec"], 1) + "s",
        ]
        for r in rvh
    ]
    add_table(
        sl, 0.45, 1.20, 7.25, 4.15,
        ["Chế độ chia", "Thuật toán", "Accuracy", "F1-Score", "ROC-AUC", "Tgian"],
        rvh_rows, [23, 21, 17, 17, 14, 8], font_size=9.2, left_cols=2, highlight_rows={7},
    )

    add_image_fit(sl, EVAL / "01_random_vs_host_5fold.png", 7.88, 1.20, 5.0, 4.15, border=True)

    add_rect(sl, 0.45, 5.52, 12.42, 1.38, GREEN_BG, GREEN_TXT, radius=True)
    add_bullets(sl, 0.65, 5.60, 12.05, 1.22, [
        ("Chứng minh rò rỉ dữ liệu: ", "Chia ngẫu nhiên làm F1 cao ảo +0,034 đến +0,046 điểm do 59,57% host ở tập Test xuất hiện lại từ Train."),
        ("Cơ sở chọn HistGradientBoosting: ", "Trên chế độ tách miền gốc (0% rò rỉ), HGB dẫn đầu tuyệt đối: F1 = 0,8665 ± 0,0058, ROC-AUC = 0,9548 ± 0,0029 và thời gian 5-fold chỉ 19,4 giây (~3,9 giây/fold)."),
    ], size=11.6, space_after=5.0, lead_color=GREEN_TXT)

    # =========================================================================
    # SLIDE 7: CÁCH TRAIN, TUNING & HIỆU NĂNG TẦNG 1 (40.001 URL MIỀN MỚI)
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "07 · Cách Train & Đánh giá Tầng 1", "Dò Siêu tham số Nội bộ và Hiệu năng trên 40.001 URL Miền mới", 8, TOTAL,
               "Trình bày rõ quy trình train không rò rỉ (3-Fold Group-CV nội bộ + chọn ngưỡng 0,64 + tăng cường 10% query) và kết quả trên 40.001 URL thuộc 16.437 host chưa từng thấy.")

    ci1 = l1["Bootstrap_95CI"]
    add_kpi_card(sl, 0.45, 1.15, 2.95, 1.05, "ACCURACY (40.001 URL)", f_pct(l1["Accuracy"]), f"95% CI: {f_num(ci1['accuracy_ci95'][0])}–{f_num(ci1['accuracy_ci95'][1])}", BLUE)
    add_kpi_card(sl, 3.60, 1.15, 2.95, 1.05, f"F1-SCORE (τ = {f_num(l1['Tuned_Threshold'], 2)})", f_num(l1["F1_Score"]), f"Prec {f_pct(l1['Precision'],1)} · Rec {f_pct(l1['Recall'],1)}", GREEN_TXT)
    add_kpi_card(sl, 6.75, 1.15, 2.95, 1.05, "ROC-AUC / PR-AUC", f_num(l1["ROC_AUC"]), f"PR-AUC {f_num(l1['PR_AUC'])} · 0% rò rỉ", BLUE)
    add_kpi_card(sl, 9.90, 1.15, 2.97, 1.05, "HIỆU CHUẨN (ECE / BRIER)", f_num(l1["ECE"]), f"Brier = {f_num(l1['Brier'])} (rất sát thực tế)", AMBER)

    # Left: Tuning table + Per-type table
    add_textbox(sl, 0.45, 2.30, 6.45, 0.28, "A. Dò siêu tham số nội bộ (3-Fold Group-CV trong Train — không chạm Test)", size=11.0, bold=True, color=NAVY)
    tune_rows = [
        [r["Cau_Hinh"], f_num(r["learning_rate"], 2), r["max_leaf_nodes"], r["min_samples_leaf"],
         r["GroupCV3_F1"].replace(".", ","), r["GroupCV3_AUC"].replace(".", ",")]
        for r in tune
    ]
    best_tune_idx = {i for i, r in enumerate(tune) if r["Cau_Hinh"] == l1.get("Best_Tuned_Config")} or {0}
    add_table(sl, 0.45, 2.60, 6.45, 2.05,
              ["Cấu hình HGB", "LR", "Lá", "Mẫu/lá", "3-Fold F1", "3-Fold AUC"],
              tune_rows, [28, 9, 9, 10, 22, 22], font_size=8.8, left_cols=1, highlight_rows=best_tune_idx)

    add_textbox(sl, 0.45, 4.76, 6.45, 0.28, "B. Tỷ lệ phân loại đúng theo 4 nhóm URL (16.437 host mới hoàn toàn)", size=11.0, bold=True, color=NAVY)
    l1_rows = [
        [r["Nhom_URL"], f_int(r["So_Mau_Test"]), f_int(r["Doan_Dung"]), f_int(r["Doan_Sai"]), f_num(r["Ty_Le_Dung_Pct"], 2) + "%"]
        for r in l1_type
    ]
    add_table(sl, 0.45, 5.05, 6.45, 1.85,
              ["Nhóm URL", "Số mẫu Test", "Đoán đúng", "Đoán sai", "Tỷ lệ đúng"],
              l1_rows, [24, 20, 20, 16, 20], font_size=9.2, left_cols=1, highlight_rows={0, 3})

    # Right: ROC & Confusion Matrix figure
    add_image_fit(sl, EVAL / "02_roc_and_cm_unseen_host.png", 7.12, 2.38, 5.75, 4.52, border=True)

    # =========================================================================
    # SLIDE 8: CHỨNG MINH 2 — KIỂM THỬ ĐỘ BỀN 6 KỊCH BẢN & IDN HOMOGRAPH
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "08 · Kiểm thử Độ bền & IDN Homograph", "Chứng minh Độ bền trước Né tránh (4.000 URL) & Giả mạo Ký tự Hy Lạp/Cyrillic", 9, TOTAL,
               "Chứng minh 2 kết quả kỹ thuật mạnh: bất biến tuyệt đối với giao thức http/https (ΔF1=0,0000), kháng nối query vô hại (+0,0176) và vá triệt để lỗ hổng IDN Homograph Hy Lạp/Cyrillic/Punycode.")

    rob_rows = [
        [
            r["Kich_Ban"], f_num(r["Accuracy"]), f_num(r["Recall"]), f_num(r["F1_Score"]),
            (("+" + f_num(r["Delta_F1"])) if float(r["Delta_F1"]) > 0 else ("−" + f_num(abs(float(r["Delta_F1"])))) if float(r["Delta_F1"]) < 0 else "0,0000"),
        ]
        for r in rob
    ]
    add_textbox(sl, 0.45, 1.15, 7.25, 0.28, "A. Kiểm thử độ bền 6 kịch bản trên 4.000 URL miền mới (τ = 0,64)", size=11.5, bold=True, color=NAVY)
    add_table(sl, 0.45, 1.45, 7.25, 2.65,
              ["Kịch bản biến đổi", "Accuracy", "Recall", "F1-Score", "Δ F1"],
              rob_rows, [44, 14, 14, 14, 14], font_size=9.2, left_cols=1, highlight_rows={1, 5})

    add_textbox(sl, 0.45, 4.25, 7.25, 0.28, "B. Nâng cấp chống giả mạo ký tự Hy Lạp, Cyrillic & Punycode (IDN Homograph)", size=11.5, bold=True, color=NAVY)
    add_table(sl, 0.45, 4.55, 7.25, 2.35,
              ["Tên miền giả mạo (IDN)", "Kỹ thuật giấu ký tự", "Trước vá", "Sau vá"],
              [
                  ["https://gοοgle.com", "2 chữ ο Hy Lạp (U+03BF)", "32,0% (lọt)", "85,9% (Cao)"],
                  ["https://xn--ggle-0nda.com", "Mã hóa Punycode DNS", "47,4% (lọt)", "83,6% (Cao)"],
                  ["https://fαcebook.com", "Chữ α Hy Lạp (U+03B1)", "20,8% (lọt)", "80,0% (Cao)"],
                  ["https://pаypal.com", "Chữ а Cyrillic (U+0430)", "51,4% (lọt)", "92,9% (Cao)"],
                  ["https://vietcοmbank.com.vn", "Chữ ο Hy Lạp trên NH VN", "94,0%", "98,1% (Cao)"],
              ],
              [34, 30, 17, 19], font_size=9.0, left_cols=2, highlight_rows={0, 1, 2, 3, 4})

    add_image_fit(sl, EVAL / "04_robustness_unseen_host.png", 7.92, 1.25, 4.95, 5.65, border=True)

    # =========================================================================
    # SLIDE 9: TẦNG 2 (WEB AN TOÀN) & THUẬT TOÁN META-STACKING ĐƠN ĐIỆU
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "09 · Thuật toán Tầng 2 & Meta-Stacking", "Thanh tra Web An toàn (SSRF), WebDetector Đơn điệu & Meta-Stacking", 10, TOTAL,
               "Giải thích chi tiết cách Tầng 2 kết nối web lạ an toàn, cách ép ràng buộc đơn điệu để không bị học ngược chiều, và công thức tổng hợp Stacking.")

    # 3 structured horizontal cards
    add_rect(sl, 0.45, 1.20, 4.0, 5.68, WHITE, BORDER, radius=True)
    add_rect(sl, 0.45, 1.20, 4.0, 0.45, NAVY, None)
    add_textbox(sl, 0.62, 1.27, 3.68, 0.32, "1. Thanh tra An toàn (Chống SSRF)", size=12.5, bold=True, color=WHITE)
    add_bullets(sl, 0.62, 1.78, 3.68, 4.95, [
        ("DNS Dual-Stack (IPv4 + IPv6): ", "Duyệt mọi bản ghi A/AAAA, chặn ngay IP nội bộ/LAN/Cloud Metadata 169.254.169.254."),
        ("Ghim IP (Chống TOCTOU): ", "Kết nối socket TLS & redirect bằng đúng IP công khai đã kiểm tra, khóa 5 cổng web."),
        ("An toàn nội dung tĩnh: ", "Dùng bộ CA certifi, đọc tối đa 512 KB chống Zip Bomb, không thực thi JS."),
        ("21 đặc trưng & Luật r_rule: ", "Bắt form mật khẩu & JS fetch/XHR gửi ngoài (+0,60), tiêu đề mạo danh (+0,35), iframe ẩn (+0,25)."),
    ], size=11.0, space_after=8.0)

    add_rect(sl, 4.66, 1.20, 4.0, 5.68, WHITE, BORDER, radius=True)
    add_rect(sl, 4.66, 1.20, 4.0, 0.45, BLUE, None)
    add_textbox(sl, 4.83, 1.27, 3.68, 0.32, "2. WebDetector Đơn điệu", size=12.5, bold=True, color=WHITE)
    add_bullets(sl, 4.83, 1.78, 3.68, 4.95, [
        ("Bỏ 4 đặc trưng đường tắt: ", "Loại bỏ ssl_age, ssl_days_remaining, ssl_is_young, html_length (giữ 17 đặc trưng ổn định)."),
        ("Soft Voting (2 : 1 : 2): ", "RandomForest(300) + ExtraTrees(300) + HistGradientBoosting có monotonic_cst (±1)."),
        ("Trọng số miền gốc eTLD+1: ", "Cân bằng đều cho từng miền gốc trong lớp (Công thức 4), chống 1 chiến dịch lấn át."),
        ("Sàn MonotoneContent: ", "Tối ưu L-BFGS-B (θⱼ ≥ 0,35, prior 25%) làm dự phòng khi thiếu TLS hoặc trang phishing giàu script (22,6% → 88,0%)."),
    ], size=11.0, space_after=8.0)

    add_rect(sl, 8.87, 1.20, 4.0, 5.68, WHITE, BORDER, radius=True)
    add_rect(sl, 8.87, 1.20, 4.0, 0.45, GREEN_TXT, None)
    add_textbox(sl, 9.04, 1.27, 3.68, 0.32, "3. Meta-Stacking & Hậu kiểm", size=12.5, bold=True, color=WHITE)
    add_rect(sl, 9.05, 1.80, 3.64, 1.15, BLUE_LIGHT, BLUE, radius=True)
    add_textbox(sl, 9.15, 1.86, 3.45, 0.28, "Phương trình Meta-Stacking (OOF):", size=10.2, bold=True, color=NAVY)
    add_textbox(sl, 9.15, 2.15, 3.45, 0.72,
                f"P = σ( {f_num(mw['p1_url'])}·p̃₁ + {f_num(mw['p2_web_ml'])}·p̃₂\n"
                f"        + {f_num(mw['rule_risk'])}·r̃_rule − {f_num(abs(mw['intercept']))} )",
                size=10.8, bold=True, color=TEXT_DARK)
    add_bullets(sl, 9.04, 3.12, 3.68, 3.62, [
        ("Tỷ trọng tự học cân bằng: ", f"Tầng 1 ({f_num(mw['share_pct']['p1_url'],1)}%) · Tầng 2 ({f_num(mw['share_pct']['p2_web_ml'],1)}%) · Luật cứng ({f_num(mw['share_pct']['rule_risk'],1)}%)."),
        ("Chống mất cân bằng 9:1: ", "class_weight={0:1, 1:2} giữ hiệu chuẩn tốt (ECE = 0,0421) và giảm FP mạnh."),
        ("Bảo vệ Free Hosting: ", "Không cho chứng chỉ dùng chung của Vercel/GitHub Pages/Netlify kéo tụt điểm rủi ro."),
    ], size=11.0, space_after=8.0)

    # =========================================================================
    # SLIDE 10: CHỨNG MINH 3 — ABLATION STACKING & KIỂM ĐỊNH MCNEMAR
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "10 · Chứng minh Hệ thống Đa tầng", "Ablation Nested 5-Fold Stacking & Kiểm định Thống kê McNemar", 11, TOTAL,
               "Chứng minh định lượng việc kết hợp Stacking vượt xa mọi cấu hình đơn lẻ và trung bình cộng 50/50, với kiểm định McNemar p < 10⁻⁶.")

    ab_names = ["1. Chỉ Luật cứng", "2. Chỉ Tầng 1 (URL)", "3. Chỉ Tầng 2 (Web)", "4. Trung bình 50/50", "5. Stacking Meta-Learner"]
    ab_rows = [
        [nm, f_pct(r["Accuracy"]), f_pct(r["Precision"]), f_pct(r["Recall"]),
         f_num(r["F1_Score"]), f_num(r["ROC_AUC"]), f_num(r["ECE"]), r["FP"], r["FN"]]
        for nm, r in zip(ab_names, ab)
    ]
    add_textbox(sl, 0.45, 1.15, 7.65, 0.28, "A. So sánh 5 cấu hình trên 1.780 web sống (Nested 5-Fold Root-Domain OOF, 0% trùng miền gốc)", size=11.0, bold=True, color=NAVY)
    add_table(sl, 0.45, 1.45, 7.65, 2.55,
              ["Cấu hình", "Acc", "Prec", "Rec", "F1", "AUC", "ECE", "FP", "FN"],
              ab_rows, [28, 10, 10, 9, 10, 10, 9, 7, 7], font_size=8.8, left_cols=1, highlight_rows={4})

    def f_sci(v: float) -> str:
        s_val = f"{float(v):.2e}"
        mant, exp = s_val.split("e")
        sup_map = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
        return f"{mant.replace('.', ',')} × 10{str(int(exp)).translate(sup_map)}"

    mc1, mc2, mc3 = l2m["mcnemar_stacking_vs_l1"], l2m["mcnemar_stacking_vs_l2"], l2m["mcnemar_stacking_vs_avg"]
    add_textbox(sl, 0.45, 4.18, 7.65, 0.28, "B. Kiểm định McNemar xác nhận vượt trội có ý nghĩa thống kê (α = 0,05)", size=11.0, bold=True, color=NAVY)
    add_table(sl, 0.45, 4.48, 7.65, 1.65,
              ["Cặp so sánh", "Stacking đúng (b)", "Đối chứng đúng (c)", "χ²", "p-value"],
              [
                  ["Stacking vs Chỉ Tầng 1", str(mc1["a_better"]), str(mc1["b_better"]), f_num(mc1["chi2"], 2), f_sci(mc1["p_value"])],
                  ["Stacking vs Chỉ Tầng 2", str(mc2["a_better"]), str(mc2["b_better"]), f_num(mc2["chi2"], 2), f_sci(mc2["p_value"])],
                  ["Stacking vs Trung bình 50/50", str(mc3["a_better"]), str(mc3["b_better"]), f_num(mc3["chi2"], 2), f_sci(mc3["p_value"])],
              ],
              [34, 18, 20, 12, 16], font_size=9.2, left_cols=1, highlight_rows={0, 1, 2})

    add_rect(sl, 0.45, 6.26, 7.65, 0.68, BLUE_LIGHT, BLUE, radius=True)
    add_textbox(sl, 0.62, 6.35, 7.35, 0.50,
                "Kết luận: Stacking vượt +0,2771 F1 so với Tầng 1, +0,1509 so với Tầng 2, +0,0945 so với trung bình 50/50 và giảm báo nhầm từ 418 xuống còn 51 (p < 10⁻⁴).",
                size=10.5, bold=True, color=NAVY)

    add_image_fit(sl, EVAL / "03_zero_leakage_5fold_ablation.png", 8.30, 1.25, 4.58, 5.68, border=True)

    # =========================================================================
    # SLIDE 11: TẦNG 3 (CHROMIUM + LOGO + MINILM) & BENCHMARK 24 KỊCH BẢN
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "11 · Tầng 3 Kiểm tra Sâu & Benchmark", "Tầng 3 Có điều kiện (Chromium + 14 Logo + MiniLM ONNX) & Benchmark 24 Ca", 12, TOTAL,
               "Giải thích Tầng 3 không chạy bừa bãi mà chỉ kích hoạt khi có nghi vấn (70,8% số ca, độ trễ 1,6s), giúp bắt trọn các ca JS dựng trễ/ẩn giữa trang dài và đẩy Recall từ 83,3% lên 100%.")

    add_rect(sl, 0.45, 1.18, 6.15, 2.75, WHITE, BORDER, radius=True)
    add_textbox(sl, 0.62, 1.26, 5.8, 0.30, "Cơ chế hoạt động Tầng 3 (chỉ bật khi có nghi vấn)", size=12.5, bold=True, color=BLUE)
    add_bullets(sl, 0.62, 1.62, 5.8, 2.25, [
        ("Chromium ngoại tuyến an toàn: ", "Khóa DOM chống JS Prototype Pollution, chờ +700 ms bắt form dựng trễ, cấm gửi mạng/form."),
        ("Đối chiếu thị giác 14 thương hiệu: ", "Chữ ký nhị phân logo (24×16) & bố cục (32×24) của 8 thương hiệu VN (VCB, BIDV, MoMo, VNeID...) + 6 quốc tế."),
        ("AI Ngữ nghĩa MiniLM-L12-v2 (ONNX INT8): ", "Hiểu tiếng Việt & Anh, tách biệt lời thúc ép lừa đảo với bài hướng dẫn phòng chống lừa đảo."),
    ], size=10.8, space_after=6.0)

    s2, a3 = l3b["static_2layer_metrics"], l3b["auto_3layer_metrics"]
    add_textbox(sl, 0.45, 4.08, 6.15, 0.28, "Kết quả Benchmark định lượng Tầng 3 (24 kịch bản: 12 lành tính + 12 phishing/né tránh)", size=10.8, bold=True, color=NAVY)
    add_table(sl, 0.45, 4.38, 6.15, 1.32,
              ["Chế độ vận hành", "Acc", "Recall", "F1", "FP", "FN"],
              [
                  ["Chỉ 2 tầng (Static)", f_pct(s2["Accuracy"]), f_pct(s2["Recall"]), f_num(s2["F1_Score"]), str(s2["FP"]), str(s2["FN"])],
                  ["Tự động 3 tầng (+T3)", f_pct(a3["Accuracy"]), f_pct(a3["Recall"]), f_num(a3["F1_Score"]), str(a3["FP"]), str(a3["FN"])],
              ],
              [38, 14, 15, 15, 9, 9], font_size=9.8, left_cols=1, highlight_rows={1})

    add_rect(sl, 0.45, 5.86, 6.15, 1.04, GREEN_BG, GREEN_TXT, radius=True)
    add_textbox(sl, 0.62, 5.95, 5.82, 0.88,
                f"• Tỷ lệ kích hoạt chọn lọc: {f_num(l3b['layer3_trigger_rate_pct'],1)}%  |  Độ trễ trung vị: {f_num(l3b['median_latency_ms'],1)} ms.\n"
                "• Cứu trọn 2 ca phishing tinh vi mà 2 tầng tĩnh bỏ sót (P03: 25,9%→80%, P11 ẩn giữa trang dài: 11,8%→80%) → Recall 100% (FN = 0), không tăng FP!",
                size=10.4, bold=True, color=GREEN_TXT)

    add_image_fit(sl, FIG / "fig_5_1_live_ood_and_l3.png", 6.80, 1.20, 6.08, 5.70, border=True)

    # =========================================================================
    # SLIDE 12: CHỨNG MINH 4 — LIVE OOD (88 URL) & ACTIVE LEARNING (2 VÒNG)
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "12 · Kiểm chứng Thực tế & Học tiếp", "Kiểm chứng Ngoài đời (Live OOD 88 URL) & Vòng lặp Active Learning", 13, TOTAL,
               "Hai bằng chứng thực chiến mạnh nhất: (1) Quét trực tiếp 88 URL mới tinh giảm 80% báo nhầm (FP: 5 → 1, AUC 0,9783); (2) Chạy thật 2 vòng Active Learning giúp bắt lại các trang phishing HTTPS giàu script từng bị lọt.")

    m1_l, mf_l = live["layer1_only_metrics"], live["full_system_metrics"]
    add_textbox(sl, 0.45, 1.15, 12.42, 0.28, "A. Kiểm chứng Thực tế Ngoài đời (Live OOD: 44 trang thật VN/quốc tế + 44 OpenPhish sống, 0% trùng mọi kho)", size=11.5, bold=True, color=NAVY)
    add_table(sl, 0.45, 1.46, 12.42, 1.25,
              ["Phạm vi hệ thống", "Accuracy", "Precision", "Recall", "F1-Score", "ROC-AUC", "Brier", "FP (Báo nhầm)", "FN"],
              [
                  ["Chỉ Tầng 1 (URL)", f_pct(m1_l["Accuracy"]), f_pct(m1_l["Precision"]), f_pct(m1_l["Recall"]),
                   f_num(m1_l["F1_Score"]), f_num(m1_l["ROC_AUC"]), f_num(m1_l["Brier"]), str(m1_l["FP"]), str(m1_l["FN"])],
                  ["Toàn hệ thống (L1 + L2 + Stacking)", f_pct(mf_l["Accuracy"]), f_pct(mf_l["Precision"]), f_pct(mf_l["Recall"]),
                   f_num(mf_l["F1_Score"]), f_num(mf_l["ROC_AUC"]), f_num(mf_l["Brier"]), f"{mf_l['FP']} (giảm 80%)", str(mf_l["FN"])],
              ],
              [28, 9, 10, 9, 9, 9, 8, 12, 6], font_size=9.6, left_cols=1, highlight_rows={1})

    add_textbox(sl, 0.45, 2.92, 12.42, 0.28, "B. Thực nghiệm Vòng lặp Phản hồi & Tái huấn luyện (Active Learning — 2 vòng trên 136 URL mới)", size=11.5, bold=True, color=NAVY)

    add_table(sl, 0.45, 3.24, 7.65, 3.60,
              ["Trang phishing sống giàu script/HTTPS từng bị yếu/lọt", "Trước học lại", "Sau học lại", "Trạng thái"],
              [
                  ["https://fakinthefunk.net/#download (330 KB, SSL 104d)", "0,7% (lọt)", "86,6%", "low → high"],
                  ["https://log1n-shipmoney.com/ (SSL hợp lệ, không pwd tĩnh)", "13,7% (lọt)", "86,3%", "low → high"],
                  ["https://collablad.online/ (SSL 3d, HTML 12,7 KB)", "31,8% (yếu)", "92,6%", "review → high"],
                  ["https://rotools.app/shaders (SSL 5d, HTML 44,4 KB)", "35,2% (yếu)", "96,9%", "review → high"],
                  ["http://121ae2.rialona.at/stakings/cab3981ek.php", "42,5% (yếu)", "96,5%", "review → high"],
                  ["http://allfile.dft4qud89kpcy.amplifyapp.com/", "78,5% (p2 34%)", "99,1% (p2 91%)", "Củng cố mạnh"],
              ],
              [48, 18, 18, 16], font_size=9.2, left_cols=1, highlight_rows={0, 1, 2, 3, 4})

    add_rect(sl, 8.32, 3.24, 4.55, 3.60, WHITE, BORDER, radius=True)
    add_textbox(sl, 8.50, 3.36, 4.2, 0.32, "Hiệu quả Active Learning đo được", size=12.5, bold=True, color=GREEN_TXT)
    add_bullets(sl, 8.50, 3.76, 4.2, 2.95, [
        ("Quét sạch không rò rỉ: ", "136 URL mới hoàn toàn tách khỏi tập Live OOD (36/36 trang thật có HTML đạt 0% báo nhầm)."),
        ("Mở rộng kho sống: ", "Nạp thêm 18 trang có HTML hợp lệ (1.762 → 1.780 trang trên 1.685 miền gốc)."),
        ("Cải thiện thật trên 5-Fold: ", "F1 Tầng 2 tăng 0,5363 → 0,5425; Recall Stacking OOF tăng 66,67% → 68,45% (TP: 116 → 128)."),
        ("Cập nhật an toàn: ", "Tự động kiểm duyệt pending → approved và ký lại SHA-256."),
    ], size=10.6, space_after=6.5)

    # =========================================================================
    # SLIDE 13: AN NINH HỆ THỐNG, XAI CỤC BỘ & SẢN PHẨM WEB DARK MODE
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "13 · Bảo mật & Triển khai Sản phẩm", "Phòng thủ An ninh Đa lớp, XAI Cục bộ & Ứng dụng Web Dark Mode", 14, TOTAL,
               "Giới thiệu giao diện ứng dụng Streamlit Dark Mode tối giản 1 ô nhập (tự động chạy 3 tầng), biểu đồ giải thích cục bộ XAI và 5 lớp bảo mật triển khai thực tế.")

    ui_img = UI_DARK_FIG if UI_DARK_FIG.exists() else (FIG / "fig_ui_claucle_xai.png")
    add_image_fit(sl, ui_img, 0.45, 1.18, 7.75, 5.72, border=True)

    add_rect(sl, 8.40, 1.18, 4.48, 5.72, WHITE, BORDER, radius=True)
    add_textbox(sl, 8.58, 1.28, 4.15, 0.34, "Hoàn thiện Kỹ thuật & An ninh", size=13.2, bold=True, color=NAVY)
    add_bullets(sl, 8.58, 1.70, 4.15, 5.10, [
        ("Giao diện tối giản 2 cấp: ", "Người dùng chỉ dán URL → xem ngay thẻ kết luận + thanh đo rủi ro + 3 thẻ tầng; chi tiết XAI/hạ tầng thu gọn tiện lợi."),
        ("Giải thích cục bộ XAI đúng chiều: ", "Chỉ rõ yếu tố đỏ (tăng rủi ro) và xanh (kéo an toàn), không bị đảo dấu phương sai."),
        ("Toàn vẹn mô hình SHA-256: ", "Kiểm tra chữ ký băm 3/3 tệp .joblib trước khi giải tuần tự, chống sửa trộm pickle."),
        ("Phòng thủ toàn diện: ", "Chặn SSRF IPv4/IPv6 + ghim IP, chặn Zip Bomb, chống JS Prototype Pollution & IDN Homograph."),
        ("Kiểm thử & Đóng gói: ", "59/59 unit & integration tests PASS (0 lỗi) + Dockerfile chạy không đặc quyền (appuser)."),
    ], size=10.9, space_after=8.0)

    # =========================================================================
    # SLIDE 14: KẾT LUẬN, HẠN CHẾ & HƯỚNG PHÁT TRIỂN
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    add_chrome(sl, "14 · Kết luận & Hướng phát triển", "Tổng kết Thành tựu, Hạn chế Khách quan và Hướng Mở rộng", 15, TOTAL,
               "Tóm tắt các kết quả nổi bật đạt được, trình bày thẳng thắn 3 hạn chế khách quan và 3 hướng phát triển thực tế cho giai đoạn tiếp theo.")

    add_rect(sl, 0.45, 1.20, 4.0, 5.65, GREEN_BG, GREEN_TXT, radius=True)
    add_textbox(sl, 0.64, 1.32, 3.65, 0.34, "1. Kết quả nổi bật đạt được", size=13.0, bold=True, color=GREEN_TXT)
    add_bullets(sl, 0.64, 1.76, 3.65, 4.95, [
        ("Không rò rỉ dữ liệu: ", "Tách miền gốc eTLD+1 (0% rò rỉ); Tầng 1 đạt Acc 90,69%, F1 0,8863, AUC 0,9694 trên 40.001 URL mới."),
        ("Đa tầng vượt trội: ", "Stacking đạt Acc 93,82%, F1 0,6995, Recall 68,45% trên 1.780 web sống (McNemar p < 10⁻⁶); Live OOD giảm 80% báo nhầm (FP: 5 → 1)."),
        ("Tầng 3 & Active Learning: ", "Benchmark Tầng 3 đạt Recall 100% (12/12); 2 vòng Active Learning bổ sung 18 trang sống + vá IDN Homograph."),
        ("Sản phẩm sẵn sàng: ", "Web Dark Mode, XAI cục bộ, 3/3 SHA-256, 59/59 tests PASS, Dockerfile."),
    ], size=11.0, space_after=8.0, lead_color=GREEN_TXT)

    add_rect(sl, 4.66, 1.20, 4.0, 5.65, AMBER_BG, AMBER, radius=True)
    add_textbox(sl, 4.85, 1.32, 3.65, 0.34, "2. Hạn chế khách quan", size=13.0, bold=True, color=RGBColor(0x92, 0x40, 0x0E))
    add_bullets(sl, 4.85, 1.76, 3.65, 4.95, [
        ("Di sản dữ liệu Kaggle cũ: ", "Một số URL Joomla sạch (index.php?option=com_) vẫn có thể bị Tầng 1 chấm cao do mẫu defacement cũ."),
        ("Quy mô phishing sống ngắn ngày: ", "Liên kết lừa đảo nhanh bị gỡ (403/404) nên lớp độc hại sống Tầng 2 hiện mới có 187 trang (tỷ lệ ~1:8,5)."),
        ("Giới hạn quét 1 bước & chống bot: ", "Trang chặn bot (HTTP 403/Cloudflare) chưa đọc được HTML tĩnh; phishing ẩn form sang bước 2 chưa tự bấm chuyển trang."),
    ], size=11.0, space_after=10.0, lead_color=RGBColor(0x92, 0x40, 0x0E))

    add_rect(sl, 8.87, 1.20, 4.0, 5.65, BLUE_LIGHT, BLUE, radius=True)
    add_textbox(sl, 9.06, 1.32, 3.65, 0.34, "3. Hướng phát triển tiếp theo", size=13.0, bold=True, color=NAVY)
    add_bullets(sl, 9.06, 1.76, 3.65, 4.95, [
        ("Mở rộng kho sống định kỳ: ", "Tự động hóa Active Learning nâng lớp phishing sống lên 500+ miền gốc và thay dần mẫu Joomla cũ."),
        ("Nâng cấp thị giác Tầng 3: ", "Kết hợp DCT Perceptual Hash (pHash) hoặc MobileNet/CLIP ONNX để nhận diện logo bền vững cả ở chế độ dark mode."),
        ("Mở rộng dịch vụ thực tế: ", "Triển khai REST API (FastAPI) kết nối tiện ích mở rộng trình duyệt (Browser Extension) và tách container worker Tầng 3."),
    ], size=11.0, space_after=10.0, lead_color=NAVY)

    # =========================================================================
    # SLIDE 15: CẢM ƠN & DEMO TRỰC TIẾP (Q&A)
    # =========================================================================
    sl = prs.slides.add_slide(blank)
    set_bg(sl, NAVY_DARK)
    add_rect(sl, 0.0, 0.0, 0.28, 7.5, BLUE)
    add_rect(sl, 0.28, 0.0, 0.07, 7.5, AMBER)

    add_textbox(sl, 0.9, 1.45, 11.5, 0.55, "XIN CHÂN THÀNH CẢM ƠN THẦY VÀ CÁC BẠN ĐÃ LẮNG NGHE!",
                size=26.0, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_textbox(sl, 0.9, 2.20, 11.5, 0.55, "MỜI THẦY VÀ CÁC BẠN ĐẶT CÂU HỎI & XEM DEMO HỆ THỐNG TRỰC TIẾP",
                size=16.0, bold=True, color=AMBER, align=PP_ALIGN.CENTER)

    add_rect(sl, 2.0, 3.25, 9.33, 2.45, RGBColor(0x13, 0x26, 0x42), RGBColor(0x60, 0xA5, 0xFA), radius=True)
    add_textbox(sl, 2.3, 3.45, 8.75, 0.35, "KỊCH BẢN DEMO TRỰC TIẾP TRÊN GIAO DIỆN WEB (STREAMLIT)",
                size=12.5, bold=True, color=RGBColor(0x93, 0xC5, 0xFD), align=PP_ALIGN.CENTER)
    add_textbox(sl, 2.35, 3.90, 8.65, 1.65,
                "1. Trang chính chủ an toàn:  https://www.vietcombank.com.vn  &  https://docs.python.org\n"
                "2. Nhái ký tự Hy Lạp / Punycode:  https://gοοgle.com  &  https://vietcοmbank.com.vn\n"
                "3. Phishing sống đủ 3 tầng:  https://aryan-agrawal88.github.io/Netflix-startingpage-clone\n"
                "4. Phòng thủ chặn SSRF nội bộ:  http://169.254.169.254/latest/meta-data/",
                size=12.2, color=WHITE)

    add_textbox(sl, 0.9, 6.22, 11.5, 0.42,
                "Kho mã nguồn GitHub công khai:  https://github.com/truongvananh2110-del/do_an_hoc_may",
                size=13.0, bold=True, color=RGBColor(0x93, 0xC5, 0xFD), align=PP_ALIGN.CENTER)
    add_textbox(sl, 0.9, 6.72, 11.5, 0.35,
                "Nhóm sinh viên Lớp 24NS · Khoa Kỹ thuật Máy tính & Điện tử · VKU · 12/2026",
                size=11.0, italic=True, color=RGBColor(0xCB, 0xD5, 0xE1), align=PP_ALIGN.CENTER)
    sl.notes_slide.notes_text_frame.text = (
        "Cảm ơn thầy và các bạn đã theo dõi. Sau đây nhóm xin phép mở trực tiếp ứng dụng Web Streamlit để demo 4 kịch bản tiêu biểu."
    )

    prs.save(OUT_MAIN)
    shutil.copy2(OUT_MAIN, OUT_DOCS)
    print(f"Built presentation: {OUT_MAIN} ({OUT_MAIN.stat().st_size / (1024*1024):.2f} MB) | {len(prs.slides)} slides")
    print(f"Copied to docs/   : {OUT_DOCS}")


if __name__ == "__main__":
    build_deck()
