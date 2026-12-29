# -*- coding: utf-8 -*-
"""Create standalone study cheat-sheet Word document:
Bang_Tu_viet_tat_Thuat_toan_va_Bao_mat_24NS.docx
"""

import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(r"C:\Users\Lenovo\Downloads\do_an_hoc_may-main")
OUT_MAIN = ROOT / "Bang_Tu_viet_tat_Thuat_toan_va_Bao_mat_24NS.docx"
OUT_DOCS = ROOT / "do_an_hoc_may-main" / "docs" / "Bang_Tu_viet_tat_Thuat_toan_va_Bao_mat_24NS.docx"

NAVY = RGBColor(0x0F, 0x29, 0x4A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)


def set_cell_bg(cell, hex_color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>'))


def set_cell_margins(cell, top=75, bottom=75, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table):
    tblPr = table._tbl.tblPr
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="8" w:space="0" w:color="0F294A"/>'
            f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="0F294A"/>'
            f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
            f'<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            f"</w:tblBorders>"
        )
    )


def add_section_header(doc: Document, title: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pPr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="4" w:color="1D4ED8"/></w:pBdr>'
        )
    )
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(12.5)
    r.font.color.rgb = NAVY


def add_styled_table(doc: Document, headers: list[str], rows: list[list[str]], widths_cm: list[float], bold_cols=(0,)):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    # Repeat header row across pages
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))

    for j, h in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.width = Cm(widths_cm[j])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_bg(cell, "0F294A")
        set_cell_margins(cell, 80, 80, 95, 95)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j == 0 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.8)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, rdata in enumerate(rows):
        # Prevent row splitting across pages
        row_trPr = tbl.rows[i + 1]._tr.get_or_add_trPr()
        row_trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(rdata):
            cell = tbl.cell(i + 1, j)
            cell.width = Cm(widths_cm[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 68, 68, 95, 95)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val)
            r.bold = j in bold_cols
            r.font.size = Pt(9.5)
            r.font.color.rgb = NAVY if j in bold_cols else SLATE

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def build():
    doc = Document()
    for s in doc.sections:
        s.top_margin = Cm(1.7)
        s.bottom_margin = Cm(1.7)
        s.left_margin = Cm(1.8)
        s.right_margin = Cm(1.8)

    doc.styles["Normal"].font.name = "Segoe UI"
    doc.styles["Normal"].font.size = Pt(10)

    p0 = doc.add_paragraph()
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p0.paragraph_format.space_after = Pt(2)
    r0 = p0.add_run("TRƯỜNG ĐẠI HỌC CNTT & TT VIỆT – HÀN (VKU) · LỚP 24NS · ĐỒ ÁN HỌC MÁY")
    r0.bold = True
    r0.font.size = Pt(9.2)
    r0.font.color.rgb = MUTED

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_before = Pt(3)
    p1.paragraph_format.space_after = Pt(3)
    r1 = p1.add_run("BẢNG TRA CỨU TỪ VIẾT TẮT, THUẬT TOÁN & CƠ CHẾ BẢO MẬT")
    r1.bold = True
    r1.font.size = Pt(15.5)
    r1.font.color.rgb = NAVY

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_after = Pt(8)
    r2 = p2.add_run(
        "Hệ thống Phát hiện URL Độc hại và Giả mạo 3 Tầng Có điều kiện (web-evidence-v4)\n"
        "Tài liệu ôn nhanh trước giờ thuyết trình & vấn đáp · GVHD: ThS. Nguyễn Đỗ Công Pháp"
    )
    r2.font.size = Pt(9.8)
    r2.font.color.rgb = SLATE

    # BẢNG 1: TỪ VIẾT TẮT
    add_section_header(doc, "I. BẢNG CÁC TỪ VIẾT TẮT QUAN TRỌNG TRONG ĐỒ ÁN")
    abbr_rows = [
        ["URL", "Uniform Resource Locator", "Địa chỉ đường dẫn trang web (đầu vào chính của hệ thống)."],
        ["DNS", "Domain Name System", "Hệ thống phân giải tên miền thành địa chỉ IP (kiểm tra sống/chết & chặn SSRF)."],
        ["TLS / SSL", "Transport Layer Security / Secure Sockets Layer", "Giao thức mã hóa HTTPS; Tầng 2 kiểm tra tuổi chứng chỉ và nhà phát hành qua certifi."],
        ["DOM", "Document Object Model", "Cây cấu trúc mã nguồn HTML của trang web (đếm form, ô mật khẩu, script, liên kết)."],
        ["PSL", "Public Suffix List", "Danh sách hậu tố tên miền công cộng (phân biệt đúng .com.vn, .co.uk, .github.io)."],
        ["eTLD+1", "Effective Top-Level Domain + 1", "Miền gốc đăng ký (VD: vietcombank.com.vn); khóa nhóm chia tập bảo đảm 0% rò rỉ."],
        ["IDN", "Internationalized Domain Name", "Tên miền chứa ký tự ngoài ASCII (Hy Lạp, Cyrillic, tiếng Việt), mã hóa DNS thành xn--."],
        ["DGA", "Domain Generation Algorithm", "Thuật toán sinh tên miền ngẫu nhiên của mã độc (phát hiện qua Entropy Shannon)."],
        ["TF-IDF", "Term Frequency – Inverse Document Frequency", "Chấm điểm mức độ đặc trưng của các mảnh ký tự 3–5 gram trong chuỗi URL."],
        ["SVD / LSA", "Singular Value Decomposition / Latent Semantic Analysis", "Nén ma trận thưa 10.000 cột TF-IDF xuống 150 trục ngữ cảnh đặc (không tràn RAM như PCA)."],
        ["HGB", "HistGradientBoosting", "Thuật toán tăng cường độ dốc trên 255 thùng histogram (mô hình chủ lực Tầng 1 & Tầng 2)."],
        ["LR / DT / RF", "Logistic Regression / Decision Tree / Random Forest", "3 thuật toán đối chứng với HGB trong thực nghiệm kiểm định chéo 5-Fold CV."],
        ["CV / OOF", "Cross-Validation / Out-Of-Fold", "Kiểm định chéo 5 lần / dự đoán ngoài tập huấn luyện (tránh rò rỉ tầng cho Meta-Stacking)."],
        ["OOD", "Out-Of-Distribution", "Dữ liệu thực tế ngoài phân phối huấn luyện (tập Live OOD 88 URL sống mới tinh)."],
        ["TP / TN / FP / FN", "True/False Positive & Negative", "Đúng độc hại / Đúng an toàn / Báo nhầm (FP) / Bỏ lọt phishing (FN)."],
        ["ROC-AUC", "Receiver Operating Characteristic – Area Under Curve", "Diện tích dưới đường cong ROC, đo năng lực phân tách sạch/độc trên mọi ngưỡng."],
        ["ECE", "Expected Calibration Error", "Sai số hiệu chuẩn xác suất (càng nhỏ, con số % hiển thị càng phản ánh đúng rủi ro thật)."],
        ["XAI", "Explainable Artificial Intelligence", "AI giải thích được (biểu đồ cột đỏ/xanh chỉ rõ yếu tố kéo điểm tăng hay giảm)."],
        ["ONNX INT8", "Open Neural Network Exchange (8-bit Integer)", "Định dạng lượng tử hóa số nguyên 8-bit giúp MiniLM chạy nhanh cục bộ trên CPU."],
        ["SSRF", "Server-Side Request Forgery", "Lỗ hổng lừa máy chủ quét kết nối vào IP mạng nội bộ (127.0.0.1, 169.254.169.254)."],
        ["SHA-256", "Secure Hash Algorithm 256-bit", "Mã băm kiểm tra toàn vẹn 3/3 tệp mô hình .joblib trước khi nạp, chống tráo mã độc."],
        ["SOC", "Security Operations Center", "Trung tâm giám sát an ninh mạng (phong cách thiết kế giao diện Dark Mode của app.py)."],
        ["AL", "Active Learning", "Học chủ động — vòng lặp gom phản hồi người dùng → kiểm duyệt → tái huấn luyện."],
    ]
    add_styled_table(
        doc,
        ["Viết tắt", "Tiếng Anh đầy đủ", "Nghĩa tiếng Việt & Vai trò trong hệ thống"],
        abbr_rows,
        [2.4, 5.8, 9.2],
        bold_cols=(0,),
    )

    # BẢNG 2: THUẬT TOÁN & MÔ HÌNH
    add_section_header(doc, "II. BẢNG TÊN THUẬT TOÁN, MÔ HÌNH VÀ CHỨC NĂNG TRONG HỆ THỐNG")
    algo_rows = [
        ["Tiền xử lý", "Canonical URL & PSL (tldextract)", "Chuẩn hóa chuỗi URL, loại bỏ 94.742 mẫu xung đột nhãn và tách đúng miền gốc eTLD+1."],
        ["Tầng 1 (URL)", "IDNA/Punycode & Homoglyph Normalization", "Giải mã xn--..., đổi ký tự Hy Lạp/Cyrillic/Leet-speak (0→o, 1→l) về Latin để bắt nhái thương hiệu (≥80%)."],
        ["Tầng 1 (URL)", "Shannon Entropy H(s)", "Đo độ lộn xộn ký tự tên miền và đường dẫn để phát hiện tên miền sinh ngẫu nhiên (DGA)."],
        ["Tầng 1 (URL)", "Sublinear Char N-gram TF-IDF (char_wb, 3–5 gram)", "Cắt URL (đã tước http/https) thành mảnh 3–5 ký tự để bắt từ nhái (paypa1); dùng 1 + ln(tf) chống nhồi chữ lặp."],
        ["Tầng 1 (URL)", "Truncated SVD (k = 150)", "Chiếu trực tiếp ma trận thưa 10.000 cột TF-IDF xuống 150 trục ngữ cảnh đặc (chỉ fit trong tập Train)."],
        ["Tầng 1 (URL)", "StandardScaler + FeatureUnion", "Chuẩn hóa và ghép ngang 23 đặc trưng Lexical + 150 chiều SVD thành vector đầu vào 173 chiều."],
        ["Tầng 1 & 2", "HistGradientBoosting (HGB)", "Dựng cây tăng cường độ dốc trên 255 thùng histogram; dẫn đầu 5-Fold F1 (0,8665), tốc độ 19,4s và hỗ trợ ràng buộc đơn điệu."],
        ["Tầng 1 (URL)", "Dual-HGB Soft Voting", "Lấy trung bình xác suất 2 cấu hình HGB (HGB_tuned + HGB_reg) để giảm phương sai và tăng ổn định."],
        ["Tầng 2 (Web)", "Root-Domain Weighting & GroupKFold", "Cân bằng trọng số theo miền gốc eTLD+1 và cắt trần ≤5 mẫu/miền gốc (xóa 73,5% mẫu rác wcomhost.com)."],
        ["Tầng 2 (Web)", "Monotonic Constraints (monotonic_cst ±1)", "Ép cây HGB Tầng 2 đảm bảo lá trái ≤ lá phải với cờ rủi ro (ô mật khẩu / form gửi ngoài luôn đẩy điểm lên)."],
        ["Tầng 2 (Web)", "MonotoneContent (Logistic L-BFGS-B, θ ≥ 0,35)", "Hồi quy Logistic chặn dưới trọng số dương, kéo điểm ca phishing có form đăng nhập từ 22,6% lên 88,0%."],
        ["Tổng hợp", "Meta-Stacking (Nested OOF Logistic Regression)", "Trộn xác suất Tầng 1 (48,3%), Tầng 2 (42,6%) và điểm luật (9,0%) theo trọng số lớp 1:2; cắt báo nhầm 418 → 51."],
        ["Tầng 3 (Thị giác)", "Binary Visual Signature + XOR/Hamming", "Nén logo về 24×16 bit, bố cục về 32×24 bit; so XOR với 14 thương hiệu (≥90% logo / ≥96% bố cục) để bắt lệch tên miền."],
        ["Tầng 3 (Ngữ nghĩa)", "paraphrase-multilingual-MiniLM-L12-v2 (ONNX INT8)", "Đọc hiểu câu chữ Việt/Anh bằng Mean Pooling + Cosine hai chiều (câu thúc ép vs câu an toàn), chạy 100% cục bộ CPU."],
        ["Đánh giá", "McNemar χ², Brier Score & ECE", "Chứng minh Stacking vượt trội có ý nghĩa thống kê (p < 10⁻⁶) và đo độ trung thực của xác suất dự đoán."],
        ["Học tiếp", "Active Learning (Human-in-the-loop)", "Lưu phản hồi người dùng vào hàng đợi duyệt → quản trị viên xác minh → tái huấn luyện (1.762 → 1.780 trang sống)."],
    ]
    add_styled_table(
        doc,
        ["Tầng / Giai đoạn", "Tên Thuật toán / Mô hình", "Chức năng làm gì?"],
        algo_rows,
        [2.7, 5.5, 9.2],
        bold_cols=(1,),
    )

    # BẢNG 3: BẢO MẬT
    add_section_header(doc, "III. BẢNG CÁC CƠ CHẾ AN NINH & PHÒNG THỦ HỆ THỐNG")
    sec_rows = [
        ["SSRF Filter (IPv4/IPv6)", "Chặn kết nối tới mọi dải IP nội bộ/loopback/metadata (127.0.0.1, 10.x, 169.254.169.254, ::1, fc00::/7) trước khi mở socket và sau mỗi bước redirect."],
        ["IP Pinning", "Ghim cứng địa chỉ IP đã kiểm duyệt vào kết nối thực tế (không phân giải DNS lần 2) để triệt tiêu tấn công DNS Rebinding."],
        ["Streaming Cap 512 KB & certifi", "Cắt dòng đọc HTML tối đa 512 KB để chống Zip Bomb làm tràn RAM; xác thực chứng chỉ SSL chuẩn bằng kho CA certifi."],
        ["Offline Chromium Sandbox", "Chạy trình duyệt Tầng 3 hoàn toàn ngoại tuyến, chặn kết nối bên thứ 3, chống JS Prototype Pollution và đợi +700ms làm lộ form ẩn."],
        ["SHA-256 Model Manifest", "Đối chiếu chữ ký băm SHA-256 của cả 3/3 tệp .joblib trong models/model_manifest.json trước khi nạp để chống tráo mã độc (Pickle Tampering)."],
        ["CSV Sanitization & Docker appuser", "Lọc ký tự công thức (=, +, -, @) chống CSV Injection khi lưu hàng đợi phản hồi; đóng gói Docker chạy bằng tài khoản không đặc quyền appuser."],
    ]
    add_styled_table(
        doc,
        ["Cơ chế Bảo mật", "Chức năng phòng thủ thực tế"],
        sec_rows,
        [4.8, 12.6],
        bold_cols=(0,),
    )

    # BẢNG 4: BẢN ĐỒ MÃ NGUỒN
    add_section_header(doc, "IV. BẢN ĐỒ 7 TỆP MÃ NGUỒN CỐT LÕI (HỎI CHỨC NĂNG NÀO → CHỈ NGAY TỆP ĐÓ)")
    code_rows = [
        ["app.py", "Giao diện Web Streamlit SOC Dark Mode, luồng quét tự động 3 tầng, biểu đồ XAI cục bộ và 5 tab đối chứng."],
        ["src/features.py", "Trích xuất 23 đặc trưng Lexical bất biến http/https, tách PSL eTLD+1, giải mã IDN Punycode & ký tự Hy Lạp/Cyrillic."],
        ["src/evidence_models.py", "Chứa URLDetector (Tầng 1), WebDetector & MonotoneContent đơn điệu (Tầng 2) và bộ Meta-Stacking."],
        ["src/layer2_inspector.py", "Thanh tra mạng an toàn Tầng 2 (chặn SSRF IPv4/IPv6, ghim IP, TLS certifi, cắt 512 KB) và bóc tách 21 đặc trưng HTML."],
        ["src/decision.py", "Điều phối chính sách 4 trạng thái (Rủi ro thấp / Cần kiểm tra thêm / Nguy cơ cao / Chưa xác minh) và điều kiện bật Tầng 3."],
        ["src/layer3.py, src/visual.py, src/render_worker.py", "Tầng 3: chạy Chromium ngoại tuyến, nén chữ ký ảnh 24×16 / 32×24 so XOR với 14 logo và suy luận ngữ nghĩa MiniLM ONNX INT8."],
        ["src/feedback_pipeline.py & tests/test_security_and_fixes.py", "Hàng đợi phản hồi Active Learning chống CSV Injection, kiểm tra toàn vẹn SHA-256 và bộ 59/59 kiểm thử tự động (pytest)."],
    ]
    add_styled_table(
        doc,
        ["Tệp mã nguồn trong repo", "Chức năng chính"],
        code_rows,
        [5.6, 11.8],
        bold_cols=(0,),
    )

    doc.save(str(OUT_MAIN))
    OUT_DOCS.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(OUT_MAIN), str(OUT_DOCS))
    print(f"SAVED: {OUT_MAIN} ({OUT_MAIN.stat().st_size:,} bytes)")
    print(f"COPIED: {OUT_DOCS}")


if __name__ == "__main__":
    build()
