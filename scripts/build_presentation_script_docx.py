# -*- coding: utf-8 -*-
"""Generate Kich_ban_Thuyet_trinh_va_Van_dap_24NS.docx aligned 100% with the 16-slide deck & report."""

import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"C:\Users\Lenovo\Downloads\do_an_hoc_may-main")
OUT_MAIN = ROOT / "Kich_ban_Thuyet_trinh_va_Van_dap_24NS.docx"
OUT_DOCS = ROOT / "do_an_hoc_may-main" / "docs" / "Kich_ban_Thuyet_trinh_va_Van_dap_24NS.docx"

NAVY = RGBColor(0x0F, 0x29, 0x4A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
RED = RGBColor(0xB9, 0x1C, 0x1C)


def set_cell_bg(cell, hex_color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def add_callout(doc: Document, title: str, lines: list[str], fill_hex="EFF6FF", border_hex="1D4ED8"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, fill_hex)
    set_cell_margins(cell, top=110, bottom=110, left=170, right=150)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(10.5)
    r.font.color.rgb = NAVY
    for idx, line in enumerate(lines):
        p2 = cell.add_paragraph()
        p2.paragraph_format.space_before = Pt(1)
        p2.paragraph_format.space_after = Pt(2 if idx < len(lines) - 1 else 0)
        p2.paragraph_format.line_spacing = 1.18
        r2 = p2.add_run(line)
        r2.font.size = Pt(10)
        r2.font.color.rgb = SLATE
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_section_header(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="4" w:color="1D4ED8"/></w:pBdr>'
    )
    pPr.append(pBdr)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(13.5)
    r.font.color.rgb = NAVY
    return p


def add_member_banner(doc: Document, member: str, slides_str: str, duration: str, report_map: str):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, "0F294A")
    set_cell_margins(cell, top=100, bottom=100, left=160, right=160)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(2)
    r1 = p.add_run(f"{member}  |  {slides_str}  ({duration})")
    r1.bold = True
    r1.font.size = Pt(11.5)
    r1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_before = Pt(0)
    p2.paragraph_format.space_after = Pt(0)
    r2 = p2.add_run(f"Đối chiếu báo cáo: {report_map}")
    r2.font.size = Pt(9.5)
    r2.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_slide_block(
    doc: Document,
    slide_no: int,
    slide_title: str,
    report_ref: str,
    duration: str,
    key_numbers: str,
    speech_paragraphs: list[str],
    transition: str | None = None,
):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r_tag = p.add_run(f"SLIDE {slide_no} ({duration}) — ")
    r_tag.bold = True
    r_tag.font.size = Pt(11)
    r_tag.font.color.rgb = BLUE
    r_title = p.add_run(slide_title)
    r_title.bold = True
    r_title.font.size = Pt(11)
    r_title.font.color.rgb = NAVY

    p_meta = doc.add_paragraph()
    p_meta.paragraph_format.space_before = Pt(0)
    p_meta.paragraph_format.space_after = Pt(3)
    r_m1 = p_meta.add_run("• Báo cáo chuẩn: ")
    r_m1.bold = True
    r_m1.font.size = Pt(9.5)
    r_m1.font.color.rgb = MUTED
    r_m2 = p_meta.add_run(report_ref)
    r_m2.font.size = Pt(9.5)
    r_m2.font.color.rgb = MUTED

    p_num = doc.add_paragraph()
    p_num.paragraph_format.space_before = Pt(0)
    p_num.paragraph_format.space_after = Pt(4)
    r_n1 = p_num.add_run("• Số liệu & từ khóa chốt: ")
    r_n1.bold = True
    r_n1.font.size = Pt(9.8)
    r_n1.font.color.rgb = TEAL
    r_n2 = p_num.add_run(key_numbers)
    r_n2.font.size = Pt(9.8)
    r_n2.font.color.rgb = SLATE

    for idx, text in enumerate(speech_paragraphs):
        ps = doc.add_paragraph()
        ps.paragraph_format.left_indent = Cm(0.45)
        ps.paragraph_format.space_before = Pt(1)
        ps.paragraph_format.space_after = Pt(3)
        ps.paragraph_format.line_spacing = 1.2
        if idx == 0:
            rl = ps.add_run("Lời thoại gợi ý: ")
            rl.bold = True
            rl.font.size = Pt(10)
            rl.font.color.rgb = NAVY
        rs = ps.add_run(text)
        rs.font.size = Pt(10)
        rs.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    if transition:
        pt = doc.add_paragraph()
        pt.paragraph_format.left_indent = Cm(0.45)
        pt.paragraph_format.space_before = Pt(1)
        pt.paragraph_format.space_after = Pt(5)
        rt1 = pt.add_run("↳ Câu chuyển: ")
        rt1.bold = True
        rt1.italic = True
        rt1.font.size = Pt(9.8)
        rt1.font.color.rgb = BLUE
        rt2 = pt.add_run(transition)
        rt2.italic = True
        rt2.font.size = Pt(9.8)
        rt2.font.color.rgb = SLATE


def add_qa_item(doc: Document, num: int, category: str, question: str, answer: str, ref: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r1 = p.add_run(f"Câu {num} [{category}]: ")
    r1.bold = True
    r1.font.size = Pt(10.5)
    r1.font.color.rgb = RED
    r2 = p.add_run(question)
    r2.bold = True
    r2.font.size = Pt(10.5)
    r2.font.color.rgb = NAVY

    pa = doc.add_paragraph()
    pa.paragraph_format.left_indent = Cm(0.45)
    pa.paragraph_format.space_before = Pt(1)
    pa.paragraph_format.space_after = Pt(2)
    pa.paragraph_format.line_spacing = 1.2
    ra1 = pa.add_run("Trả lời chuẩn: ")
    ra1.bold = True
    ra1.font.size = Pt(10)
    ra1.font.color.rgb = TEAL
    ra2 = pa.add_run(answer)
    ra2.font.size = Pt(10)
    ra2.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    pr = doc.add_paragraph()
    pr.paragraph_format.left_indent = Cm(0.45)
    pr.paragraph_format.space_before = Pt(0)
    pr.paragraph_format.space_after = Pt(4)
    rr = pr.add_run(f"(Dẫn chứng: {ref})")
    rr.italic = True
    rr.font.size = Pt(9)
    rr.font.color.rgb = MUTED


def build():
    doc = Document()

    for section in doc.sections:
        section.top_margin = Cm(1.8)
        section.bottom_margin = Cm(1.8)
        section.left_margin = Cm(2.0)
        section.right_margin = Cm(2.0)

    style = doc.styles["Normal"]
    style.font.name = "Segoe UI"
    style.font.size = Pt(10)

    # Header banner
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_after = Pt(2)
    r = p_top.add_run("TRƯỜNG ĐẠI HỌC CNTT & TT VIỆT – HÀN (VKU) · KHOA KỸ THUẬT MÁY TÍNH & ĐIỆN TỬ")
    r.bold = True
    r.font.size = Pt(9.5)
    r.font.color.rgb = MUTED

    p_h = doc.add_paragraph()
    p_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_h.paragraph_format.space_before = Pt(4)
    p_h.paragraph_format.space_after = Pt(4)
    rh = p_h.add_run("KỊCH BẢN THUYẾT TRÌNH & NGÂN HÀNG VẤN ĐÁP ĐỒ ÁN HỌC MÁY")
    rh.bold = True
    rh.font.size = Pt(16)
    rh.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(10)
    rs = p_sub.add_run(
        "Đề tài: Xây dựng Hệ thống Phát hiện URL Lừa đảo và Mã độc Đa tầng (web-evidence-v4)\n"
        "Lớp: 24NS  ·  GVHD: ThS. Nguyễn Đỗ Công Pháp  ·  Bám sát 100% 16 Slide & Báo cáo Hoàn chỉnh"
    )
    rs.font.size = Pt(10)
    rs.font.color.rgb = SLATE

    # Overview table
    add_section_header(doc, "I. BẢNG PHÂN CÔNG 5 THÀNH VIÊN & ÁNH XẠ BÁO CÁO – SLIDE")

    tbl = doc.add_table(rows=6, cols=5)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    headers = ["STT", "Thành viên (Lớp 24NS)", "Slide phụ trách", "Đối chiếu Báo cáo Word", "Thời lượng"]
    rows_data = [
        ("1", "Lê Đức Tình (24NS064)", "Slides 1 – 4", "Mở đầu (1 – 7, Bảng 0.2); Chương 2 (2.1 – 2.4, Bảng 2.2)", "~2,5 phút"),
        ("2", "Trần Văn Khánh Toàn (24NS065)", "Slides 5 – 8", "Chương 1 (1.1 – 1.8, Bảng 1.1–1.2, CT 1.12–1.15); Chương 3 (3.1); Chương 4 (4.1 – 4.5)", "~2,5 phút"),
        ("3", "Trương Văn Anh (24NS002)", "Slides 9 – 11", "Chương 4 (4.6 – 4.7, Hình 4.4); Chương 3 (3.1.1b, 3.2 – 3.3); Chương 5 (5.1 – 5.3)", "~2,5 phút"),
        ("4", "Nguyễn Thị Thanh Huyền (24NS026)", "Slides 12 – 13", "Chương 3 (3.4, Thuật toán 3); Chương 5 (5.4 – 5.6, Bảng 5.8, Hình 5.4)", "~2,0 phút"),
        ("5", "Phạm Anh Tú (24NS067)", "Slides 14 – 16 + Demo", "Chương 2 (2.5, Bảng 2.3); Chương 3 (3.5, Hình 3.5); Chương 5 (5.7, Bảng 5.9); Kết luận & Phụ lục A–E", "~4,5 phút"),
    ]
    widths = [Cm(1.1), Cm(4.6), Cm(2.8), Cm(6.5), Cm(2.0)]
    for j, h in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.width = widths[j]
        set_cell_bg(cell, "0F294A")
        set_cell_margins(cell, 80, 80, 90, 90)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j in (0, 2, 4) else WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for i, rdata in enumerate(rows_data, start=1):
        bg = "F8FAFC" if i % 2 == 0 else "FFFFFF"
        for j, val in enumerate(rdata):
            cell = tbl.cell(i, j)
            cell.width = widths[j]
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 75, 75, 90, 90)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j in (0, 2, 4) else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(val)
            run.bold = j in (0, 1)
            run.font.size = Pt(9.5)
            run.font.color.rgb = NAVY if j == 1 else SLATE

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)

    add_callout(
        doc,
        "LƯU Ý ĐỒNG BỘ SỐ LIỆU GIỮA BÁO CÁO (~65 TRANG) VÀ SLIDE 16 TRANG",
        [
            "• Cả Báo cáo bản 65 trang (Mục 4.7, Mục 5.6, Mục 5.7, Phụ lục B–E) và Slide 16 trang hiện đã ĐỒNG BỘ 100%: bao gồm bản vá IDN Homograph, 2 vòng Active Learning (1.762 → 1.780 trang sống), giao diện SOC Dark Mode, 59/59 kiểm thử tự động và SHA-256 mới nhất.",
            "• Cách giải thích mạch lạc khi thầy xem song song Mục 5.3 (mốc nền 1.762 trang) và Mục 5.6 / Slide 11 (mốc sau 2 vòng Active Learning 1.780 trang): Mốc nền 1.762 trang đạt Acc 94,49%, F1 0,7052, Recall 66,67%; sau khi nạp thêm 18 trang sống khó ở 2 vòng Active Learning (lên 1.780 trang), Stacking đạt Acc 93,82%, F1 0,6995, ROC-AUC 0,9219 và nâng Recall lên 68,45% (bắt thêm 12 ca phishing HTTPS giàu script từng bị lọt).",
            "• Thời gian 5-Fold của HistGradientBoosting trên Slide 7 là 19,4 giây cho cả 5 fold (~3,9 giây/fold), đã khớp đồng nhất giữa bảng số liệu và ghi chú.",
        ],
        fill_hex="FEFCE8",
        border_hex="D97706",
    )

    # PART II: DETAILED SCRIPT
    add_section_header(doc, "II. KỊCH BẢN THUYẾT TRÌNH CHI TIẾT 16 SLIDE (10 – 12 PHÚT)")

    # MEMBER 1: LÊ ĐỨC TÌNH
    add_member_banner(
        doc,
        "PHẦN 1 — LÊ ĐỨC TÌNH (24NS064)",
        "SLIDES 1 – 4",
        "~2,5 phút",
        "Mở đầu (1 – 6) & Chương 2 (Mục 2.1 – 2.4)",
    )
    add_slide_block(
        doc,
        1,
        "Trang bìa — Giới thiệu đề tài & Nhóm thực hiện",
        "Trang bìa VKU & Mở đầu (Báo cáo)",
        "15 giây",
        "Tên đề tài web-evidence-v4; 5 thành viên lớp 24NS; GVHD ThS. Nguyễn Đỗ Công Pháp.",
        [
            "“Em xin kính chào thầy và các bạn. Hôm nay nhóm sinh viên lớp 24NS gồm 5 thành viên xin phép trình bày đồ án học phần Học máy với đề tài: Xây dựng hệ thống phát hiện URL lừa đảo và mã độc đa tầng, kết hợp Gradient Boosting, đặc trưng Lexical – TF-IDF, thanh tra web an toàn và phân tích ngữ nghĩa (phiên bản web-evidence-v4), dưới sự hướng dẫn của ThS. Nguyễn Đỗ Công Pháp.”"
        ],
    )
    add_slide_block(
        doc,
        2,
        "Vì sao chọn đề tài? Bối cảnh thực tế và 3 lỗ hổng cần giải quyết",
        "Mở đầu — Mục 1 (Lý do chọn đề tài) & Mục 2 (Mục tiêu nghiên cứu)",
        "45 giây",
        "3 lỗ hổng: (1) học vẹt http/https & rò rỉ host; (2) chỉ dựa 1 điểm URL lọt free hosting; (3) mở trình duyệt mọi link chậm + dính SSRF.",
        [
            "“Thưa thầy, thực tế tấn công phishing hiện nay tại Việt Nam nhắm vào ngân hàng, ví điện tử và cổng dịch vụ công ngày càng tinh vi: kẻ xấu mua được chứng chỉ HTTPS miễn phí và dựng trang giả ngay trên các nền tảng uy tín như github.io hay vercel.app. Qua khảo sát, nhóm nhận thấy các cách tiếp cận phổ biến còn 3 lỗ hổng lớn:”",
            "“Thứ nhất, nhiều mô hình chia dữ liệu ngẫu nhiên nên vô tình học thuộc tên miền và học vẹt giao thức http/https — chỉ cần kẻ xấu đổi sang https là điểm báo động tụt mạnh. Thứ hai, nếu chỉ nhìn mỗi chuỗi URL thì hoàn toàn mù trước trang lừa đảo đặt trên hosting miễn phí. Thứ ba, nếu mang trình duyệt thật đi quét mọi URL thì quá chậm và rất dễ dính tấn công SSRF vào mạng nội bộ.”",
        ],
        "“Chính vì vậy, mục tiêu của nhóm là xây dựng hệ thống 3 tầng có điều kiện, nhưng trước khi chọn thuật toán, nhóm đã kiểm toán làm sạch dữ liệu rất chặt ở Slide 3.”",
    )
    add_slide_block(
        doc,
        3,
        "Kiểm toán Dữ liệu và Quy trình Chống Rò rỉ theo Miền gốc (eTLD+1)",
        "Chương 2 — Mục 2.2 (Nguồn dữ liệu), 2.3 (Canonical URL) & 2.4 (Chống rò rỉ eTLD+1 & Cắt trần)",
        "50 giây",
        "1.200.537 URL thô → loại 94.742 xung đột → 599.096 sạch (183.633 host); tách bỏ 103.734 URL trùng miền gốc với Tầng 2; Train/Test 159.999 / 40.001; Tầng 2: 1.780 web sống (1.685 miền gốc, ≤ 5 mẫu/miền gốc xóa 73,5% wcomhost.com, HTML trung vị 122 B → 19.904 B).",
        [
            "“Trên Slide 3 là toàn bộ quy trình kiểm toán dữ liệu mà nhóm trình bày ở Chương 2. Từ 1.200.537 URL thô gộp từ 2 nguồn Kaggle gồm 4 nhóm Benign, Phishing, Defacement và Malware, nhóm chuẩn hóa Canonical URL và phát hiện có tới 94.742 URL mang hai nhãn trái ngược nhau nên đã loại bỏ hoàn toàn, thu về 599.096 URL sạch thuộc 183.633 host duy nhất.”",
            "“Để đảm bảo 0% rò rỉ dữ liệu, nhóm tách 103.734 URL trùng miền gốc với kho Tầng 2, rồi chia Train/Test theo miền gốc eTLD+1 (159.999 train / 40.001 test). Riêng kho web sống Tầng 2 hiện có 1.780 trang sống thuộc 1.685 miền gốc sau khi cắt trần tối đa 5 mẫu mỗi miền gốc — bước này đã xóa sự áp đảo 73,5% mẫu rác của wcomhost.com và nâng dung lượng HTML trung vị từ 122 byte lên 19.904 byte. Ngoài ra còn có 88 URL Live OOD và 24 kịch bản Benchmark độc lập.”",
        ],
    )
    add_slide_block(
        doc,
        4,
        "Kiến trúc Phòng thủ 3 Tầng Có điều kiện (web-evidence-v4)",
        "Chương 2 — Mục 2.1 (Kiến trúc tổng thể 3 tầng, Hình 2.1)",
        "40 giây",
        "3 vòng gác cổng: Tầng 1 (<10ms, chuỗi URL) → Tầng 2 (SSRF + HTML/DNS/TLS + Meta-Stacking) → Tầng 3 có điều kiện (Chromium ngoại tuyến + 14 logo + MiniLM ONNX).",
        [
            "“Với dữ liệu sạch đó, nhóm thiết kế kiến trúc 3 tầng có điều kiện như Hình 2.1 trên slide. Khi người dùng dán một URL: Tầng 1 phân loại chuỗi URL chỉ trong vài mili-giây mà không cần ra mạng. Tầng 2 mới đi tải HTML, kiểm tra DNS và chứng chỉ TLS trong vỏ bọc chống SSRF, rồi gộp bằng chứng Tầng 1 và Tầng 2 qua Meta-Stacking.”",
            "“Điểm khác biệt là Tầng 3 không chạy bừa bãi mà chỉ kích hoạt có điều kiện khi điểm rơi vào vùng nghi ngờ, hai tầng mâu thuẫn hoặc gặp tên miền lưu trữ miễn phí như github.io — lúc đó Chromium ngoại tuyến mới dựng trang, soi logo và dùng MiniLM đọc hiểu câu chữ.”",
        ],
        "“Để trình bày rõ cơ sở toán học cốt lõi và cách Tầng 1 huấn luyện, phân loại URL, em xin mời bạn Trần Văn Khánh Toàn tiếp tục.”",
    )

    # MEMBER 2: TRẦN VĂN KHÁNH TOÀN
    add_member_banner(
        doc,
        "PHẦN 2 — TRẦN VĂN KHÁNH TOÀN (24NS065)",
        "SLIDES 5 – 8",
        "~2,5 phút",
        "Chương 1 (1.1 – 1.8), Chương 3 (3.1) & Chương 4 (4.1 – 4.4)",
    )
    add_slide_block(
        doc,
        5,
        "4 Công thức Trọng tâm Xuyên suốt Hệ thống 3 Tầng",
        "Chương 1 — Mục 1.2, 1.3, 1.5 & 1.8 (4 công thức cốt lõi nhất; các công thức chi tiết khác xem đầy đủ trong Báo cáo)",
        "45 giây",
        "1. Entropy Shannon H(s); 2. Sublinear TF-IDF (3–5 gram) + Truncated SVD k=150; 3. HGB g_i, h_i, w_j*; 4. Kiểm định McNemar χ².",
        [
            "“Slide 5 chọn lọc 4 công thức trọng tâm nhất xuyên suốt 3 tầng của hệ thống:”",
            "“Thứ nhất là Entropy Shannon đo độ ngẫu nhiên ký tự để phát hiện tên miền sinh tự động DGA (miền sạch như google.com chỉ khoảng 2,85 bit còn miền ngẫu nhiên vượt 3,9 bit). Thứ hai là Sublinear TF-IDF cắt URL thành mảnh 3–5 ký tự để bắt từ nhái như paypa1, dùng log chống nhồi chữ lặp rồi chiếu bằng Truncated SVD từ 10.000 cột thưa xuống 150 chiều đặc — chỉ fit trong tập Train để không rò rỉ.”",
            "“Thứ ba là công thức đạo hàm bậc 1 (g_i là sai số), bậc 2 (h_i là độ bất định) và giá trị lá tối ưu w_j* có phạt L2 λ của HistGradientBoosting trên 255 thùng histogram. Cuối cùng là kiểm định thống kê McNemar chỉ dựa trên hai ô bất đồng b và c để chứng minh kết hợp đa tầng Stacking vượt trội thực sự (p < 10⁻⁶) chứ không phải do ngẫu nhiên.”",
        ],
    )
    add_slide_block(
        doc,
        6,
        "Thiết kế Đặc trưng Lai 173 Chiều và Bộ phân loại URLDetector",
        "Chương 3 — Mục 3.1 (3.1.1 & 3.1.2, Hình 2.2)",
        "35 giây",
        "Nhánh A: 23 Lexical (bỏ http/https, PSL eTLD+1, Homoglyph/Typosquatting) + Nhánh B: 150 TF-IDF SVD = 173 chiều → Dual-HGB Soft Voting + lớp URLDetector (sàn ≥80% nhái chữ/IDN, ≥70% sai TLD).",
        [
            "“Ở Slide 6, Tầng 1 biểu diễn mỗi URL thành 173 chiều qua 2 nhánh song song: Nhánh A gồm 23 đặc trưng Lexical đã tước bỏ hoàn toàn giao thức http/https (đo độ dài, tỷ lệ số, entropy, tên miền PSL và phát hiện nhái chữ); Nhánh B gồm 150 chiều ngữ cảnh từ TF-IDF và SVD.”",
            "“173 chiều này được đưa vào cặp mô hình Dual-HistGradientBoosting lấy trung bình xác suất (Soft Voting), bao bọc bên ngoài bởi lớp URLDetector để nâng sàn rủi ro lên tối thiểu 80% khi phát hiện nhái thương hiệu/IDN và 70% khi trùng tên thương hiệu nhưng sai đuôi TLD.”",
        ],
    )
    add_slide_block(
        doc,
        7,
        "5-Fold CV: Chứng minh Tác hại Chia Ngẫu nhiên & Sự vượt trội của HGB",
        "Chương 4 — Mục 4.2 (So sánh Random Split vs Root-Domain GroupKFold)",
        "45 giây",
        "4 thuật toán: LR, Decision Tree, Random Forest, HGB. Random Split trùng 59,57% host → F1 ảo +0,034..+0,046. Root-Domain (0% trùng): HGB dẫn đầu F1 = 0,8665 ± 0,0058, ROC-AUC = 0,9548 ± 0,0029, tổng 19,4s.",
        [
            "“Để chứng minh lý do chọn HistGradientBoosting chứ không chọn cảm tính, nhóm chạy đối chứng 5-Fold Cross-Validation trên 4 thuật toán: Logistic Regression, Decision Tree, Random Forest và HistGradientBoosting dưới hai chế độ chia.”",
            "“Kết quả bảng trên Slide 7 chứng minh hai điều rất rõ: thứ nhất, nếu chia ngẫu nhiên thì có tới 59,57% host ở tập Test bị trùng từ Train, làm F1 bị thổi phồng ảo từ 0,034 đến 0,046 điểm. Thứ hai, khi ép tách miền gốc 0% rò rỉ, HistGradientBoosting dẫn đầu toàn diện với F1 = 0,8665 ± 0,0058 và ROC-AUC = 0,9548 ± 0,0029, vượt xa Random Forest (0,8470) và Logistic Regression (0,8250).”",
        ],
    )
    add_slide_block(
        doc,
        8,
        "Dò Siêu tham số Nội bộ và Hiệu năng trên 40.001 URL Miền mới",
        "Chương 4 — Mục 4.3 (Tuning 3-Fold Group-CV) & Mục 4.4 (Đánh giá 40.001 URL Unseen-Host)",
        "35 giây",
        "HGB_shallow_lr0.10 (31 lá, 20 mẫu/lá, 3-Fold F1 = 0,8608), ngưỡng τ = 0,64, tăng cường 10% query. Test 40.001 URL (16.437 host mới): Acc 90,69%, Prec 94,27%, Rec 83,62%, F1 0,8863, AUC 0,9694, ECE 0,0239. Từng loại: benign 96,10%, malware 96,83%, defacement 84,52%, phishing 78,40%.",
        [
            "“Sau khi chọn HGB, nhóm dò 5 cấu hình bằng 3-Fold Group-CV nội bộ và chọn cấu hình nông HGB_shallow_lr0.10 (31 lá) để chống quá khớp, chọn ngưỡng cảnh báo τ = 0,64 trên tập Validation và tăng cường 10% dữ liệu gắn tham số query.”",
            "“Đem kiểm thử độc lập trên 40.001 URL thuộc 16.437 host hoàn toàn mới, Tầng 1 đạt Accuracy 90,69%, Precision 94,27%, Recall 83,62%, F1 0,8863, ROC-AUC 0,9694 và sai số hiệu chuẩn ECE chỉ 0,0239. Nhóm Malware và Benign đạt trên 96%, còn riêng Phishing ở mức 78,40% — đây chính là lý do phải bổ sung Tầng 2 và Tầng 3.”",
        ],
        "“Vậy khi kẻ tấn công cố tình biến đổi URL hoặc dùng ký tự Hy Lạp để đánh lừa, hệ thống chống chịu thế nào và Tầng 2 hỗ trợ ra sao? Mời bạn Trương Văn Anh trình bày tiếp.”",
    )

    # MEMBER 3: TRƯƠNG VĂN ANH
    add_member_banner(
        doc,
        "PHẦN 3 — TRƯƠNG VĂN ANH (24NS002)",
        "SLIDES 9 – 11",
        "~2,5 phút",
        "Chương 4 (4.6), Chương 3 (3.2 – 3.3) & Chương 5 (5.1 – 5.3)",
    )
    add_slide_block(
        doc,
        9,
        "Chứng minh Độ bền trước Né tránh (4.000 URL) & Giả mạo Ký tự Hy Lạp/Cyrillic",
        "Chương 4 — Mục 4.6 (Kiểm thử Độ bền 6 kịch bản) & Mục 4.7 (Thực nghiệm IDN Homograph, Bảng 4.7, Hình 4.4)",
        "50 giây",
        "6 kịch bản (n=4.000): http↔https ΔF1 = 0,0000; Case/Slash −0,0011; Lookalike +0,0362; Evasion Query +0,0176. IDN sau vá: gοοgle.com 32,0%→85,9%; xn--ggle-0nda.com 47,4%→83,6%; fαcebook.com 20,8%→80,0%; pаypal.com 51,4%→92,9%; vietcοmbank.com.vn 94,0%→98,1%.",
        [
            "“Ở Slide 9 là hai kiểm chứng thực chiến về độ bền Tầng 1. Bảng A thử 6 kịch bản né tránh trên 4.000 URL miền mới: khi đảo giao thức http sang https, ΔF1 bằng đúng 0,0000 tuyệt đối vì giao thức đã bị tước bỏ từ bước trích xuất đặc trưng; khi thêm chữ hoa hay dấu gạch chéo chỉ lệch 0,0011; còn khi kẻ xấu nối thêm tham số vô hại ?utm_source=... thì F1 không hề tụt mà tăng +0,0176 nhờ bước tăng cường query lúc train.”",
            "“Bảng B là bản vá lỗ hổng IDN Homograph: ban đầu các tên miền đánh tráo ký tự Hy Lạp hoặc Cyrillic như gοοgle.com hay fαcebook.com bị lọt ở mức 20–51%. Sau khi nhóm bổ sung bộ giải mã Punycode và ánh xạ ký tự đồng dạng về Latin, toàn bộ đều bị bắt ở mức nguy cơ cao từ 80% đến 98,1%.”",
        ],
    )
    add_slide_block(
        doc,
        10,
        "Thanh tra Web An toàn (SSRF), WebDetector Đơn điệu & Meta-Stacking",
        "Chương 3 — Mục 3.2 (3.2.1 & 3.2.2) & Mục 3.3 (Meta-Stacking)",
        "50 giây",
        "SSRF IPv4/IPv6 + ghim IP chống DNS Rebinding + certifi + cắt 512 KB. WebDetector: bỏ 4 cột shortcut, ép monotonic_cst (±1), MonotoneContent (22,6% → 88,0%). Meta-Stacking: 48,3% (L1) / 42,6% (L2) / 9,0% (Luật), class_weight={0:1, 1:2}.",
        [
            "“Sang Slide 10 là lõi thuật toán của Tầng 2. Khi đi tải trang web lạ, lớp bảo vệ SSRF chặn mọi dải IP nội bộ cả IPv4 lẫn IPv6, ghim trực tiếp IP đã duyệt để chống DNS Rebinding, xác thực chứng chỉ bằng certifi và giới hạn đọc tối đa 512 KB để chống Zip Bomb.”",
            "“Về học máy Tầng 2, nhóm loại bỏ 4 cột dễ gây học vẹt, dùng trọng số miền gốc eTLD+1 và ép ràng buộc đơn điệu monotonic_cst cùng mô hình MonotoneContent (L-BFGS-B với θ_j ≥ 0,35) để đảm bảo các dấu hiệu như ô mật khẩu hay form gửi ra ngoài luôn làm tăng điểm rủi ro — giúp kéo điểm một ca phishing sống từ 22,6% lên 88,0%. Sau đó, Meta-Stacking tổng hợp xác suất Tầng 1 (48,3%), Tầng 2 (42,6%) và điểm luật (9,0%) với trọng số lớp 1:2 nhằm ưu tiên không bỏ sót phishing.”",
        ],
    )
    add_slide_block(
        doc,
        11,
        "Ablation Nested 5-Fold Stacking & Kiểm định Thống kê McNemar",
        "Chương 5 — Mục 5.2 & 5.3 (Ablation 5 cấu hình & McNemar) + cập nhật sau 2 vòng AL",
        "50 giây",
        "5 cấu hình trên tập web sống (cập nhật 1.780 trang): Chỉ Tầng 1 FP=418, F1=0,4224; Chỉ Tầng 2 F1=0,5486; Trung bình 50/50 F1=0,6050; Stacking dẫn đầu Acc 93,82%, Prec 71,51%, Rec 68,45%, F1 0,6995, AUC 0,9219, ECE 0,0495, FP giảm từ 418 → 51. McNemar: p = 1,42×10⁻⁶⁰, 1,76×10⁻⁷, 4,22×10⁻¹⁰.",
        [
            "“Slide 11 chứng minh bằng định lượng lý do phải ghép Stacking chứ không dùng riêng lẻ hay lấy trung bình cộng. Nếu chỉ dùng Tầng 1 trên tập web sống thì báo nhầm rất nhiều (FP = 418, F1 chỉ 0,4224). Dùng riêng Tầng 2 đạt F1 = 0,5486, lấy trung bình 50/50 lên 0,6050.”",
            "“Khi kết hợp qua Stacking Meta-Learner, Accuracy đạt 93,82%, F1 đạt 0,6995, ROC-AUC 0,9219, ECE giảm sâu còn 0,0495 và số ca báo nhầm giảm hơn 8 lần từ 418 xuống còn 51 (so với mốc nền 1.762 trang trong báo cáo đạt F1 0,7052, bản cập nhật 1.780 trang giúp Recall tăng từ 66,67% lên 68,45%). Kiểm định McNemar ở Bảng B đều cho p-value nhỏ hơn 10⁻⁶, khẳng định sự vượt trội này có ý nghĩa thống kê rất mạnh.”",
        ],
        "“Vậy với những trang phishing dựng form bằng JavaScript trễ hoặc chép y hệt giao diện ngân hàng, Tầng 3 và vòng lặp học tiếp giải quyết thế nào? Xin mời bạn Nguyễn Thị Thanh Huyền.”",
    )

    # MEMBER 4: NGUYỄN THỊ THANH HUYỀN
    add_member_banner(
        doc,
        "PHẦN 4 — NGUYỄN THỊ THANH HUYỀN (24NS026)",
        "SLIDES 12 – 13",
        "~2,0 phút",
        "Chương 3 (3.4), Chương 5 (5.4 – 5.5) & Thực nghiệm Active Learning",
    )
    add_slide_block(
        doc,
        12,
        "Tầng 3 Có điều kiện (Chromium + 14 Logo + MiniLM ONNX) & Benchmark 24 Ca",
        "Chương 3 — Mục 3.4 (Tầng 3) & Chương 5 — Mục 5.5 (Benchmark 24 kịch bản)",
        "60 giây",
        "100% chạy CPU cục bộ (0 API Key): Chromium ngoại tuyến chống JS Prototype Pollution (+700ms), 14 chữ ký ảnh thương hiệu VN & quốc tế, MiniLM ONNX INT8. Benchmark 24 ca: Static Rec 83,33% (FN=2, F1 0,7407) → Auto 3 tầng Rec 100% (FN=0, F1 0,8276), trigger 70,8%, độ trễ 1.637,6 ms.",
        [
            "“Ở Slide 12 là tầng phòng thủ sâu nhất của hệ thống, hoạt động 100% cục bộ trên CPU mà không phụ thuộc bất kỳ API Key bên ngoài nào. Khi có nghi vấn, Tầng 3 kích hoạt 3 bộ máy song song: trình duyệt Chromium chạy trong sandbox ngoại tuyến (chống JS Prototype Pollution, đợi 700ms) để lộ ra các ô mật khẩu dựng trễ; bộ đối chiếu chữ ký ảnh nhị phân với 14 thương hiệu lớn Việt Nam và quốc tế để bắt lỗi giả mạo logo; và mô hình MiniLM ONNX INT8 đọc hiểu câu chữ thúc ép tiếng Việt và tiếng Anh.”",
            "“Trên bộ 24 kịch bản đánh giá định lượng (12 sạch, 12 phishing có né tránh JS), chế độ 2 tầng tĩnh chỉ đạt Recall 83,33% và bỏ lọt 2 ca; khi bật chế độ Tự động 3 tầng, Recall đạt tuyệt đối 100% (không lọt ca nào), F1 tăng từ 0,7407 lên 0,8276, trong khi chỉ phải kích hoạt Tầng 3 ở 70,8% số ca với độ trễ trung bình khoảng 1,64 giây.”",
        ],
    )
    add_slide_block(
        doc,
        13,
        "Kiểm chứng Ngoài đời (Live OOD 88 URL) & Vòng lặp Active Learning",
        "Chương 5 — Mục 5.4 (Live OOD 88 URL) & Mục 5.6 (2 vòng Active Learning, Bảng 5.8, Hình 5.4)",
        "60 giây",
        "Live OOD 88 URL (44 sạch VN/quốc tế + 44 OpenPhish, 0% trùng): Acc 80,68% → 86,36%, Prec 97,06%, F1 0,7901 → 0,8462, AUC 0,9783, Brier 0,1407 → 0,0686, FP: 5 → 1 (giảm 80%). Active Learning 2 vòng (1.762 → 1.780 trang): cứu fakinthefunk.net (0,7%→86,6%), log1n-shipmoney.com (13,7%→86,3%), collablad.online (31,8%→92,6%).",
        [
            "“Slide 13 trình bày hai bằng chứng thực chiến mạnh nhất. Bảng A là kiểm chứng Live OOD trên 88 URL đang sống hoàn toàn mới (44 trang thật Việt Nam/quốc tế và 44 link OpenPhish mới tinh, 0% trùng kho huấn luyện): kết hợp đa tầng kéo Accuracy từ 80,68% lên 86,36%, Precision đạt 97,06%, ROC-AUC đạt 0,9783 và đặc biệt giảm 80% báo nhầm (từ 5 ca xuống chỉ còn 1 ca).”",
            "“Bảng B cho thấy sức mạnh của vòng lặp học tiếp Active Learning: trong quá trình quét thực tế, một số trang phishing dùng HTTPS hợp lệ và HTML dài như fakinthefunk.net hay log1n-shipmoney.com ban đầu bị đánh thấp (0,7% và 13,7%). Sau khi nhóm đưa vào hàng đợi kiểm duyệt và tái huấn luyện 2 vòng (nâng kho web sống từ 1.762 lên 1.780 trang), toàn bộ các ca này đều bật lên mức nguy cơ cao 86–99%.”",
        ],
        "“Về phần bảo mật triển khai, giao diện sản phẩm, kết luận và chạy demo trực tiếp, em xin mời bạn Phạm Anh Tú trình bày.”",
    )

    # MEMBER 5: PHẠM ANH TÚ
    add_member_banner(
        doc,
        "PHẦN 5 — PHẠM ANH TÚ (24NS067)",
        "SLIDES 14 – 16 + DEMO TRỰC TIẾP",
        "~2,5 phút nói + 2 phút demo",
        "Chương 2 (2.5), Chương 3 (3.5), Chương 5 (5.6), Kết luận & Phụ lục",
    )
    add_slide_block(
        doc,
        14,
        "Phòng thủ An ninh Đa lớp, XAI Cục bộ & Ứng dụng Web Dark Mode",
        "Chương 2 (2.5, Bảng 2.3), Chương 3 (3.5.1–3.5.2, Hình 3.5), Chương 5 (5.7, Bảng 5.9) & Phụ lục B, D, E",
        "50 giây",
        "Giao diện Dark Mode tối giản 1 ô nhập tự động 3 tầng + 5 tab đối chứng; XAI cục bộ (đỏ/xanh); 3/3 SHA-256 model_manifest.json; 59/59 Unit Tests PASS; chống CSV Injection; Docker non-root appuser.",
        [
            "“Slide 14 giới thiệu sản phẩm web hoàn chỉnh xây dựng trên Streamlit theo phong cách SOC Dark Mode. Nhóm tối giản trải nghiệm người dùng xuống đúng 1 ô nhập URL và 1 nút quét tự động 3 tầng, ẩn phần thông số kỹ thuật vào hộp mở rộng kèm biểu đồ giải thích cục bộ XAI để người dùng biết chính xác yếu tố nào đẩy điểm rủi ro tăng (cột đỏ) hay kéo an toàn (cột xanh).”",
            "“Về độ tin cậy kỹ thuật, toàn bộ 3/3 tệp mô hình đều được kiểm tra chữ ký toàn vẹn SHA-256 trước khi nạp để chống giả mạo file pickle; bộ kiểm thử tự động đạt 59/59 bài PASS (tăng thêm bài test IDN so với 58 bài ở bản báo cáo); vòng phản hồi chống CSV Injection và hệ thống đã đóng gói Docker chạy dưới tài khoản không đặc quyền appuser.”",
        ],
    )
    add_slide_block(
        doc,
        15,
        "Tổng kết Thành tựu, Hạn chế Khách quan và Hướng Mở rộng",
        "Kết luận và Hướng phát triển (Mục 1, 2, 3)",
        "50 giây",
        "3 Thành tựu (chống rò rỉ eTLD+1, 3 tầng có điều kiện + McNemar p<10⁻⁶, thực chiến Live OOD + AL). 3 Hạn chế (di sản Joomla cũ, mẫu phishing sống ngắn, trang chặn bot 403 / phishing đa bước). 3 Hướng phát triển (AL >500 miền sống, pHash/MobileNet ONNX, FastAPI + Chrome Extension).",
        [
            "“Tóm lại ở Slide 15, nhóm đã hoàn thành hệ thống phát hiện URL độc hại 3 tầng có điều kiện với quy trình kiểm toán chống rò rỉ eTLD+1 nghiêm ngặt, chứng minh thống kê rõ ràng và triển khai thành ứng dụng hoàn chỉnh.”",
            "“Nhóm cũng nhìn nhận thẳng thắn 3 hạn chế khách quan: kho lịch sử Kaggle vẫn còn di sản web Joomla cũ; vòng đời trang phishing sống rất ngắn nên mẫu HTML thật mới đạt 187 trang độc hại; và các trang đặt sau tường lửa chống bot 403 hoặc chia form OTP sang bước 2 vẫn phải hạ về trạng thái Cần kiểm tra thêm. Hướng phát triển tiếp theo của nhóm là mở rộng Active Learning lên trên 500 miền sống, nâng cấp nhận diện logo sang pHash/MobileNet ONNX và tách API FastAPI tích hợp thành tiện ích trình duyệt.”",
        ],
    )
    add_slide_block(
        doc,
        16,
        "Cảm ơn & Dẫn vào Kịch bản Demo 4 tình huống trực tiếp",
        "Phụ lục A & C (Mã nguồn GitHub & Hướng dẫn chạy)",
        "20 giây",
        "Kho GitHub công khai; 4 tình huống Demo trực tiếp trên giao diện Dark Mode.",
        [
            "“Phần thuyết trình của nhóm xin tạm dừng tại đây. Em xin chân thành cảm ơn thầy và các bạn đã lắng nghe. Sau đây em xin phép chuyển sang màn hình ứng dụng Web Streamlit để demo trực tiếp 4 tình huống tiêu biểu trong khoảng 2 phút, sau đó nhóm rất mong nhận được góp ý và câu hỏi phản biện từ thầy ạ.”"
        ],
    )

    # PART III: DEMO SCRIPT
    add_section_header(doc, "III. KỊCH BẢN CHẠY DEMO TRỰC TIẾP TRÊN WEB (2 PHÚT – 4 CA)")

    add_callout(
        doc,
        "CHUẨN BỊ TRƯỚC GIỜ LÊN BẢNG (PHẠM ANH TÚ PHỤ TRÁCH)",
        [
            "1. Mở PowerShell chạy sẵn lệnh 1 dòng:  cd C:\\Users\\Lenovo\\Downloads\\do_an_hoc_may-main\\do_an_hoc_may-main; .\\.venv\\Scripts\\streamlit.exe run app.py",
            "2. Mở sẵn Notepad lưu 4 URL bên dưới để copy-paste nhanh trong 2 giây (không gõ tay tránh nhầm ký tự Hy Lạp).",
            "3. Kiểm tra Wi-Fi/4G ổn định trước khi lên trình bày.",
        ],
        fill_hex="ECFDF5",
        border_hex="0F766E",
    )

    dtbl = doc.add_table(rows=5, cols=4)
    dtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(dtbl)
    dheaders = ["Ca Demo", "URL copy-paste chuẩn Slide 16", "Kết quả hiển thị kỳ vọng", "Lời bình luận ngắn (15–20s)"]
    drows = [
        (
            "1. Chính chủ an toàn",
            "https://www.vietcombank.com.vn",
            "Mức AN TOÀN (Xanh), 0 báo nhầm, không cần bật Tầng 3.",
            "“Với trang ngân hàng chính chủ, Tầng 1 và Tầng 2 xác nhận an toàn ngay lập tức, hệ thống tự động bỏ qua Tầng 3 để tối ưu tốc độ.”",
        ),
        (
            "2. Nhái ký tự Hy Lạp (IDN)",
            "https://vietcοmbank.com.vn\n(hoặc https://gοοgle.com)",
            "NGUY CƠ CAO (98,1% / 85,9%). Mở hộp XAI xem thanh đỏ đẩy điểm.",
            "“Mắt thường nhìn y hệt thật vì chữ 'o' là ký tự Hy Lạp. Hệ thống giải mã IDN/Punycode bắt gọn ngay và biểu đồ XAI giải thích rõ nguyên nhân.”",
        ),
        (
            "3. Phishing sống đủ 3 tầng",
            "https://aryan-agrawal88.github.io/Netflix-startingpage-clone",
            "NGUY CƠ CAO 100%, chạy đủ Tầng 1 → Tầng 2 → Tầng 3 (Chromium + MiniLM).",
            "“Trang này dùng HTTPS hợp lệ của github.io. Tầng 3 tự động kích hoạt, dựng trang trong Chromium ngoại tuyến và MiniLM phát hiện ngữ nghĩa giả mạo Netflix 100%.”",
        ),
        (
            "4. Chặn SSRF nội bộ",
            "http://169.254.169.254/latest/meta-data/",
            "Tầng 2 chặn kết nối ngay lập tức, báo cảnh báo bảo mật SSRF.",
            "“Nếu kẻ xấu dán IP metadata đám mây để dò mạng nội bộ máy chủ, lớp phòng thủ SSRF chặn đứng ngay trước khi mở socket.”",
        ),
    ]
    dwidths = [Cm(2.7), Cm(5.0), Cm(4.1), Cm(5.2)]
    for j, h in enumerate(dheaders):
        cell = dtbl.cell(0, j)
        cell.width = dwidths[j]
        set_cell_bg(cell, "0F294A")
        set_cell_margins(cell, 75, 75, 85, 85)
        p = cell.paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.2)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for i, rd in enumerate(drows, start=1):
        bg = "F8FAFC" if i % 2 == 0 else "FFFFFF"
        for j, v in enumerate(rd):
            cell = dtbl.cell(i, j)
            cell.width = dwidths[j]
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 75, 75, 85, 85)
            p = cell.paragraphs[0]
            r = p.add_run(v)
            r.bold = j == 0
            r.font.size = Pt(9.0)
            r.font.color.rgb = NAVY if j == 0 else SLATE

    # PART IV: 14 TOUGH Q&A
    add_section_header(doc, "IV. NGÂN HÀNG 14 CÂU HỎI VẤN ĐÁP KHÓ NHẤT & ĐÁP ÁN CHUẨN")

    qa_list = [
        (
            "Kiến trúc",
            "Tại sao không dùng 1 mô hình duy nhất cho gọn mà phải chia thành 3 tầng?",
            "Vì tốc độ, độ chính xác và khả năng chống né tránh mâu thuẫn nhau. Nếu chỉ phân tích chuỗi URL (1 tầng) thì bị qua mặt khi kẻ xấu thuê github.io/vercel.app. Ngược lại, mở trình duyệt Chromium cho mọi URL thì mất ~1,6s/link và tốn RAM. Kiến trúc 3 tầng có điều kiện giúp 90% ca rõ ràng giải quyết gọn ở Tầng 1–2, chỉ kích hoạt Tầng 3 ở ca mập mờ nên vừa nhanh vừa nâng Recall ca khó từ 83,33% lên 100%.",
            "Slide 4 & Slide 12; Báo cáo Mục 2.1 & 5.5",
        ),
        (
            "Dữ liệu",
            "Rò rỉ 59,57% host là gì và chia theo eTLD+1 giải quyết thế nào?",
            "Trong tập Kaggle gốc có nhiều URL con cùng chung 1 tên miền. Nếu chia ngẫu nhiên (Random Split), có tới 59,57% host ở tập Test đã xuất hiện trong tập Train, khiến mô hình học thuộc tên miền và tạo ra F1 cao ảo thêm 0,034–0,046 điểm. Nhóm dùng tldextract gom mọi subdomain về miền gốc eTLD+1 rồi chia bằng GroupKFold, đảm bảo 0% miền gốc trùng lặp giữa Train và Test.",
            "Slide 3 & Slide 7; Báo cáo Mục 2.4 & 4.2",
        ),
        (
            "Dữ liệu",
            "Vì sao Mục 5.3 ghi mốc nền 1.762 trang (F1 0,7052) còn Mục 5.6 và Slide 11 ghi 1.780 trang (F1 0,6995)?",
            "Mốc 1.762 trang ở Mục 5.3 là tập nền sau cắt trần wcomhost.com. Ở Mục 5.6 (và Slide 11, 13), nhóm chạy thực tế thêm 2 vòng Active Learning trên 136 URL mới, nạp thêm 18 trang sống khó (phishing HTTPS giàu HTML và web sạch VN) nâng lên 1.780 trang. Nhờ vậy Recall Stacking tăng từ 66,67% lên 68,45% (tăng từ 116 lên 128 ca bắt đúng) và kéo 9 trang phishing sống giàu script từng bị yếu/lọt lên mức nguy cơ cao 79,5%–99,1%.",
            "Slide 11 & Slide 13; Báo cáo Mục 5.3 & Mục 5.6 (Bảng 5.8, Hình 5.4)",
        ),
        (
            "Thuật toán #2",
            "Giải thích TF-IDF (3–5 gram) kết hợp Truncated SVD và vì sao dùng Truncated SVD chứ không dùng PCA?",
            "23 đặc trưng Lexical chỉ đo hình dáng URL chứ không đọc được mảnh từ giả mạo. Nhóm cắt URL (đã bỏ http/https) thành các mảnh 3–5 ký tự (char_wb) để dù kẻ xấu đổi 1 ký tự như paypa1 thì các mảnh pay/ayp/ypa vẫn khớp, dùng log (sublinear) chống nhồi chữ lặp và IDF phạt mảnh quá phổ biến như .com → tạo ma trận thưa 10.000 cột (>98% là số 0). Nhóm dùng Truncated SVD (k=150) chiếu trực tiếp ma trận thưa xuống 150 chiều đặc thay vì PCA vì PCA phải trừ trung bình (centering) làm mất tính thưa và gây tràn RAM ngay lập tức.",
            "Slide 5 & Slide 6; Báo cáo Mục 1.3 & 3.1",
        ),
        (
            "Thuật toán #3",
            "Tại sao chọn HistGradientBoosting thay vì Random Forest, Logistic Regression hay Deep Learning?",
            "Qua đối chứng 5-Fold theo miền gốc (0% rò rỉ), HistGradientBoosting dẫn đầu toàn diện với F1 = 0,8665 ± 0,0058 và ROC-AUC = 0,9548 ± 0,0029, vượt Random Forest (0,8470), Logistic Regression (0,8250) và Decision Tree (0,7772). Ngoài tốc độ cao nhờ gom 255 thùng histogram, HGB còn hỗ trợ tham số monotonic_cst (ràng buộc đơn điệu) giúp chống học ngược chiều ở Tầng 2 và dễ giải thích cục bộ XAI hơn mạng nơ-ron sâu trên CPU phổ thông.",
            "Slide 7 & Slide 10; Báo cáo Mục 1.5 & 4.2",
        ),
        (
            "Toán học",
            "Ý nghĩa của đạo hàm g_i, h_i và tham số λ trong công thức lá tối ưu w_j* của HGB là gì?",
            "Với hàm mất mát Log-Loss, g_i = p_i − y_i là sai số hiện tại của mẫu i (đạo hàm bậc 1), còn h_i = p_i(1 − p_i) là độ bất định/độ cong (đạo hàm bậc 2). Giá trị lá w_j* = −(Σ g_i) / (Σ h_i + λ) giúp cây bước ngược chiều sai số để giảm lỗi nhanh nhất. Tham số phạt L2 λ ở mẫu số giúp ổn định phép chia khi lá có ít mẫu, từ đó chống quá khớp.",
            "Slide 5; Báo cáo Mục 1.5",
        ),
        (
            "Độ bền",
            "Tại sao đảo http ↔ https lại ra ΔF1 = 0,0000 tuyệt đối? Có bị lỗi tính toán không?",
            "Không phải lỗi mà là thiết kế bất biến chủ đích (invariant by construction). Phishing hiện nay dùng chứng chỉ HTTPS miễn phí rất phổ biến; nếu giữ đặc trưng has_https thì mô hình sẽ học vẹt 'có https = an toàn'. Nhóm tước bỏ hoàn toàn tiền tố http:// và https:// ngay trước khi trích 23 đặc trưng Lexical và TF-IDF ở Tầng 1 nên hai URL chỉ khác giao thức tạo ra vector giống nhau 100% → ΔF1 = 0,0000. Việc kiểm tra chứng chỉ SSL thật (tuổi, nhà phát hành, hợp lệ) được giao cho Tầng 2.",
            "Slide 9; Báo cáo Mục 3.1 & 4.6",
        ),
        (
            "IDN Homograph",
            "Kẻ xấu thay chữ Latin bằng chữ Hy Lạp/Cyrillic (ví dụ gοοgle.com) thì hệ thống phát hiện thế nào?",
            "Trình duyệt và DNS mã hóa tên miền quốc tế sang dạng Punycode bắt đầu bằng xn-- (ví dụ xn--ggle-0nda.com). Nhóm đã bổ sung hàm giải mã IDNA/Punycode và bảng quy đổi ký tự đồng dạng Hy Lạp/Cyrillic về Latin chuẩn trong src/features.py. Khi phát hiện tên miền có ký tự ngoại lai cố tình giả giống thương hiệu gốc, lớp URLDetector tự động đẩy điểm rủi ro lên ≥80% (gοοgle.com: 85,9%, vietcοmbank.com.vn: 98,1%).",
            "Slide 9; src/features.py & tests/test_security_and_fixes.py",
        ),
        (
            "Tầng 2 & Stacking",
            "Tại sao F1 Tầng 2 đứng riêng chỉ 0,5486 nhưng khi gộp Meta-Stacking lại vọt lên 0,6995?",
            "Vì Tầng 2 chỉ nhìn nội dung HTML/SSL mà không biết tên miền, nên một trang đăng nhập ngân hàng thật cũng có ô mật khẩu giống trang giả → đứng riêng dễ báo nhầm. Khi Stacking kết hợp ngữ cảnh tên miền Tầng 1 (48,3%) với bằng chứng nội dung Tầng 2 (42,6% + 9,0% luật), mô hình phân biệt được 'form đăng nhập trên miền chính chủ' với 'form trên miền lạ', kéo báo nhầm giảm từ 418 xuống 51 ca. Kiểm định McNemar cho p < 10⁻⁶ chứng minh cải thiện có ý nghĩa thống kê.",
            "Slide 10 & Slide 11; Báo cáo Mục 3.3 & 5.3",
        ),
        (
            "Tầng 3 & AI",
            "Hệ thống có dùng API Key ChatGPT/Gemini không? MiniLM chạy bằng phần cứng gì?",
            "Hoàn toàn không dùng API Key hay dịch vụ đám mây bên thứ ba. 100% mô hình chạy cục bộ trên CPU: Tầng 1–2 dùng Scikit-learn (.joblib), còn mô hình ngữ nghĩa Tầng 3 là paraphrase-multilingual-MiniLM-L12-v2 đã lượng tử hóa sang định dạng ONNX INT8 lưu trực tiếp trong máy nên tốc độ rất nhanh và không tốn chi phí gọi API.",
            "Slide 12; Báo cáo Mục 1.7 & 3.4",
        ),
        (
            "Tấn công né tránh",
            "Nếu trang giả mạo có HTTPS hợp lệ, chép y hệt logo và viết lời văn lịch sự thì bắt sao?",
            "Hệ thống kiểm tra đa tầng không dựa vào 1 dấu hiệu đơn lẻ: nếu tên miền nhái chữ/IDN thì Tầng 1 đã chặn ≥80%; nếu tên miền lạ hoàn toàn nhưng có logo khớp 1 trong 14 thương hiệu tham chiếu (như Vietcombank, Facebook, Netflix...) mà không nằm trên miền chính chủ, Tầng 3 lập tức phát hiện bất đồng thương hiệu – tên miền (Brand-Domain Mismatch) bất kể trang có HTTPS hay lời văn lịch sự. Nhóm cũng nêu rõ nếu gặp thương hiệu nhỏ ngoài danh sách 14 mẫu là một hạn chế cần mở rộng sang pHash/MobileNet.",
            "Slide 12 & Slide 15; Báo cáo Mục 3.4 & Kết luận",
        ),
        (
            "Bảo mật SSRF",
            "Tầng 2 tự tải HTML từ link người dùng nhập, làm sao chống tấn công SSRF và DNS Rebinding?",
            "Nhóm chặn ở 3 lớp: (1) Phân giải DNS trước khi kết nối và cấm toàn bộ dải IP nội bộ/loopback/link-local/metadata cả IPv4 (127.0.0.0/8, 10.0.0.0/8, 169.254.169.254) và IPv6 (::1, fc00::/7); (2) Ghim trực tiếp địa chỉ IP đã kiểm duyệt vào kết nối (không phân giải DNS lần 2) để vô hiệu hóa DNS Rebinding; (3) Kiểm tra lại ở mỗi bước Redirect và cắt luồng đọc ở 512 KB để chống Zip Bomb.",
            "Slide 10 & Slide 14; Báo cáo Mục 2.5 & 3.2.1",
        ),
        (
            "Active Learning",
            "Nút gắn nhãn Độc hại/An toàn trên web có sợ kẻ xấu spam nhãn giả để đầu độc dữ liệu không?",
            "Nhóm áp dụng cơ chế hàng đợi kiểm duyệt (Human-in-the-loop) chứ không cho tự động train trực tiếp. Phản hồi người dùng chỉ ghi vào hàng đợi data/feedback_urls.csv (có lọc chống CSV Injection). Quản trị viên phải kiểm chứng nguồn sống rồi mới gộp vào tập train, tái huấn luyện và cập nhật lại chữ ký toàn vẹn SHA-256 trong model_manifest.json.",
            "Slide 13 & Slide 14; Báo cáo Mục 3.5 & 5.6",
        ),
        (
            "Hạn chế",
            "Hạn chế lớn nhất của đồ án hiện tại là gì và nếu có thêm thời gian nhóm sẽ cải thiện gì trước tiên?",
            "3 hạn chế khách quan lớn nhất là: (1) Trang đặt sau Cloudflare/CAPTCHA trả về HTTP 403 làm Tầng 2 không tải được HTML nên phải giữ trạng thái Cần kiểm tra thêm; (2) Phishing đa bước giấu ô nhập mật khẩu/OTP sang bước sau cú click đầu tiên; (3) Tập web sống độc hại mới có 187 trang và thư viện logo mới có 14 thương hiệu. Ưu tiên hàng đầu là chạy Active Learning mở rộng lên >500 miền sống, nâng cấp nhận diện ảnh sang pHash/MobileNet ONNX và đóng gói API FastAPI tích hợp Chrome Extension.",
            "Slide 15; Báo cáo Phần Kết luận (Mục 2 & 3)",
        ),
    ]
    for idx, (cat, q, a, ref) in enumerate(qa_list, start=1):
        add_qa_item(doc, idx, cat, q, a, ref)

    # PART V: CHECKLIST
    add_section_header(doc, "V. CHECKLIST ÔN TẬP 30 PHÚT TRƯỚC GIỜ BẢO VỆ")
    add_callout(
        doc,
        "LỘ TRÌNH CHẠY NHÁP NHANH CHO CẢ 5 THÀNH VIÊN",
        [
            "• 10 phút đầu (Ôn cá nhân): Mỗi bạn thuộc khung số liệu chốt của 2–4 slide mình phụ trách và đọc kỹ phần Lưu ý đối chiếu 1.762 vs 1.780.",
            "• 10 phút giữa (Chạy nháp nối dây 1 lượt): Bấm giờ từ Slide 1 → Slide 16 theo đúng thứ tự: Tình → Toàn → Văn Anh → Huyền → Tú (mục tiêu gọn trong 10–11 phút, không đọc slide từng chữ).",
            "• 10 phút cuối (Hỏi xoáy chéo & test Demo): Tự hỏi nhau 6 câu dễ dính nhất (Câu 1, 2, 4, 7, 10, 12) và để Tú bấm chạy thử đủ 4 link Demo trên máy trình chiếu thật.",
        ],
        fill_hex="EFF6FF",
        border_hex="1D4ED8",
    )

    doc.save(str(OUT_MAIN))
    OUT_DOCS.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(OUT_MAIN), str(OUT_DOCS))
    print(f"SAVED: {OUT_MAIN} ({OUT_MAIN.stat().st_size:,} bytes)")
    print(f"COPIED: {OUT_DOCS}")


if __name__ == "__main__":
    build()
