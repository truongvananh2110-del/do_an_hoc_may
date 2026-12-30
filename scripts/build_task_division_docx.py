# -*- coding: utf-8 -*-
"""Generate formal VKU group task-division Word document (max 2 members at 22%, sum = 100%)."""

import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"C:\Users\Lenovo\Downloads\do_an_hoc_may-main")
OUT_MAIN = ROOT / "Bang_Phan_chia_Cong_viec_Nhom_24NS.docx"
OUT_DOCS = ROOT / "do_an_hoc_may-main" / "docs" / "Bang_Phan_chia_Cong_viec_Nhom_24NS.docx"


def set_tnr(run, size_pt=12.0, bold=False, italic=False, color=None):
    run.font.name = "Times New Roman"
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("ascii", "hAnsi", "cs"):
        rFonts.set(qn(f"w:{attr}"), "Times New Roman")
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def set_cell_bg(cell, hex_color: str):
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>'))


def set_cell_margins(cell, top=85, bottom=85, left=105, right=105):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_borders(table, color="0F294A"):
    table._tbl.tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="8" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
            f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f"</w:tblBorders>"
        )
    )


def build():
    doc = Document()
    for s in doc.sections:
        s.top_margin = Cm(2.0)
        s.bottom_margin = Cm(2.0)
        s.left_margin = Cm(2.0)
        s.right_margin = Cm(2.0)

    # Header
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_after = Pt(2)
    set_tnr(p_org.add_run("TRƯỜNG ĐẠI HỌC CÔNG NGHỆ THÔNG TIN VÀ TRUYỀN THÔNG VIỆT – HÀN (VKU)"), 11.5, bold=True)

    p_fac = doc.add_paragraph()
    p_fac.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_fac.paragraph_format.space_after = Pt(12)
    set_tnr(p_fac.add_run("KHOA KỸ THUẬT MÁY TÍNH VÀ ĐIỆN TỬ"), 11.0, bold=True)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(4)
    set_tnr(p_title.add_run("BẢNG PHÂN CHIA CÔNG VIỆC VÀ ĐÁNH GIÁ ĐÓNG GÓP NHÓM"), 14.5, bold=True, color=RGBColor(0x0F, 0x29, 0x4A))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(10)
    set_tnr(
        p_sub.add_run("Học phần: Đồ án Học máy  |  Lớp: 24NS  |  GVHD: ThS. Nguyễn Đỗ Công Pháp"),
        11.5,
        italic=True,
    )

    p_topic = doc.add_paragraph()
    p_topic.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p_topic.paragraph_format.space_after = Pt(10)
    set_tnr(p_topic.add_run("Đề tài: "), 12.0, bold=True)
    set_tnr(
        p_topic.add_run(
            "Xây dựng Hệ thống Phát hiện URL Lừa đảo và Mã độc Đa tầng kết hợp Gradient Boosting, "
            "Đặc trưng Lexical – TF-IDF, Thanh tra Web An toàn và Phân tích Ngữ nghĩa (web-evidence-v4)."
        ),
        12.0,
    )

    # Main Table (6 cols: STT, Họ tên, MSSV, Công việc đảm nhận, Tỷ lệ (%), Ký tên)
    headers = ["STT", "Họ và tên", "MSSV", "Công việc đảm nhận", "Tỷ lệ\n(%)", "Ký tên"]
    rows = [
        [
            "1",
            "Trương Văn Anh",
            "24NS002",
            "Xây dựng Tầng 2 chống SSRF/DNS Rebinding, WebDetector đơn điệu & Meta-Stacking; kiểm thử độ bền 6 kịch bản & vá IDN Homograph; quản lý kho GitHub, tổng hợp hệ thống & thuyết trình Slides 9–11.",
            "22%",
            "",
        ],
        [
            "2",
            "Trần Văn Khánh Toàn",
            "24NS065",
            "Nghiên cứu cơ sở toán học, xây dựng đặc trưng lai 173 chiều Tầng 1 (23 Lexical + 150 TF-IDF SVD), thực nghiệm đối chứng 5-Fold CV 4 thuật toán, tuning HistGradientBoosting & thuyết trình Slides 5–8.",
            "22%",
            "",
        ],
        [
            "3",
            "Lê Đức Tình",
            "24NS064",
            "Kiểm toán làm sạch kho 1,2 triệu → 599.096 URL, chuẩn hóa Canonical URL, chia nhóm chống rò rỉ miền gốc eTLD+1, cắt trần Tầng 2, thiết kế kiến trúc tổng thể & thuyết trình Slides 1–4.",
            "19%",
            "",
        ],
        [
            "4",
            "Nguyễn Thị Thanh Huyền",
            "24NS026",
            "Triển khai Tầng 3 (Chromium ngoại tuyến, 14 chữ ký logo, MiniLM ONNX INT8), kiểm chứng thực tế Live OOD 88 URL, thực hiện 2 vòng Active Learning (1.762 → 1.780 trang sống) & thuyết trình Slides 12–13.",
            "19%",
            "",
        ],
        [
            "5",
            "Phạm Anh Tú",
            "24NS067",
            "Xây dựng giao diện Web SOC Dark Mode (app.py), biểu đồ XAI cục bộ, cơ chế tự cập nhật biểu đồ, khóa toàn vẹn SHA-256, Docker non-root, bộ 59 kiểm thử tự động, thuyết trình Slides 14–16 & Demo trực tiếp.",
            "18%",
            "",
        ],
    ]

    widths = [Cm(1.0), Cm(3.6), Cm(1.9), Cm(7.2), Cm(1.5), Cm(1.8)]
    tbl = doc.add_table(rows=2 + len(rows), cols=6)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_borders(tbl)

    # Header row
    for j, h in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.width = widths[j]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_bg(cell, "0F294A")
        set_cell_margins(cell, 90, 90, 80, 80)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        set_tnr(p.add_run(h), 11.0, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    # Data rows
    for i, rdata in enumerate(rows, start=1):
        bg = "F8FAFC" if i % 2 == 0 else "FFFFFF"
        for j, val in enumerate(rdata):
            cell = tbl.cell(i, j)
            cell.width = widths[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 80, 80, 85, 85)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j in (0, 2, 4, 5) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.18
            p.paragraph_format.space_after = Pt(0)
            set_tnr(p.add_run(val), 11.0, bold=(j in (1, 4)))

    # Total row
    tot_idx = len(rows) + 1
    merged = tbl.cell(tot_idx, 0).merge(tbl.cell(tot_idx, 3))
    set_cell_bg(merged, "EFF6FF")
    set_cell_margins(merged, 85, 85, 90, 90)
    pm = merged.paragraphs[0]
    pm.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pm.paragraph_format.space_after = Pt(0)
    set_tnr(pm.add_run("TỔNG CỘNG (Quy ước: tối đa 2 thành viên đạt 22%)"), 11.0, bold=True, color=RGBColor(0x0F, 0x29, 0x4A))

    c_pct = tbl.cell(tot_idx, 4)
    c_pct.width = widths[4]
    set_cell_bg(c_pct, "EFF6FF")
    set_cell_margins(c_pct, 85, 85, 80, 80)
    pp = c_pct.paragraphs[0]
    pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pp.paragraph_format.space_after = Pt(0)
    set_tnr(pp.add_run("100%"), 11.5, bold=True, color=RGBColor(0x0F, 0x29, 0x4A))

    c_sig = tbl.cell(tot_idx, 5)
    c_sig.width = widths[5]
    set_cell_bg(c_sig, "EFF6FF")

    # Note & Signature footer
    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_before = Pt(10)
    p_note.paragraph_format.space_after = Pt(14)
    set_tnr(
        p_note.add_run(
            "Cam kết: Các thành viên trong nhóm đã thống nhất tỷ lệ đóng góp trên theo khối lượng công việc "
            "thực tế thực hiện trong suốt quá trình làm đồ án."
        ),
        11.0,
        italic=True,
    )

    p_date = doc.add_paragraph()
    p_date.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_date.paragraph_format.space_after = Pt(6)
    set_tnr(p_date.add_run("Đà Nẵng, ngày 30 tháng 12 năm 2026"), 11.5, italic=True)

    sig_tbl = doc.add_table(rows=1, cols=2)
    sig_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    # Borderless signature table
    sig_tbl._tbl.tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="none"/><w:bottom w:val="none"/><w:left w:val="none"/>'
            f'<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
            f"</w:tblBorders>"
        )
    )
    cL, cR = sig_tbl.cell(0, 0), sig_tbl.cell(0, 1)
    cL.width, cR.width = Cm(8.5), Cm(8.5)

    pL = cL.paragraphs[0]
    pL.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_tnr(pL.add_run("GIẢNG VIÊN HƯỚNG DẪN\n"), 11.5, bold=True)
    set_tnr(pL.add_run("(Ký và ghi rõ họ tên)\n\n\n\n"), 10.5, italic=True)
    set_tnr(pL.add_run("ThS. Nguyễn Đỗ Công Pháp"), 11.5, bold=True)

    pR = cR.paragraphs[0]
    pR.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_tnr(pR.add_run("ĐẠI DIỆN NHÓM SINH VIÊN\n"), 11.5, bold=True)
    set_tnr(pR.add_run("(Ký và ghi rõ họ tên)\n\n\n\n"), 10.5, italic=True)
    set_tnr(pR.add_run("Trương Văn Anh"), 11.5, bold=True)

    doc.save(str(OUT_MAIN))
    OUT_DOCS.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(OUT_MAIN), str(OUT_DOCS))
    print(f"SAVED: {OUT_MAIN} ({OUT_MAIN.stat().st_size:,} bytes)")
    print(f"COPIED: {OUT_DOCS}")


if __name__ == "__main__":
    build()
