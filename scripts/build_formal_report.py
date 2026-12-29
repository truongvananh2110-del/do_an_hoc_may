"""Build the complete, publication-grade VKU academic Word report (.docx) from live verified outputs.

Preserves the official VKU cover pages, logos, borders, NHẬN XÉT, and LỜI CẢM ƠN from
Bao_cao_Hoc_may_24NS_Mo_dau.docx, then generates all front-matter lists, Introduction,
Chapters 1-5, Conclusion, References, and Appendices directly from verified outputs/clean_eval/.
"""
from __future__ import annotations

from copy import deepcopy
import csv
import json
from pathlib import Path
import re
import shutil
import zipfile
from lxml import etree

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT.parent
TEMPLATE = PARENT / "Bao_cao_Hoc_may_24NS_Mo_dau.docx"
OUT_MAIN = PARENT / "Bao_cao_Do_an_Hoc_may_Hoan_chinh.docx"
OUT_DOCS = ROOT / "docs" / "Bao_cao_Do_an_Hoc_may_Hoan_chinh.docx"

EVAL = ROOT / "outputs/clean_eval"
FIG = ROOT / "docs/report_figures"
MODELS = ROOT / "models"

NAVY = RGBColor(0x1F, 0x4E, 0x79)
DARK = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x47, 0x55, 0x69)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def read_csv(name: str) -> list[dict]:
    with (EVAL / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def f_num(val: float | str, d: int = 4) -> str:
    return f"{float(val):.{d}f}".replace(".", ",")


def f_int(val: int | float | str) -> str:
    return f"{int(round(float(val))):,}".replace(",", ".")


def f_pct(val: float | str, d: int = 2) -> str:
    return f_num(float(val) * 100.0, d) + "%"


def f_pm(text: str) -> str:
    return str(text).replace(".", ",")


def f_sci_vi(val: float) -> str:
    s = f"{float(val):.2e}"
    mant, exp = s.split("e")
    mant_vi = mant.replace(".", ",")
    exp_int = int(exp)
    sup_map = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{mant_vi} × 10{str(exp_int).translate(sup_map)}"


def prune_unused_media(docx_path: Path) -> int:
    """Remove orphaned word/media/* images left over from the original VKU template."""
    rels_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    removed = 0
    tmp_path = docx_path.with_suffix(".clean.docx")
    with zipfile.ZipFile(docx_path, "r") as zin:
        # Collect all r:embed / r:id references across all xml parts
        used_rids: set[str] = set()
        for name in zin.namelist():
            if name.startswith("word/") and name.endswith(".xml"):
                raw = zin.read(name)
                root = etree.fromstring(raw)
                for attr in (f"{{{r_ns}}}embed", f"{{{r_ns}}}id", f"{{{r_ns}}}link"):
                    for el in root.xpath(f".//*[@*[local-name()='{attr.split('}')[-1]}']]"):
                        val = el.get(attr)
                        if val:
                            used_rids.add(val)

        rels_xml = etree.fromstring(zin.read("word/_rels/document.xml.rels"))
        unused_targets: set[str] = set()
        for rel in list(rels_xml):
            target = rel.get("Target", "")
            rid = rel.get("Id", "")
            if target.startswith("media/") and rid not in used_rids:
                unused_targets.add("word/" + target)
                rels_xml.remove(rel)
                removed += 1

        new_rels_bytes = etree.tostring(rels_xml, xml_declaration=True, encoding="UTF-8", standalone="yes")
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename in unused_targets:
                    continue
                if item.filename == "word/_rels/document.xml.rels":
                    zout.writestr(item, new_rels_bytes)
                else:
                    zout.writestr(item, zin.read(item.filename))
    tmp_path.replace(docx_path)
    return removed


def set_run_font(run, name: str = "Times New Roman", size: float = 13.0, bold: bool | None = None,
                 italic: bool | None = None, color: RGBColor | None = None) -> None:
    run.font.name = name
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_page_number_footer(section, fmt: str = "decimal", start: int | None = None) -> None:
    sect_pr = section._sectPr
    pg = sect_pr.find(qn("w:pgNumType"))
    if pg is None:
        pg = OxmlElement("w:pgNumType")
        sect_pr.append(pg)
    pg.set(qn("w:fmt"), fmt)
    if start is not None:
        pg.set(qn("w:start"), str(start))
    elif qn("w:start") in pg.attrib:
        del pg.attrib[qn("w:start")]

    section.footer.is_linked_to_previous = False
    for p in list(section.footer.paragraphs):
        p._element.getparent().remove(p._element)
    fp = section.footer.add_paragraph()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = fp.add_run()
    set_run_font(run, size=11.0, color=MUTED)
    fld_begin = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>')
    instr = parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGE </w:instrText>')
    fld_sep = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>')
    fld_end = parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>')
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def enable_auto_update_fields(doc: Document) -> None:
    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is None:
        upd = OxmlElement("w:updateFields")
        upd.set(qn("w:val"), "true")
        settings.append(upd)


def add_toc_field(doc: Document, instr_text: str, placeholder: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run()
    set_run_font(run, size=12.0, italic=True, color=MUTED)
    run._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))
    run._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> {instr_text} </w:instrText>'))
    run._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))
    r_txt = p.add_run(placeholder)
    set_run_font(r_txt, size=11.5, italic=True, color=MUTED)
    r_end = p.add_run()
    r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


def add_bookmark(paragraph, bm_id: int, bm_name: str) -> None:
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bm_id))
    start.set(qn("w:name"), bm_name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bm_id))
    paragraph._p.insert(0, start)
    paragraph._p.append(end)


def add_dotted_index_line(placeholder, text: str, bm_name: str) -> None:
    p = placeholder.insert_paragraph_before(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.18
    p.paragraph_format.tab_stops.add_tab_stop(Cm(15.8), alignment=2, leader=1)  # RIGHT + DOTS
    r1 = p.add_run(text + "\t")
    set_run_font(r1, size=11.5, color=DARK)
    r_fld = p.add_run()
    set_run_font(r_fld, size=11.5, color=DARK)
    r_fld._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))
    r_fld._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> PAGEREF {bm_name} \\h </w:instrText>'))
    r_fld._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))
    r_val = p.add_run("—")
    set_run_font(r_val, size=11.5, color=DARK)
    r_end = p.add_run()
    r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


class ReportBuilder:
    def __init__(self, doc: Document) -> None:
        self.doc = doc
        self.figures_index: list[tuple[str, str]] = []
        self.tables_index: list[tuple[str, str]] = []
        self._bm_seq = 500
        self._configure_styles()

    def _configure_styles(self) -> None:
        for style_name, size, bold, italic, color, sb, sa in [
            ("Normal", 13.0, False, False, DARK, 0, 6),
            ("Heading 1", 15.0, True, False, NAVY, 6, 12),
            ("Heading 2", 13.5, True, False, NAVY, 10, 5),
            ("Heading 3", 13.0, True, True, DARK, 7, 3),
            ("Caption", 11.5, False, True, DARK, 3, 8),
        ]:
            if style_name not in self.doc.styles:
                continue
            st = self.doc.styles[style_name]
            st.font.name = "Times New Roman"
            st.font.size = Pt(size)
            st.font.bold = bold
            st.font.italic = italic
            st.font.color.rgb = color
            st.paragraph_format.space_before = Pt(sb)
            st.paragraph_format.space_after = Pt(sa)
            st.paragraph_format.line_spacing = 1.35 if style_name == "Normal" else 1.15
            rpr = st._element.get_or_add_rPr()
            rfonts = rpr.find(qn("w:rFonts"))
            if rfonts is None:
                rfonts = OxmlElement("w:rFonts")
                rpr.insert(0, rfonts)
            for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                rfonts.set(qn(attr), "Times New Roman")

    def h1(self, title: str, page_break: bool = True, center: bool = True) -> None:
        p = self.doc.add_paragraph(style="Heading 1")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.page_break_before = page_break
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        set_run_font(r, size=15.0, bold=True, color=NAVY)

    def h2(self, title: str) -> None:
        p = self.doc.add_paragraph(style="Heading 2")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        set_run_font(r, size=13.5, bold=True, color=NAVY)

    def h3(self, title: str) -> None:
        p = self.doc.add_paragraph(style="Heading 3")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.keep_with_next = True
        r = p.add_run(title)
        set_run_font(r, size=13.0, bold=True, italic=True, color=DARK)

    def body(self, text: str, indent: bool = True, bold_prefix: str = "") -> None:
        p = self.doc.add_paragraph(style="Normal")
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.first_line_indent = Cm(0.8) if indent else Cm(0)
        p.paragraph_format.line_spacing = 1.35
        p.paragraph_format.space_after = Pt(6)
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            set_run_font(rb, size=13.0, bold=True, color=DARK)
        r = p.add_run(text)
        set_run_font(r, size=13.0, color=DARK)

    def bullet(self, lead: str, text: str) -> None:
        p = self.doc.add_paragraph(style="Normal")
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Cm(0.85)
        p.paragraph_format.first_line_indent = Cm(-0.4)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.space_after = Pt(4)
        r0 = p.add_run("• ")
        set_run_font(r0, size=13.0, bold=True, color=NAVY)
        if lead:
            r1 = p.add_run(lead)
            set_run_font(r1, size=13.0, bold=True, color=DARK)
        r2 = p.add_run(text)
        set_run_font(r2, size=13.0, color=DARK)

    def formula(self, expr: str, eq_num: str, note: str = "") -> None:
        """Render a clean, bordered two-column equation block (formula centered, eq number right)."""
        tbl = self.doc.add_table(rows=1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        widths = [Cm(13.8), Cm(2.0)]
        tbl_pr = tbl._tbl.tblPr
        tbl_pr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/>'
            '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            '<w:left w:val="single" w:sz="18" w:color="1F4E79"/>'
            '</w:tblBorders>'
        ))
        tr = tbl.rows[0]._tr.get_or_add_trPr()
        tr.append(OxmlElement("w:cantSplit"))
        for j, (w, content, align) in enumerate([
            (widths[0], expr, WD_ALIGN_PARAGRAPH.CENTER),
            (widths[1], f"({eq_num})", WD_ALIGN_PARAGRAPH.RIGHT),
        ]):
            cell = tbl.rows[0].cells[j]
            cell.width = w
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F8FAFC"/>'))
            p = cell.paragraphs[0]
            p.alignment = align
            p.paragraph_format.space_before = Pt(5)
            p.paragraph_format.space_after = Pt(5)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(content)
            set_run_font(
                r,
                name="Cambria Math" if j == 0 else "Times New Roman",
                size=12.0 if j == 0 else 11.5,
                italic=(j == 0),
                color=DARK if j == 0 else MUTED,
            )
        if note:
            pn = self.doc.add_paragraph(style="Normal")
            pn.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pn.paragraph_format.left_indent = Cm(0.4)
            pn.paragraph_format.space_before = Pt(2)
            pn.paragraph_format.space_after = Pt(6)
            pn.paragraph_format.line_spacing = 1.25
            rn = pn.add_run(note)
            set_run_font(rn, size=12.0, italic=True, color=MUTED)
        else:
            sp = self.doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(0)
            sp.paragraph_format.space_after = Pt(4)

    def code_block(self, title: str, lines: list[str]) -> None:
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        cell = tbl.rows[0].cells[0]
        cell.width = Cm(15.8)
        tc_pr = cell._tc.get_or_add_tcPr()
        tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>'))
        tbl._tbl.tblPr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '<w:bottom w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '<w:left w:val="single" w:sz="16" w:color="1F4E79"/>'
            '<w:right w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '</w:tblBorders>'
        ))
        tr = tbl.rows[0]._tr.get_or_add_trPr()
        tr.append(OxmlElement("w:cantSplit"))
        p0 = cell.paragraphs[0]
        p0.paragraph_format.space_before = Pt(4)
        p0.paragraph_format.space_after = Pt(3)
        p0.paragraph_format.line_spacing = 1.1
        rt = p0.add_run(title)
        set_run_font(rt, name="Times New Roman", size=11.5, bold=True, color=NAVY)
        for ln in lines:
            pl = cell.add_paragraph()
            pl.paragraph_format.space_before = Pt(0)
            pl.paragraph_format.space_after = Pt(1.5)
            pl.paragraph_format.line_spacing = 1.08
            rc = pl.add_run(ln)
            set_run_font(rc, name="Consolas", size=9.5, color=DARK)
        sp = self.doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(4)

    def add_table(self, caption: str, headers: list[str], rows: list[list[str]],
                  col_ratios: list[float], left_cols: int = 1, font_size: float = 10.0,
                  col_aligns: list[str] | None = None, mono_cols: set[int] | None = None) -> None:
        self._bm_seq += 1
        bm_name = f"tbl_ref_{self._bm_seq}"
        self.tables_index.append((caption, bm_name))
        pc = self.doc.add_paragraph(style="Caption")
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_before = Pt(6)
        pc.paragraph_format.space_after = Pt(4)
        pc.paragraph_format.keep_with_next = True
        rc = pc.add_run(caption)
        set_run_font(rc, size=11.5, bold=True, italic=True, color=NAVY)
        add_bookmark(pc, self._bm_seq, bm_name)

        t = self.doc.add_table(rows=len(rows) + 1, cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tbl_pr = t._tbl.tblPr
        tbl_pr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="6" w:color="1F4E79"/>'
            '<w:bottom w:val="single" w:sz="6" w:color="1F4E79"/>'
            '<w:left w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '<w:right w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '<w:insideH w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '<w:insideV w:val="single" w:sz="4" w:color="CBD5E1"/>'
            '</w:tblBorders>'
        ))
        tbl_pr.append(parse_xml(
            f'<w:tblCellMar {nsdecls("w")}>'
            '<w:top w:w="55" w:type="dxa"/><w:bottom w:w="55" w:type="dxa"/>'
            '<w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/>'
            '</w:tblCellMar>'
        ))
        total_w = 15.8
        widths = [Cm(total_w * r / sum(col_ratios)) for r in col_ratios]
        for j, w in enumerate(widths):
            t.columns[j].width = w

        align_map = {"L": WD_ALIGN_PARAGRAPH.LEFT, "C": WD_ALIGN_PARAGRAPH.CENTER, "R": WD_ALIGN_PARAGRAPH.RIGHT}
        for i, row_data in enumerate([headers] + rows):
            tr = t.rows[i]._tr.get_or_add_trPr()
            tr.append(OxmlElement("w:cantSplit"))
            if i == 0:
                tr.append(OxmlElement("w:tblHeader"))
            fill = "1F4E79" if i == 0 else ("F1F5F9" if i % 2 == 0 else "FFFFFF")
            for j, val in enumerate(row_data):
                cell = t.rows[i].cells[j]
                cell.width = widths[j]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill}"/>'))
                p = cell.paragraphs[0]
                if i == 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                elif col_aligns and j < len(col_aligns):
                    p.alignment = align_map[col_aligns[j]]
                else:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j < left_cols else WD_ALIGN_PARAGRAPH.RIGHT
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.08
                p.paragraph_format.keep_with_next = (i == 0)
                run = p.add_run(str(val))
                is_mono = bool(mono_cols and j in mono_cols and i > 0)
                set_run_font(
                    run,
                    name="Consolas" if is_mono else "Times New Roman",
                    size=(font_size - 0.8) if is_mono else font_size,
                    bold=(i == 0),
                    color=WHITE if i == 0 else DARK,
                )
        sp = self.doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(4)

    def add_figure(self, path: Path, caption: str, width_cm: float = 15.2) -> None:
        self._bm_seq += 1
        bm_name = f"fig_ref_{self._bm_seq}"
        self.figures_index.append((caption, bm_name))
        p_img = self.doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(6)
        p_img.paragraph_format.space_after = Pt(3)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(str(path), width=Cm(width_cm))

        pc = self.doc.add_paragraph(style="Caption")
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_before = Pt(2)
        pc.paragraph_format.space_after = Pt(8)
        rc = pc.add_run(caption)
        set_run_font(rc, size=11.5, italic=True, color=DARK)
        add_bookmark(pc, self._bm_seq, bm_name)


def build_report() -> None:
    s = json.loads((EVAL / "summary.json").read_text(encoding="utf-8"))
    l3b = json.loads((EVAL / "layer3_benchmark.json").read_text(encoding="utf-8"))
    l3f = json.loads((MODELS / "layer3_fusion.json").read_text(encoding="utf-8"))
    brands = json.loads((MODELS / "brand_signatures.json").read_text(encoding="utf-8"))
    manifest = json.loads((MODELS / "model_manifest.json").read_text(encoding="utf-8"))

    rvh_rows = read_csv("random_vs_host_5fold.csv")
    tune_rows = read_csv("hyperparameter_tuning.csv")
    l1_type_rows = read_csv("layer1_per_type.csv")
    err_rows = read_csv("error_analysis.csv")
    l2_cv_rows = read_csv("layer2_group_cv.csv")
    ab_rows = read_csv("layer2_and_stacking_ablation.csv")
    rob_rows = read_csv("robustness_unseen_host.csv")
    l3_bench_rows = read_csv("layer3_benchmark.csv")

    a = s["data_audit"]
    rv = s["random_vs_host_meta"]
    l1 = s["layer1_unseen_host_eval"]
    l2m = s["layer2_stacking_meta"]
    live = s["live_ood_meta"]
    dist = s["distribution"]
    mw = l2m["meta_weights"]

    # Load VKU template and retain exact cover pages + NHẬN XÉT + LỜI CẢM ƠN (body indices 0..69)
    doc = Document(TEMPLATE)
    body = doc._element.body
    children = list(body)
    # Keep 0..69 (covers + section break at 58 + Nhận xét + Lời cảm ơn) and final sectPr
    for child in children[70:-1]:
        body.remove(child)

    # Update cover title on both cover pages (paragraphs 16 and 46) to reflect the 3-layer system accurately
    new_topic = (
        "Đề tài: XÂY DỰNG HỆ THỐNG PHÁT HIỆN URL LỪA ĐẢO VÀ MÃ ĐỘC ĐA TẦNG "
        "KẾT HỢP GRADIENT BOOSTING, ĐẶC TRƯNG LEXICAL – TF-IDF, THANH TRA WEB AN TOÀN VÀ PHÂN TÍCH NGỮ NGHĨA"
    )
    for idx in (16, 46):
        p = doc.paragraphs[idx]
        if p.runs:
            p.runs[0].text = new_topic
            for r in p.runs[1:]:
                r.text = ""

    enable_auto_update_fields(doc)
    # Ensure Section 1 (front matter: Nhận xét..Mở đầu) uses Roman numerals
    add_page_number_footer(doc.sections[1], fmt="lowerRoman", start=1)

    rb = ReportBuilder(doc)

    # =========================================================================
    # FRONT MATTER: MỤC LỤC, TỪ VIẾT TẮT, DANH MỤC HÌNH, DANH MỤC BẢNG, MỞ ĐẦU
    # =========================================================================
    rb.h1("MỤC LỤC", page_break=True)
    add_toc_field(
        doc,
        r'TOC \o "1-3" \h \z \u',
        "Mở báo cáo bằng Microsoft Word và chọn Yes (hoặc nhấn Ctrl+A rồi F9 → Update entire table) để Word tự động điền số trang chính xác cho toàn bộ Mục lục, Danh mục Hình ảnh và Danh mục Bảng.",
    )

    rb.h1("DANH MỤC CÁC TỪ VIẾT TẮT", page_break=True)
    rb.add_table(
        "Bảng 0.1. Danh mục các thuật ngữ và từ viết tắt sử dụng trong báo cáo",
        ["Viết tắt", "Tiếng Anh đầy đủ", "Giải nghĩa tiếng Việt"],
        [
            ["URL", "Uniform Resource Locator", "Địa chỉ định vị tài nguyên thống nhất trên Internet"],
            ["SLD / TLD", "Second-Level / Top-Level Domain", "Tên miền cấp hai và tên miền cấp cao nhất"],
            ["PSL / eTLD+1", "Public Suffix List / Effective TLD+1", "Danh sách hậu tố công cộng và miền gốc đăng ký"],
            ["TF-IDF", "Term Frequency – Inverse Document Frequency", "Trọng số tần suất xuất hiện kết hợp nghịch đảo văn bản"],
            ["SVD", "Singular Value Decomposition", "Phân rã giá trị kỳ dị (giảm chiều ma trận thưa)"],
            ["HGB", "HistGradientBoosting", "Gradient Boosting tăng tốc bằng gom nhóm biểu đồ tần suất"],
            ["RF / ET", "Random Forest / Extra Trees", "Rừng ngẫu nhiên và Rừng cây cực kỳ ngẫu nhiên"],
            ["CV / OOF", "Cross-Validation / Out-of-Fold", "Kiểm định chéo và dự đoán ngoài mẫu huấn luyện"],
            ["ROC-AUC", "Area Under the ROC Curve", "Diện tích dưới đường cong đặc trưng hoạt động bộ thu"],
            ["PR-AUC", "Precision-Recall Area Under Curve", "Diện tích dưới đường cong Precision–Recall"],
            ["ECE", "Expected Calibration Error", "Sai số hiệu chuẩn xác suất kỳ vọng"],
            ["CI", "Confidence Interval", "Khoảng tin cậy thống kê (Bootstrap 95%)"],
            ["SSRF", "Server-Side Request Forgery", "Lỗ hổng giả mạo yêu cầu phía máy chủ"],
            ["TOCTOU", "Time-of-Check to Time-of-Use", "Lỗ hổng tranh chấp giữa thời điểm kiểm tra và sử dụng"],
            ["DNS / TLS", "Domain Name System / Transport Layer Security", "Hệ thống phân giải tên miền và giao thức mã hóa truyền tải"],
            ["CSP / DOM", "Content Security Policy / Document Object Model", "Chính sách bảo mật nội dung và mô hình đối tượng tài liệu"],
            ["ONNX", "Open Neural Network Exchange", "Định dạng thực thi mô hình mạng nơ-ron độc lập nền tảng"],
            ["XAI", "Explainable Artificial Intelligence", "Trí tuệ nhân tạo có khả năng giải thích cục bộ"],
            ["OOD", "Out-of-Distribution", "Dữ liệu kiểm chứng ngoài phân phối huấn luyện thực tế"],
            ["SHA-256", "Secure Hash Algorithm 256-bit", "Thuật toán băm mật mã 256-bit kiểm tra toàn vẹn tệp"],
        ],
        [18, 40, 42], left_cols=3, font_size=9.5,
    )

    rb.h1("DANH MỤC HÌNH ẢNH", page_break=True)
    lof_placeholder = doc.add_paragraph(style="Normal")

    rb.h1("DANH MỤC BẢNG", page_break=True)
    lot_placeholder = doc.add_paragraph(style="Normal")

    # =========================================================================
    # MỞ ĐẦU
    # =========================================================================
    rb.h1("MỞ ĐẦU", page_break=True)
    rb.h2("1. Lý do chọn đề tài")
    rb.body(
        "Các cuộc tấn công lừa đảo trực tuyến (phishing), phát tán mã độc (malware) và phá hoại giao diện website "
        "(defacement) ngày càng tinh vi, đặc biệt nhắm vào người dùng ngân hàng số, ví điện tử và cổng dịch vụ công "
        "tại Việt Nam cũng như quốc tế. Điểm khởi phát phổ biến nhất của hầu hết các chiến dịch tấn công này là một "
        "liên kết URL được phát tán qua tin nhắn, thư điện tử hoặc mạng xã hội. Các cơ chế danh sách đen truyền thống "
        "(blacklist) thường phản ứng chậm trước những tên miền mới lập tồn tại chỉ vài giờ, tên miền nhái mặt chữ "
        "(typosquatting/homoglyph) như claucle.com hay các trang giả mạo đặt trên dịch vụ lưu trữ miễn phí hợp pháp."
    )
    rb.body(
        "Trong lĩnh vực Học máy, nhiều nghiên cứu chỉ dừng lại ở việc chia ngẫu nhiên bộ dữ liệu URL thành tập huấn luyện "
        "và tập kiểm thử. Cách đánh giá này tiềm ẩn rò rỉ dữ liệu nghiêm trọng do nhiều URL thuộc cùng một tên miền xuất "
        "hiện ở cả hai tập, đồng thời mô hình dễ học thuộc đường tắt theo giao thức http/https hoặc kích thước trang HTML. "
        "Do đó, đề tài hướng tới xây dựng một hệ thống phát hiện URL độc hại đa tầng hoàn chỉnh, chặt chẽ về mặt phương pháp "
        "luận chống rò rỉ dữ liệu, an toàn trước các lỗ hổng bảo mật khi truy cập web lạ, có khả năng giải thích kết quả "
        "và vận hành vòng lặp phản hồi tái huấn luyện."
    )

    rb.h2("2. Mục tiêu nghiên cứu")
    rb.bullet("Xây dựng bộ phân loại Tầng 1 bất biến giao thức: ",
              "Kết hợp 23 đặc trưng từ vựng/bảo mật (Lexical) với 150 chiều giảm chiều TF-IDF ký tự (Truncated SVD) và Dual HistGradientBoosting, có nhánh xử lý tên miền gốc độc lập hậu tố và khả năng chống né tránh khi nối tham số truy vấn.")
    rb.bullet("Xây dựng Tầng 2 thanh tra web an toàn và Meta-Stacking: ",
              "Thu thập metadata DNS/TLS/HTML tĩnh có phòng thủ SSRF (kiểm tra kép IPv4/IPv6 và ghim IP), huấn luyện mô hình Tầng 2 có ràng buộc đơn điệu (monotonic_cst + MonotoneContent) trên dữ liệu đã cắt trần miền gốc, kết hợp với Tầng 1 bằng Nested 5-Fold Root-Domain OOF Stacking.")
    rb.bullet("Xây dựng Tầng 3 kiểm tra sâu có điều kiện: ",
              "Chỉ kích hoạt khi có dấu hiệu nghi vấn hoặc mâu thuẫn hai tầng; sử dụng trình duyệt Chromium ngoại tuyến chống JS Prototype Pollution, đối chiếu chữ ký hình ảnh 14 thương hiệu Việt Nam & quốc tế, và phân tích ý định ngữ nghĩa bằng MiniLM đa ngôn ngữ chạy ONNX cục bộ.")
    rb.bullet("Đánh giá khoa học và hoàn thiện triển khai: ",
              "Chứng minh định lượng chống rò rỉ dữ liệu theo miền gốc (eTLD+1), kiểm định McNemar, kiểm thử độ bền 6 kịch bản, kiểm chứng thực tế Live OOD (88 URL sống), benchmark định lượng Tầng 3 (24 kịch bản), giải thích cục bộ XAI, xác thực toàn vẹn SHA-256 và vòng lặp Active Learning.")

    rb.h2("3. Đối tượng và phạm vi nghiên cứu")
    rb.body(
        f"Đối tượng nghiên cứu là bài toán phân loại nhị phân URL thành hai lớp Lành tính (y = 0) và Độc hại (y = 1, "
        f"gồm phishing, defacement, malware). Hệ thống sử dụng {f_int(a['raw_combined_rows'])} bản ghi URL thô từ hai "
        f"bộ dữ liệu công khai lớn (sau chuẩn hóa Canonical và loại bỏ {f_int(a['total_canonical_conflicts_removed'])} "
        f"xung đột nhãn còn {f_int(a['clean_canonical_urls'])} URL sạch trên {f_int(a['clean_unique_hosts'])} host), "
        f"{f_int(a['layer2_clean_rows'])} mẫu web Tầng 2 (trong đó {f_int(l2m['n_total_oof_pages'])} trang có HTTP 2xx "
        f"và HTML hợp lệ sau cắt trần ≤ 5 mẫu/miền gốc), {f_int(6300)} bản ghi trong kho đối chứng/phản hồi, "
        f"{f_int(live['n_live_ood'])} URL sống Live OOD độc lập hoàn toàn và {f_int(l3b['n_cases'])} kịch bản benchmark "
        f"Tầng 3."
    )

    rb.h2("4. Phương pháp thực hiện")
    rb.body(
        "Đề tài áp dụng phương pháp thực nghiệm định lượng chuẩn phản biện: (1) chuẩn hóa Canonical URL bất biến giao thức "
        "trước khi khử trùng và loại xung đột; (2) chia tập kiểm định chéo StratifiedGroupKFold theo miền gốc đăng ký "
        "eTLD+1 để bảo đảm 0% trùng tên miền gốc giữa huấn luyện và kiểm thử; (3) dò siêu tham số và chọn ngưỡng hoàn toàn "
        "nội bộ trong tập huấn luyện; (4) kiểm chứng thống kê bằng khoảng tin cậy Bootstrap 95% (1.000 lần lấy mẫu lại) "
        "và kiểm định McNemar có hiệu chỉnh liên tục; (5) kiểm thử tự động toàn hệ thống với 58 ca unit & integration test."
    )

    rb.h2("5. Ý nghĩa thực tiễn và đóng góp chính")
    rb.bullet("Về phương pháp luận Học máy: ",
              "Chỉ ra và giải quyết triệt để ba nguồn sai lệch phổ biến trong phát hiện phishing: rò rỉ chia ngẫu nhiên (trùng 59,57% host), đường tắt theo giao thức/kích thước HTML (wcomhost.com chiếm 73,5% mẫu độc hại trước khi cắt trần) và sụt giảm Recall khi kẻ tấn công nối chuỗi query vô hại.")
    rb.bullet("Về kỹ thuật an ninh phần mềm: ",
              "Triển khai cơ chế phòng thủ SSRF toàn diện (DNS dual-stack + ghim IP cả TLS lẫn redirect), bảo vệ DOM Tầng 3 trước tấn công Prototype Pollution và phishing dựng trễ (>550ms), kiểm tra toàn vẹn SHA-256 chống giả mạo tệp pickle, cùng Docker container chạy không đặc quyền.")
    rb.bullet("Về ứng dụng thực tế: ",
              "Cung cấp ứng dụng Web Streamlit trực quan cho phép kiểm tra thời gian thực theo 4 chế độ, biểu đồ giải thích cục bộ XAI rõ ràng và giao diện duyệt phản hồi Active Learning.")

    rb.h2("6. Bố cục báo cáo")
    rb.body("Ngoài phần Mở đầu, Kết luận, Tài liệu tham khảo và Phụ lục, báo cáo được tổ chức thành 5 chương chính:", indent=False)
    rb.bullet("Chương 1: ", "Trình bày cơ sở lý thuyết, định nghĩa bài toán, các khái niệm về URL/PSL, thuật toán TF-IDF, Truncated SVD, HistGradientBoosting đơn điệu, Stacking, MiniLM ONNX và các thước đo đánh giá thống kê.")
    rb.bullet("Chương 2: ", "Phân tích sâu các kho dữ liệu, quy trình làm sạch Canonical, chiến lược chống rò rỉ theo miền gốc eTLD+1 và thiết kế kiến trúc hệ thống 3 tầng kèm mô hình phòng thủ bảo mật.")
    rb.bullet("Chương 3: ", "Đặc tả chi tiết từng bộ phận của hệ thống (Tầng 1, Tầng 2, Meta-Stacking, Tầng 3, XAI cục bộ, Active Learning & SHA-256) cùng hình ảnh giao diện hoạt động thực tế.")
    rb.bullet("Chương 4: ", "Báo cáo toàn bộ kết quả thực nghiệm, phân tích lỗi và kiểm thử độ bền 6 kịch bản của mô hình Tầng 1 trên 40.001 URL miền mới.")
    rb.bullet("Chương 5: ", "Đánh giá định lượng hệ thống đa tầng (Tầng 2, Stacking Nested 5-Fold Group-OOF, kiểm định McNemar, kiểm chứng Live OOD trên 88 URL sống, Benchmark Tầng 3 và 58 kiểm thử tự động).")

    # =========================================================================
    # SECTION BREAK -> ARABIC PAGE 1 STARTING AT CHƯƠNG 1
    # =========================================================================
    sec_main = doc.add_section(WD_SECTION.NEW_PAGE)
    sec_main.page_width = Cm(21.0)
    sec_main.page_height = Cm(29.7)
    sec_main.left_margin = Cm(2.5)
    sec_main.right_margin = Cm(2.5)
    sec_main.top_margin = Cm(2.0)
    sec_main.bottom_margin = Cm(2.0)
    add_page_number_footer(sec_main, fmt="decimal", start=1)

    # =========================================================================
    # CHƯƠNG 1: CƠ SỞ LÝ THUYẾT VÀ ĐỊNH NGHĨA BÀI TOÁN
    # =========================================================================
    rb.h1("CHƯƠNG 1: CƠ SỞ LÝ THUYẾT VÀ ĐỊNH NGHĨA BÀI TOÁN", page_break=False)

    rb.h2("1.1. Định nghĩa bài toán phân loại URL độc hại")
    rb.body(
        "Trong học máy có giám sát (Supervised Learning), bài toán phát hiện URL độc hại được mô hình hóa như một "
        "bài toán phân loại nhị phân. Cho tập dữ liệu huấn luyện có nhãn D = {(u_i, y_i)}_{i=1..N}, trong đó u_i là "
        "chuỗi URL (có thể đi kèm bằng chứng nội dung trang web w_i thu thập tại thời điểm kiểm tra) và y_i ∈ {0, 1} "
        "là nhãn thực tế: y_i = 0 đại diện cho trang web lành tính (benign) và y_i = 1 đại diện cho URL độc hại "
        "(malicious), bao gồm ba nhóm tấn công chính:"
    )
    rb.bullet("Lừa đảo trực tuyến (Phishing): ",
              "Giả mạo giao diện, thương hiệu hoặc tên miền của ngân hàng, ví điện tử, mạng xã hội nhằm đánh cắp mật khẩu, mã OTP hoặc thông tin thẻ thanh toán.")
    rb.bullet("Phá hoại giao diện (Defacement): ",
              "Khai thác lỗ hổng máy chủ web hoặc hệ quản trị nội dung (CMS) để chèn mã chuyển hướng hoặc thay đổi nội dung trái phép trên các tên miền vốn hợp pháp.")
    rb.bullet("Phát tán mã độc (Malware): ",
              "Chuyển hướng người dùng tải về tệp thực thi độc hại, mã khai thác trình duyệt hoặc kịch bản gián điệp.")
    rb.body(
        "Mục tiêu là học một hàm ước lượng xác suất f: X → [0, 1] sao cho f(x) ≈ P(y = 1 | x), kết hợp với ngưỡng "
        "quyết định τ ∈ (0, 1) để ánh xạ thành mức cảnh báo rõ ràng, đồng thời duy trì khả năng tổng quát hóa tốt "
        "trên các tên miền chưa từng xuất hiện trong tập huấn luyện (unseen root domains)."
    )

    rb.h2("1.2. Cấu trúc URL theo RFC 3986, Public Suffix List và Entropy Shannon")
    rb.body(
        "Theo tiêu chuẩn RFC 3986, một URL đầy đủ gồm 5 thành phần chính: scheme://authority/path?query#fragment, "
        "trong đó authority có dạng [userinfo@]host[:port]. Việc phân tích đúng tên miền đòi hỏi tách chính xác "
        "phần tên miền con (subdomain), tên miền cấp hai (SLD) và hậu tố công cộng (Public Suffix). Với các tên miền "
        "quốc tế nhiều cấp như .com.vn, .co.uk, .co.in, .com.br, phép tách theo dấu chấm cuối cùng sẽ sai lệch. Do đó, "
        "hệ thống sử dụng danh sách Public Suffix List (PSL) do Mozilla duy trì để xác định miền gốc đăng ký (eTLD+1): "
        "phần ICANN dùng để nhóm tên miền chống rò rỉ dữ liệu, còn phần Private PSL dùng để phân biệt các miền thuê bao "
        "độc lập trên dịch vụ lưu trữ dùng chung (ví dụ a.github.io và b.github.io)."
    )
    rb.body(
        "Để đo mức độ ngẫu nhiên của chuỗi tên miền hoặc toàn bộ URL (thường tăng cao ở các tên miền sinh tự động DGA "
        "hoặc đường dẫn mã hóa token), hệ thống sử dụng Entropy Shannon được định nghĩa như sau:"
    )
    rb.formula(
        "H(s) = − Σ_{c ∈ Σ(s)} p(c) · log₂(p(c)),   với   p(c) = count(c, s) / |s|",
        "1.1",
        "Trong đó Σ(s) là tập các ký tự phân biệt xuất hiện trong chuỗi s có độ dài |s|. Giá trị H(s) càng lớn khi phân bố ký tự càng đồng đều và khó đoán.",
    )

    rb.h2("1.3. Biểu diễn chuỗi ký tự bằng Char N-gram TF-IDF và Truncated SVD")
    rb.body(
        "Các đặc trưng đếm thủ công không thể nắm bắt trọn vẹn các cụm ký tự đặc thù trong URL (như hậu tố .php, cụm "
        "xacthuc, login, hay cấu trúc chuỗi truy vấn). Kỹ thuật Character N-gram TF-IDF (với analyzer='char_wb', độ dài "
        "n ∈ {3, 4, 5}) tách chuỗi URL chuẩn hóa thành các đoạn ký tự liên tiếp nằm trong biên từ và tính trọng số dưới "
        "dạng tần suất dưới tuyến tính (Sublinear TF):"
    )
    rb.formula(
        "tf_sub(t, d) = 1 + ln(tf(t, d))  (nếu tf > 0, ngược lại 0);     idf(t) = ln((1 + N) / (1 + df(t))) + 1",
        "1.2",
        "Trọng số chuẩn hóa L2: w(t, d) = [tf_sub(t, d) · idf(t)] / ‖tf_sub(·, d) ⊙ idf‖₂, giúp giảm ảnh hưởng của độ dài URL.",
    )
    rb.body(
        "Ma trận TF-IDF tạo ra có số chiều lớn (V = 10.000) và độ thưa rất cao, không phù hợp đưa trực tiếp vào mô hình "
        "cây tăng cường theo biểu đồ (Histogram-based GBDT). Hệ thống áp dụng phân rã giá trị kỳ dị cắt cụt (Truncated SVD) "
        "để chiếu ma trận thưa X ∈ R^{N × V} xuống không gian đặc k = 150 chiều giữ lại tối đa năng lượng phương sai:"
    )
    rb.formula(
        "X ≈ X_k = U_k Σ_k V_k^T   ⇒   Z = X · V_k ∈ R^{N × k}  (k = 150)",
        "1.3",
        "Trong đó U_k ∈ R^{N×k}, V_k ∈ R^{V×k} gồm k vector kỳ dị trái/phải ứng với k giá trị kỳ dị lớn nhất trên đường chéo Σ_k. Phép fit chỉ thực hiện trên tập train để tránh rò rỉ thống kê.",
    )

    rb.h2("1.4. Hồi quy Logistic, Ràng buộc Đơn điệu và Các Mô hình Rừng Cây")
    rb.body(
        "Hồi quy Logistic mô hình hóa xác suất lớp dương thông qua hàm Sigmoid σ(z) = 1 / (1 + e^{−z}) với hàm mất mát "
        "log-loss có điều chuẩn L2. Trong hệ thống này, Hồi quy Logistic đảm nhiệm ba vai trò: (1) mô hình đối chuẩn cơ sở "
        "và nhánh tên miền gốc độc lập hậu tố (roots_); (2) Meta-Learner trong tầng Stacking; và (3) mô hình nội dung đơn "
        "điệu có ràng buộc (MonotoneContent) khi thiếu thông tin chứng chỉ TLS, giải bài toán tối ưu lồi bằng thuật toán "
        "L-BFGS-B với ràng buộc cận dưới dương θ_j ≥ 0,35:"
    )
    rb.formula(
        "min_{θ₀ ∈ R, θ_j ≥ 0,35}  Σ_{i=1..n} w_i [ ln(1 + e^{η_i}) − y_i η_i ] + λ ‖θ_{1:m}‖₂²,   η_i = θ₀ + z_i^T θ_{1:m}",
        "1.4",
        "Ràng buộc θ_j ≥ 0,35 đảm bảo mặt toán học rằng việc xuất hiện thêm cờ rủi ro (mạo danh tiêu đề, form gửi ngoài...) luôn làm tăng nghiêm ngặt xác suất rủi ro.",
    )
    rb.body(
        "Bên cạnh đó, các mô hình cây quyết định và tập hợp rừng cây (Random Forest dùng lấy mẫu Bootstrap và chọn ngẫu "
        "nhiên tập đặc trưng tại mỗi nút; Extra Trees ngẫu nhiên hóa cả ngưỡng chia cắt để giảm phương sai) được sử dụng "
        "trong đối chứng Tầng 1 và làm thành phần trong tổ hợp phân loại Tầng 2."
    )

    rb.h2("1.5. Nguyên lý Gradient Boosting, HistGradientBoosting và Ràng buộc Đơn điệu")
    rb.body(
        "Gradient Boosting xây dựng mô hình dự đoán dạng cộng tính qua M vòng lặp: F_m(x) = F_{m−1}(x) + ν · h_m(x), "
        "với ν ∈ (0, 1] là tốc độ học (learning rate). Với hàm mất mát nhị phân log-loss L(y, F) = ln(1 + e^F) − yF, "
        "đạo hàm bậc nhất (gradient) và bậc hai (hessian) tại mỗi mẫu i là:"
    )
    rb.formula(
        "g_i = ∂L/∂F = p_i − y_i,     h_i = ∂²L/∂F² = p_i(1 − p_i),     với p_i = σ(F_{m−1}(x_i))",
        "1.5",
        "Giá trị tối ưu của lá j (có điều chuẩn L2 hệ số λ) là w_j* = − (Σ_{i∈I_j} g_i) / (Σ_{i∈I_j} h_i + λ).",
    )
    rb.body(
        "HistGradientBoosting (cài đặt trong Scikit-learn theo kiến trúc LightGBM) rời rạc hóa đặc trưng liên tục thành "
        "tối đa 255 thùng (histogram bins), giảm độ phức tạp tìm điểm chia từ O(N log N) xuống O(N), đồng thời hỗ trợ "
        "trực tiếp ràng buộc đơn điệu (monotonic_cst ∈ {−1, 0, +1}) ngay tại bước tách nút. Khi một đặc trưng j có "
        "monotonic_cst = +1, điều kiện w_left ≤ w_right được cưỡng chế ở mọi phép chia trên đặc trưng đó, ngăn mô hình "
        "học ngược chiều do nhiễu dữ liệu."
    )
    rb.add_figure(FIG / "fig_1_1_gb_residual.png",
                  "Hình 1.1. Hàm ánh xạ Sigmoid (trái) và phần dư âm gradient r = y − p định hướng cây tiếp theo trong Gradient Boosting (phải)")

    rb.h2("1.6. Học kết hợp (Soft Voting) và Meta-Learning Stacking")
    rb.body(
        "Bỏ phiếu mềm (Soft Voting) tổng hợp xác suất dự đoán từ K mô hình cơ sở với trọng số dương α_k (Σ α_k = 1): "
        "P_vote(y = 1 | x) = Σ_{k=1..K} α_k P_k(y = 1 | x), giúp giảm phương sai dự đoán. Khác với bỏ phiếu cố định, "
        "Stacking huấn luyện một mô hình cấp hai (Meta-Learner) học trực tiếp trọng số kết hợp tối ưu từ các đầu ra "
        "ngoài mẫu (Out-of-Fold — OOF) của các tầng trước. Để tránh rò rỉ overfitting, các dự đoán OOF huấn luyện "
        "Meta-Learner phải được tạo bằng kiểm định chéo lồng (Nested Group-CV) bên trong từng tập huấn luyện."
    )

    rb.h2("1.7. Mô hình Ngữ nghĩa MiniLM ONNX và Đối chiếu Chữ ký Hình ảnh")
    rb.body(
        "Để phân tích ý định thúc ép trong nội dung văn bản trang web (tiếng Việt và tiếng Anh), Tầng 3 sử dụng mô hình "
        "Transformer nhẹ paraphrase-multilingual-MiniLM-L12-v2 đã lượng tử hóa INT8 ở định dạng ONNX chạy cục bộ trên CPU. "
        "Vector biểu diễn câu e(s) thu được qua phép gộp trung bình có mặt nạ chú ý (Attention-Masked Mean Pooling) và "
        "chuẩn hóa đơn vị L2:"
    )
    rb.formula(
        "e(s) = (Σ_{t=1..L} m_t · h_t) / max(‖Σ_{t=1..L} m_t · h_t‖₂, 10⁻⁹);     sim(s_1, s_2) = e(s_1)^T e(s_2)",
        "1.6",
        "Trong đó h_t là trạng thái ẩn tầng cuối của token t và m_t ∈ {0, 1} là attention mask. Do e(s) đã chuẩn hóa L2, tích vô hướng chính là độ tương đồng cosine ∈ [−1, 1].",
    )
    rb.body(
        "Về mặt thị giác, hệ thống chuyển vùng ảnh logo (24×16) hoặc bố cục toàn trang (32×24) về ảnh xám, nhị phân hóa "
        "theo ngưỡng trung bình b_k = I(a_k < ā) tạo thành chữ ký n-bit, rồi tính độ tương đồng bit đối xứng giữa nền và "
        "tiền cảnh nhằm tránh khớp giả trên vùng nền trắng:"
    )
    rb.formula(
        "sim_vis(a, b) = 1 − popcount(a ⊕ b) / max(1, min(popcount(a) + popcount(b), 2n − popcount(a) − popcount(b)))",
        "1.7",
        "Trong đó ⊕ là phép XOR theo bit và popcount(·) đếm số bit 1.",
    )

    rb.h2("1.8. Các chỉ số đánh giá, hiệu chuẩn xác suất và kiểm định thống kê")
    rb.body(
        "Từ ma trận nhầm lẫn gồm TN (đúng âm), FP (báo nhầm), FN (bỏ sót) và TP (đúng dương), hệ thống báo cáo đầy đủ "
        "Accuracy, Precision, Recall, F1-Score, ROC-AUC và PR-AUC. Ngoài năng lực phân tách, chất lượng ước lượng xác suất "
        "được đo bằng Brier Score và Expected Calibration Error (ECE, M = 10 khoảng đều):"
    )
    rb.formula(
        "Brier = (1/N) Σ_{i=1..N} (p_i − y_i)²;     ECE = Σ_{m=1..10} (|B_m|/N) · |acc(B_m) − conf(B_m)|",
        "1.8",
        "Brier Score và ECE càng gần 0 chứng tỏ xác suất mô hình dự đoán càng sát tần suất đúng thực tế.",
    )
    rb.body(
        "Để đánh giá tính ổn định thống kê, khoảng tin cậy 95% (Bootstrap 95% CI) được tính qua B = 1.000 lần lấy mẫu lại "
        "có hoàn lại. So sánh cặp hai mô hình A và B trên cùng tập OOF dùng kiểm định McNemar có hiệu chỉnh liên tục "
        "Edwards (với b là số mẫu chỉ A đúng, c là số mẫu chỉ B đúng):"
    )
    rb.formula(
        "χ² = (|b − c| − 1)² / (b + c)  ~  χ²₁,     p-value = P(χ²₁ ≥ χ²)",
        "1.9",
        "Khi p-value < 0,05 (và đặc biệt < 10⁻⁶), sự chênh lệch giữa hai mô hình đạt ý nghĩa thống kê vững chắc.",
    )

    # =========================================================================
    # CHƯƠNG 2: PHÂN TÍCH DỮ LIỆU VÀ THIẾT KẾ KIẾN TRÚC HỆ THỐNG
    # =========================================================================
    rb.h1("CHƯƠNG 2: PHÂN TÍCH DỮ LIỆU VÀ THIẾT KẾ KIẾN TRÚC HỆ THỐNG", page_break=True)

    rb.h2("2.1. Kiến trúc tổng thể hệ thống phòng thủ 3 tầng có điều kiện")
    rb.body(
        "Thay vì phụ thuộc duy nhất vào chuỗi URL (dễ báo nhầm với tên miền dài hoặc bỏ sót link rút gọn) hay dựng trình "
        "duyệt nặng cho mọi truy vấn (tốn tài nguyên và chậm), hệ thống được thiết kế theo mô hình phân tầng có điều kiện "
        "(Conditional 3-Layer Cascade — phiên bản chính sách web-evidence-v4). Mỗi URL đi qua bộ xác thực cú pháp đầu vào, "
        "nhận điểm nhanh p₁ từ Tầng 1 (~vài mili-giây), tiếp tục kiểm tra hạ tầng DNS/TLS và HTML tĩnh tại Tầng 2, tổng "
        "hợp qua Meta-Stacker cùng các luật bảo vệ, và chỉ kích hoạt Tầng 3 (Chromium Sandbox + Visual + MiniLM ONNX) khi "
        "phát hiện nghi vấn hoặc mâu thuẫn bằng chứng."
    )
    rb.add_figure(FIG / "fig_2_1_architecture_3layer.png",
                  "Hình 2.1. Kiến trúc tổng thể hệ thống phát hiện URL độc hại 3 tầng có điều kiện (web-evidence-v4)", width_cm=15.6)

    rb.h2("2.2. Nguồn dữ liệu và kiểm toán quy mô kho dữ liệu")
    rb.body(
        "Hệ thống tổng hợp bốn tệp dữ liệu trong thư mục data/ phục vụ huấn luyện, đối chứng và kiểm thử ngoài mẫu. "
        "Bảng 2.1 tổng hợp đầy đủ quy mô dữ liệu trước và sau quá trình làm sạch, khử xung đột và cô lập tên miền."
    )
    rb.add_table(
        "Bảng 2.1. Tổng hợp quy mô dữ liệu và kiểm toán làm sạch toàn hệ thống",
        ["Hạng mục dữ liệu", "Số lượng", "Ghi chú kiểm toán"],
        [
            ["Nguồn URL Kaggle 1 (phishing_site_urls.csv)", "549.346 dòng", "good: 392.924; bad: 156.422"],
            ["Nguồn URL Kaggle 2 (malicious_phish.csv)", "651.191 dòng", "benign: 428.103; defacement: 96.457; phishing: 94.111; malware: 32.520"],
            ["Tổng dòng URL thô gộp 2 nguồn", f_int(a["raw_combined_rows"]), f"Trùng khớp Canonical giữa 2 nguồn: {f_int(a['overlap_canonical_between_sources'])}"],
            ["Canonical URL bị loại do mâu thuẫn nhãn", f_int(a["total_canonical_conflicts_removed"]), f"Gồm {f_int(a['cross_source_canonical_conflicts'])} mâu thuẫn chéo giữa 2 nguồn"],
            ["Kho URL Tầng 1 sạch 100%", f_int(a["clean_canonical_urls"]), f"Trên {f_int(a['clean_unique_hosts'])} host ({a['mixed_label_shared_hosts']} host dùng chung)"],
            ["Dòng tách bỏ do trùng miền gốc Tầng 2", f_int(a["l1_rows_excluded_for_zero_l2_host_overlap"]), "Bảo đảm 0% trùng miền gốc giữa Tầng 1 và Tầng 2"],
            ["Kho Tầng 1 cô lập (0% trùng Tầng 2)", f_int(a["l1_isolated_pool_urls"]), f"Trên {f_int(a['l1_isolated_unique_hosts'])} host duy nhất"],
            ["Tập Train / Test Tầng 1 (Unseen-Domain)", f"{f_int(l1['Train_Rows'])} / {f_int(l1['Test_Rows'])}", f"+ {f_int(l1['Extra_Reference_Hosts'])} host Tranco tham chiếu tách riêng"],
            ["Tập web Tầng 2 (layer2_dataset.csv)", f_int(a["layer2_clean_rows"]), f"Sau làm sạch & cắt trần ≤ 5 mẫu/miền gốc ({f_int(l2m['n_total_oof_pages'])} trang HTTP 2xx + HTML)"],
            ["Kho đối chứng & phản hồi (feedback_urls.csv)", "6.300 dòng", "tranco: 3.000; phishing_database: 3.000; openphish: 300"],
            ["Tập Live OOD thực tế (live_ood_verified.csv)", f_int(live["n_live_ood"]), f"{live['n_benign']} lành tính + {live['n_malicious']} phishing sống, 0% trùng mọi tập"],
            ["Bộ Benchmark định lượng Tầng 3", f"{l3b['n_cases']} kịch bản", f"{l3b['n_benign']} lành tính + {l3b['n_malicious']} phishing/né tránh (Chromium + MiniLM)"],
        ],
        [40, 22, 38], left_cols=3, font_size=9.3,
    )

    rb.h2("2.3. Chuẩn hóa Canonical URL và xử lý xung đột nhãn")
    rb.body(
        "Khi đối chiếu hai tập dữ liệu URL thô, hệ thống phát hiện hiện tượng cùng một địa chỉ nhưng xuất hiện dưới các "
        "biến thể khác nhau về giao thức (http:// so với https:// hoặc bỏ giao thức), tiền tố www., chữ hoa/thường và "
        "dấu gạch chéo cuối, thậm chí mang hai nhãn trái ngược nhau (ví dụ nhiều trang tools.ietf.org và en.wikipedia.org "
        "bị gán sai nhãn phishing ở một nguồn). Thuật toán canonicalize_url_for_ml() chuẩn hóa mọi URL về dạng chuẩn "
        "duy nhất trước khi gộp, đồng thời lọc bỏ các tham số theo dõi thuần túy (utm_source, utm_medium, utm_campaign, "
        "gclid, fbclid...) trừ khi giá trị chứa URL nhúng. Mọi chuỗi chuẩn hóa có từ 2 nhãn khác nhau trở lên (94.742 URL) "
        "đều bị loại bỏ triệt để thay vì chọn bừa một nhãn."
    )

    rb.h2("2.4. Phân tích rủi ro rò rỉ dữ liệu theo miền gốc (eTLD+1) và cắt trần Tầng 2")
    rb.body(
        "Trong quá trình kiểm toán dữ liệu sâu, nhóm phát hiện hai lỗ hổng phương pháp luận nghiêm trọng dễ gặp ở các hệ "
        "thống trước đó và đã xử lý triệt để trong phiên bản web-evidence-v4:"
    )
    rb.bullet("Thứ nhất — Rò rỉ tên miền con (Subdomain Leakage): ",
              "Chia tập theo full hostname vẫn cho phép nhiều tên miền con của cùng một chiến dịch (như 63 subdomain dạng *.wcomhost.com) rơi vào cả tập huấn luyện và tập kiểm thử. Hệ thống đã chuyển toàn bộ StratifiedGroupKFold (cả Tầng 1, Tầng 2 và Nested Stacking) sang nhóm theo miền gốc đăng ký eTLD+1 trích từ PublicSuffixList.")
    rb.bullet("Thứ hai — Áp đảo bởi một chiến dịch & đường tắt kích thước HTML ở Tầng 2: ",
              "Trước khi làm sạch, miền wcomhost.com chiếm tới 396/539 (73,5%) mẫu độc hại dùng được trong layer2_dataset.csv với trung vị HTML chỉ 122 byte, khiến mô hình cây học đường tắt 'trang ngắn ít script = phishing' và chấm điểm thấp bất thường cho trang phishing giàu script. Nhóm đã viết pipeline scripts/curate_layer2_data.py bổ sung +56 trang phishing HTTPS sống (OpenPhish) và +32 trang lành tính tối giản/trang đăng nhập hợp pháp, đồng thời áp dụng quy tắc cắt trần tối đa 5 mẫu mỗi (root_domain, y) kết hợp trọng số cân bằng miền gốc root_domain_weights(). Kết quả trung vị HTML lớp độc hại tăng từ 122 byte lên 19.904 byte (88,5% có HTML ≥ 1.000 byte), xóa bỏ sự chi phối đơn lẻ.")

    rb.h2("2.5. Kiến trúc phòng thủ bảo mật hệ thống")
    rb.body(
        "Do Tầng 2 và Tầng 3 trực tiếp kết nối tới các URL không tin cậy do người dùng nhập, hệ thống thiết kế phòng thủ "
        "theo chiều sâu (Defense-in-Depth) chống 5 nhóm nguy cơ thực tế: (1) SSRF vào mạng nội bộ/cloud metadata qua "
        "DNS Rebinding (TOCTOU) và bản ghi IPv6 dual-stack; (2) quét cổng dịch vụ nội bộ phi web; (3) tấn công cạn kiệt "
        "bộ nhớ bằng HTTP Zip Bomb; (4) qua mặt Tầng 3 bằng JS Prototype Pollution hoặc dựng DOM trễ; và (5) chèn mã độc "
        "vào tệp mô hình pickle (.joblib)."
    )
    rb.add_figure(FIG / "fig_3_1_security_layer3.png",
                  "Hình 2.2. Kiến trúc phòng thủ bảo mật đa lớp chống SSRF, Zip Bomb, Model Tampering và JS Prototype Pollution", width_cm=15.5)

    # =========================================================================
    # CHƯƠNG 3: CHI TIẾT THUẬT TOÁN VÀ TRIỂN KHAI TỪNG BỘ PHẬN
    # =========================================================================
    rb.h1("CHƯƠNG 3: CHI TIẾT THUẬT TOÁN VÀ TRIỂN KHAI TỪNG BỘ PHẬN", page_break=True)

    rb.h2("3.1. Bộ phận 1 — Tầng 1 Phân loại Chuỗi URL (src/features.py, src/evidence_models.py)")
    rb.body(
        "Tầng 1 chuyển đổi chuỗi URL chuẩn hóa thành vector đặc trưng lai 173 chiều (kiểu float32) ghép song song bởi "
        "FeatureUnion từ hai nhánh: 23 đặc trưng từ vựng/bảo mật (Lexical) và 150 đặc trưng nén từ Char N-gram TF-IDF "
        "+ Truncated SVD, sau đó đưa qua bộ phân loại Dual-HistGradientBoosting và lớp bao URLDetector."
    )
    rb.add_figure(FIG / "fig_2_2_layer1_pipeline.png",
                  "Hình 3.1. Pipeline trích xuất đặc trưng 173 chiều và lớp bao URLDetector ở Tầng 1", width_cm=15.5)

    rb.h3("3.1.1. Chi tiết 23 đặc trưng Lexical và thuật toán phát hiện nhái thương hiệu")
    rb.add_table(
        "Bảng 3.1. Danh mục đầy đủ 23 đặc trưng Lexical & Bảo mật bất biến giao thức ở Tầng 1",
        ["STT", "Tên đặc trưng", "Nhóm", "Cách tính và ý nghĩa bảo mật"],
        [
            ["1–3", "url_length, hostname_length, path_length", "Độ dài", "Độ dài URL chuẩn hóa, hostname và đường dẫn path"],
            ["4–12", "num_dots, num_hyphens, num_underscores, num_slashes, num_question_marks, num_equals, num_at, num_ampersands, num_percent", "Ký tự cấu trúc", "Đếm tần suất 9 ký tự đặc trưng phân tách, lạm dụng truy vấn, mã hóa phần trăm và ký tự @ đánh lừa userinfo"],
            ["13–14", "num_digits, digit_ratio", "Chữ số", "Tổng số chữ số và tỷ lệ chữ số trên tổng độ dài URL"],
            ["15, 20", "domain_entropy, url_entropy", "Entropy", "Entropy Shannon của hostname và toàn bộ chuỗi URL (Công thức 1.1)"],
            ["16", "has_ip_address", "Hạ tầng", "1 nếu hostname là địa chỉ IPv4/IPv6 trực tiếp, ngược lại 0"],
            ["17", "subdomain_count", "Tên miền", "Số cấp tên miền con tách chuẩn bằng PublicSuffixList(only_icann=True)"],
            ["18", "suspicious_keyword_count", "Từ khóa", "Đếm số từ khóa nhạy cảm trong tập 25 từ Anh/Việt (login, verify, otp, xacthuc, sinhtrachoc, ekyc...)"],
            ["19", "has_shortener", "Ẩn đích", "1 nếu hostname thuộc 10 dịch vụ rút gọn liên kết (bit.ly, tinyurl.com, t.co...)"],
            ["21", "typosquat_similarity", "Nhái mặt chữ", "Độ tương đồng nhái 56 thương hiệu sau gấp ký tự đồng hình (0→o, 1→l, 3→e, cl→d, rn→m, vv→w) + SequenceMatcher"],
            ["22", "brand_in_subdomain_or_path", "Mạo danh", "1 nếu SLD không phải thương hiệu gốc nhưng subdomain/path chứa tên thương hiệu khớp biên từ (?<![a-z0-9])brand(?![a-z0-9])"],
            ["23", "suspicious_tld", "Hậu tố", "1 nếu TLD thuộc 17 hậu tố hay bị lạm dụng (xyz, top, tk, ml, ga, cf, gq, click, icu...)"],
        ],
        [10, 30, 16, 44], left_cols=4, font_size=9.2,
    )
    rb.body(
        "Cải tiến quan trọng ở phiên bản v4: (1) dùng biên từ chặt chẽ ở đặc trưng số 22 giúp loại bỏ hoàn toàn báo nhầm "
        "kiểu /purchase khớp nhầm 'chase' hay /vibe khớp nhầm 'vib'; (2) dùng PublicSuffixList nhận diện chính xác đa "
        "hậu tố quốc tế (.co.in, .com.br, .co.uk...); (3) trong huấn luyện Tầng 1, hệ thống bổ sung tăng cường 10% mẫu "
        "huấn luyện (chỉ trong tập train) có nối các tham số query vô hại (?ref=home&lang=vi, ?source=share&page=1...) "
        "để mô hình bền vững trước tấn công né tránh bằng query padding."
    )

    rb.h3("3.1.2. Bộ phân loại Dual-HistGradientBoosting và lớp bao URLDetector")
    rb.body(
        f"Bộ phân loại chính là VotingClassifier(voting='soft') kết hợp hai mô hình HistGradientBoostingClassifier trên "
        f"173 chiều: hgb_tuned (cấu hình tối ưu qua 3-Fold Group-CV: {l1['Best_Tuned_Config']}) và hgb_reg (learning_rate=0,04, "
        f"max_leaf_nodes=63, min_samples_leaf=30, l2_regularization=1,0). Lớp bao URLDetector bổ sung ba cơ chế bảo vệ "
        f"tại thời điểm suy luận:"
    )
    rb.bullet("Sàn nhái mặt chữ tuyệt đối: ", "Nếu detect_domain_typosquat(host) đạt độ giống ≥ 0,99 (ví dụ claucle.com, g00gle.com), gán p₁ ← max(p₁, 0,80).")
    rb.bullet("Sàn thương hiệu sai TLD chính thức: ", "Nếu unexpected_brand_site(host) phát hiện đúng tên thương hiệu đặt trên TLD không chính thức (ví dụ mbbank.ai, paypal.app), gán p₁ ← max(p₁, 0,70). Các tên miền quốc tế chính thức của Google (.com.vn, .co.uk, .co.in, .co.jp...) được loại trừ chính xác.")
    rb.bullet("Nhánh hồi quy tên miền gốc độc lập hậu tố (roots_): ",
              f"Với tên miền gốc đơn giản (simple_root) thuộc hậu tố hiếm (< 10 mẫu trong train) nhưng có bằng chứng lành tính từ train hoặc {f_int(l1['Extra_Reference_Hosts'])} host Tranco độc lập, dùng StandardScaler + LogisticRegression(C=0,01) trên 2 đặc trưng hình thái SLD [len(sld), |set(sld)|/len(sld)].")

    rb.h2("3.2. Bộ phận 2 — Tầng 2 Thanh tra Web An toàn & Học máy Hạ tầng")
    rb.h3("3.2.1. Quy trình kết nối mạng an toàn chống SSRF và phân tích tĩnh")
    rb.code_block(
        "Mã giả 3.1: Quy trình thanh tra an toàn Tầng 2 (inspect_url_layer2)",
        [
            "1. Kiểm tra validate_url_input(url): scheme ∈ {http, https}, không có userinfo, cổng ∈ {80,443,8000,8080,8443}.",
            "2. _check_dns(host) dùng socket.getaddrinfo(): duyệt MỌI bản ghi A (IPv4) & AAAA (IPv6).",
            "   Nếu BẤT KỲ IP nào là nội bộ/loopback/link-local/multicast/reserved → CHẶN NGAY (unverified).",
            "   Lưu pinned_ips[host] = ip_cong_khai.",
            "3. _check_ssl(host, resolved_ip=pinned_ips[host]) với _build_tls_context() (có nạp certifi CA).",
            "   Phân biệt rõ: SSLCertVerificationError → ssl_valid=False; Timeout/Handshake → ssl_valid=None.",
            "4. Mở HTTP GET qua ProxyHandler({}) + _PublicRedirect(pinned_ips, max=5) + _PinnedHTTP/HTTPSHandler:",
            "   - Mọi bước redirect đều kiểm tra lại cổng, DNS dual-stack và ghim IP mới.",
            "   - Nếu final_host != host sau redirect: kiểm tra lại TLS và typosquatting/mạo danh trên final_host.",
            "5. _read_html(): đọc tối đa 512.000 byte (cả trước & sau giải nén gzip/deflate), từ chối byte 0x00.",
            "6. analyze_webpage_content(): phân tích tĩnh HTML/CSS/JS (KHÔNG chạy JS) trích 21 đặc trưng & r_rule.",
        ],
    )
    rb.body(
        "Điểm luật bảo mật r_rule ∈ [0, 1] cộng dồn trọng số từ các dấu hiệu xác thực: form mật khẩu gửi dữ liệu sang miền "
        "đăng ký khác (+0,60, bắt cả <form action> lẫn lệnh JS fetch/XMLHttpRequest/sendBeacon), nhái mặt chữ/mạo danh tên "
        "miền (+0,30 đến +0,45), tiêu đề mạo danh thương hiệu không phải bài tin tức (+0,35), chứng chỉ TLS lỗi (+0,25), "
        "form mật khẩu trên HTTP (+0,25), thẻ iframe ẩn không phải Google Tag Manager (+0,25), chuyển hướng chéo miền gốc "
        "(+0,20), TLS mới cấp ≤ 30 ngày (+0,20), mẫu JS làm rối mã (+0,04/mẫu, tối đa +0,10), CSS ẩn và favicon ngoài (+0,03). "
        "Ngoài ra, biểu thức _SENSITIVE_FIELD bắt cả <input type='text'> mang tên/nhãn password, passwd, mật khẩu, otp, cvv, số thẻ. "
        "Bảng 3.2 liệt kê đầy đủ 21 đặc trưng Tầng 2 cùng vai trò của từng cột trong WebDetector và MonotoneContent."
    )
    rb.add_table(
        "Bảng 3.2. Danh mục đầy đủ 21 đặc trưng Tầng 2 (LAYER2_FEATURE_NAMES) và vai trò ràng buộc đơn điệu",
        ["Chỉ số", "Tên đặc trưng", "Vai trò trong mô hình", "Mô tả và ý nghĩa"],
        [
            ["0", "ssl_valid_flag", "WebDetector (cst = −1)", "1 = TLS hợp lệ, 0 = lỗi xác thực, −1 = không xác định"],
            ["1–3", "ssl_age_days, ssl_days_remaining, ssl_is_young", "Loại khỏi WebDetector", "Bỏ khỏi ML để tránh rò rỉ thời điểm thu thập; ssl_is_young chỉ dùng trong r_rule"],
            ["4–5", "http_ok, http_status_code", "WebDetector (cst = 0)", "Trạng thái phản hồi HTTP (chỉ đánh giá nhóm 2xx + HTML)"],
            ["6", "redirected_cross_domain", "WebDetector (cst = 0)", "1 nếu final_url đổi sang miền gốc eTLD+1 khác"],
            ["7", "typosquat_similarity", "WebDetector (+1) & MonotoneContent", "Độ tương đồng nhái thương hiệu trên host gốc và host đích"],
            ["8", "brand_title_mismatch", "WebDetector (+1) & MonotoneContent", "1 nếu tiêu đề mạo danh thương hiệu (không phải bài báo/tin tức)"],
            ["9", "has_password_form", "WebDetector (0) & MonotoneContent", "1 nếu trang chứa ô mật khẩu/OTP/thẻ (gồm cả input type='text' né tránh)"],
            ["10", "external_form_action", "WebDetector (+1) & MonotoneContent", "1 nếu form/fetch/XHR/sendBeacon gửi dữ liệu sang miền gốc khác"],
            ["11", "hidden_iframes", "WebDetector (+1)", "Số thẻ <iframe> ẩn/kích thước 0 (đã loại trừ Google Tag Manager)"],
            ["12–14", "hidden_css_hits, suspicious_js_count, title_length", "WebDetector (cst = 0)", "Số đoạn CSS ẩn, số mẫu JS làm rối mã (eval/atob...) và độ dài tiêu đề"],
            ["15", "html_length", "Loại khỏi WebDetector", "Loại bỏ hoàn toàn để triệt tiêu đường tắt kích thước trang HTML"],
            ["16–20", "num_forms, num_script_tags, external_resource_count, external_favicon, html_suspicious_kw_count", "WebDetector (cst = 0)", "Số lượng form, thẻ script, tài nguyên ngoài miền, favicon ngoài và từ khóa nhạy cảm trong HTML"],
        ],
        [9, 31, 22, 38], left_cols=4, font_size=8.8,
    )

    rb.h3("3.2.2. Mô hình WebDetector có ràng buộc đơn điệu và trọng số miền gốc")
    rb.body(
        "Để ngăn mô hình Tầng 2 học đường tắt theo thời gian thu thập và kích thước trang, WebDetector loại bỏ 4 cột "
        "(ssl_age_days, ssl_days_remaining, ssl_is_young, html_length) còn 17 đặc trưng ổn định, huấn luyện tổ hợp "
        "Soft Voting (trọng số 2 : 1 : 2) gồm RandomForest(300 cây), ExtraTrees(300 cây) và HistGradientBoosting có "
        "ràng buộc đơn điệu monotonic_cst (−1 cho ssl_valid_flag; +1 cho typosquat_similarity, brand_title_mismatch, "
        "external_form_action, hidden_iframes). Trọng số mẫu cân bằng đều cho mỗi miền gốc eTLD+1 trong từng lớp:"
    )
    rb.formula(
        "w_i = N_{y_i} / ( G_{y_i} · n_{root(h_i), y_i} )",
        "3.1",
        "Trong đó N_c là tổng số mẫu lớp c, G_c là số miền gốc duy nhất trong lớp c, và n_{g,c} là số mẫu thuộc miền gốc g trong lớp c.",
    )
    rb.body(
        f"Khi thiếu thông tin TLS (ssl_valid_flag < 0) hoặc khi cờ rủi ro nội dung cứng kích hoạt (brand_title_mismatch, "
        f"typosquat ≥ 0,76, hoặc form mật khẩu gửi ngoài), nhánh MonotoneContent (Công thức 1.4, chuẩn hóa prior 25%, "
        f"ràng buộc θ_j ≥ 0,35) đóng vai trò dự phòng/sàn rủi ro đơn điệu. Các hệ số học được là "
        f"[{', '.join(f_num(x, 3) for x in s['weak_tls_coefficients'])}], đẩy xác suất tăng đơn điệu từ "
        f"{f_pct(s['weak_tls_p2'][0])} (0 cờ) lên {f_pct(s['weak_tls_p2'][1])} (đủ 4 cờ), đảm bảo trang phishing nhái "
        f"giàu script không bị kéo điểm p₂ xuống thấp bất thường."
    )

    rb.h2("3.3. Bộ phận 3 — Tổng hợp Meta-Stacking và Chính sách Ra quyết định")
    rb.body(
        "Meta-Learner nhận vector 3 chiều v = [p₁, p₂, r_rule], chuẩn hóa StandardScaler và phân loại bằng "
        "LogisticRegression(C=1,0, class_weight={0: 1,0, 1: 2,0}) với trọng số root_domain_weights. Việc dùng tỷ trọng "
        "lớp {0: 1, 1: 2} thay cho 'balanced' (vốn nhân 9× trên dữ liệu 9:1 sau cắt trần) giúp giữ xác suất hiệu chuẩn "
        "tốt (ECE = 0,0421) và giảm báo nhầm mạnh. Phương trình Stacking chuẩn hóa thu được:"
    )
    rb.formula(
        f"P_stack(v) = σ( {f_num(mw['p1_url'])} · p̃₁ + {f_num(mw['p2_web_ml'])} · p̃₂ + {f_num(mw['rule_risk'])} · r̃_rule − {f_num(abs(mw['intercept']))} )",
        "3.2",
        f"Tỷ trọng đóng góp độ lớn hệ số: Tầng 1 URL ({f_num(mw['share_pct']['p1_url'],1)}%), Tầng 2 ML ({f_num(mw['share_pct']['p2_web_ml'],1)}%), Luật cứng ({f_num(mw['share_pct']['rule_risk'],1)}%).",
    )
    rb.body(
        "Sau khi tính P_stack, hàm combine_two_layers() áp dụng các luật bảo vệ hậu kiểm trên cả miền gốc lẫn miền đích "
        "final_url (khi thiếu TLS: 0,70·p₁ + 0,30·p₂; bảo toàn p₂ mạnh: max(score, p₂·min(1, 2p₂)); sàn 0,80 cho "
        "typosquat ≥ 0,99; sàn 0,60 cho form mật khẩu gửi ngoài; bảo toàn p₁ và r_rule trên shared free hosting). Cuối "
        "cùng, hàm verdict_level() ánh xạ thành 4 trạng thái rành mạch: unverified (thiếu HTTP 2xx/HTML), high "
        "(score ≥ τ), review (0,35 ≤ score < τ hoặc có mâu thuẫn L1/L2, r_rule ≥ 0,60, cảnh báo cứng, lỗi SSL) và low."
    )

    rb.h2("3.4. Bộ phận 4 — Tầng 3 Kiểm tra Sâu Có điều kiện (Visual + Semantic)")
    rb.body(
        "Mô-đun src/decision.py chỉ kích hoạt Tầng 3 ở chế độ Tự động (auto) khi có HTML hợp lệ và thỏa ít nhất một "
        "trong bốn lý do: (1) p₁ và p₂ nằm ở hai phía ngưỡng τ; (2) có dấu hiệu mạo danh thương hiệu/typosquatting; "
        "(3) phát hiện ô nhập mật khẩu/OTP/thẻ hoặc câu yêu cầu thông tin nhạy cảm; (4) điểm nền nằm trong vùng xem xét "
        "[0,35, τ) hoặc mức review. Trình dựng src/render_worker.py chạy Chromium sandbox ngoại tuyến (offline=True, "
        "CSP cấm gửi form/kết nối mạng), cài sẵn init script đóng băng toàn bộ hàm DOM/RegExp gốc dưới khóa ngẫu nhiên "
        "chống JS Prototype Pollution, và có bước đợi phụ +700ms để bắt trang phishing dựng giao diện trễ."
    )
    rb.body(
        f"Hai nhánh bằng chứng của Tầng 3 hoạt động song song: (1) Nhánh thị giác (src/visual.py) đối chiếu chữ ký nhị "
        f"phân logo (ngưỡng ≥ 0,90, tỷ lệ khung hình trong [0,78; 1,28]) và bố cục (≥ 0,96) với thư viện {len(brands)} "
        f"thương hiệu trong models/brand_signatures.json (chi tiết tại Bảng 3.3); (2) Nhánh ngữ nghĩa (src/layer3.py) "
        f"chạy MiniLM-L12-v2 ONNX INT8 trên tối đa 64 đoạn văn bản ưu tiên các đoạn chứa từ khóa gợi ý, đối chiếu cosine "
        f"giữa 6 câu neo rủi ro và 6 câu đối chứng an toàn (kích hoạt khi risk ≥ 0,64 và risk − neutral ≥ 0,04 hoặc 0,08, "
        f"loại trừ câu cảnh báo phòng chống lừa đảo), kết hợp luật direct_pressure() phủ toàn bộ 64.000 ký tự. Khi có ô "
        f"nhạy cảm kèm ít nhất một bằng chứng (ý định gấp, logo trên miền lạ hoặc form gửi ngoài), điểm được nâng lên "
        f"max(base, 0,80, p_fused) với p_fused tính từ models/layer3_fusion.json "
        f"(β = [{', '.join(f_num(c, 3) for c in l3f['coefficients'])}], b = {f_num(l3f['intercept'], 3)})."
    )
    vn_brands = {"vietcombank", "bidv", "vietinbank", "acb", "vpbank", "momo", "zalopay", "vneid"}
    rb.add_table(
        "Bảng 3.3. Thư viện chữ ký thị giác 14 thương hiệu Tầng 3 (models/brand_signatures.json)",
        ["Thương hiệu", "Nhóm", "URL tham chiếu chính thức", "Số logo", "Chữ ký bố cục"],
        [
            [
                bname,
                "Việt Nam" if bname in vn_brands else "Quốc tế",
                binfo["url"],
                str(len(binfo.get("logos", []))),
                "Có (32×24)" if binfo.get("layout") else "Logo chuyên biệt",
            ]
            for bname, binfo in brands.items()
        ],
        [18, 13, 39, 11, 19], left_cols=3, font_size=9.0,
        col_aligns=["L", "C", "L", "R", "C"],
    )

    rb.h2("3.5. Bộ phận 5 — Giải thích Cục bộ (XAI), Active Learning và Giao diện Ứng dụng")
    rb.body(
        "Ứng dụng Web Streamlit (app.py) cung cấp 4 chế độ kiểm tra (Tự động, Chỉ URL, Chỉ hai tầng, Luôn kiểm tra sâu) "
        "và 6 tab báo cáo động. Biểu đồ giải thích cục bộ (Local XAI) tách riêng nhóm đặc trưng chỉ tăng rủi ro "
        "(typosquat_similarity, has_ip_address, brand_in_subdomain_or_path, suspicious_tld...) luôn mang dấu dương đỏ "
        "c_f = min(3,5, v·s_f), còn các đặc trưng liên tục dùng z-score có hướng theo độ lệch chuẩn gộp đối xứng "
        "σ_pool = √((σ₀² + σ₁²)/2) quanh trung điểm (μ₀ + μ₁)/2, loại bỏ hoàn toàn hiện tượng đảo ngược dấu khi phương "
        "sai lớp độc hại lớn hơn lớp lành tính."
    )
    rb.body(
        "Về bảo mật vận hành và MLOps (src/feedback_pipeline.py): mọi tệp .joblib được kiểm tra chữ ký băm SHA-256 trong "
        "models/model_manifest.json trước khi giải tuần tự bằng safe_load_joblib(). Nhãn người dùng đóng góp từ Web UI "
        "được lưu nguyên tử vào data/feedback_urls.csv với trạng thái pending (không ghi đè kho seed Tranco), quản trị "
        "viên duyệt trực tiếp tại Tab 6 sang approved/rejected rồi chạy scripts/retrain_with_feedback.py để cập nhật mô "
        "hình. Toàn bộ ứng dụng còn được đóng gói bằng Dockerfile chạy Chromium dưới tài khoản không đặc quyền appuser."
    )
    rb.add_figure(FIG / "fig_ui_claucle_xai.png",
                  "Hình 3.2. Giao diện kiểm tra tên miền nhái claucle.com: cảnh báo Nguy cơ cao (80,0%) và biểu đồ XAI cục bộ hiển thị đúng hướng rủi ro đỏ cho typosquat_similarity", width_cm=15.2)
    rb.add_figure(FIG / "fig_ui_vietcombank_auto.png",
                  "Hình 3.3. Giao diện kiểm tra trang chính chủ vietcombank.com.vn ở chế độ Tự động: kết hợp hai tầng xác nhận Rủi ro thấp (2,2%)", width_cm=15.2)
    rb.add_figure(FIG / "fig_ui_tab6_benchmark.png",
                  "Hình 3.4. Tab 6 trên giao diện Streamlit hiển thị kết quả Benchmark định lượng Tầng 3, trạng thái toàn vẹn SHA-256 và hàng đợi phản hồi Active Learning", width_cm=15.2)

    # =========================================================================
    # CHƯƠNG 4: THỰC NGHIỆM VÀ ĐÁNH GIÁ MÔ HÌNH TẦNG 1 (URL)
    # =========================================================================
    rb.h1("CHƯƠNG 4: THỰC NGHIỆM VÀ ĐÁNH GIÁ MÔ HÌNH TẦNG 1 (URL)", page_break=True)

    rb.h2("4.1. Thiết kế thực nghiệm và môi trường chạy")
    rb.body(
        f"Toàn bộ thực nghiệm được thực thi tự động và tái lập hoàn toàn qua scripts/train_and_eval.py (thời gian chạy "
        f"trọn quy trình: {f_num(s['total_elapsed_sec'], 2)} giây, hạt giống ngẫu nhiên RANDOM_STATE = 42) trên môi trường "
        f"Python 3.13, Scikit-learn 1.9.1, NumPy 2.5.5, Pandas 3.1.1, Playwright 1.66.1 và ONNX Runtime 1.32.0. Mọi bộ "
        f"trích xuất đặc trưng (TF-IDF, Truncated SVD, StandardScaler) đều chỉ được fit bên trong tập huấn luyện của từng fold."
    )

    rb.h2("4.2. So sánh Chia ngẫu nhiên và Chia theo miền gốc qua 5-Fold CV")
    rb.body(
        f"Thí nghiệm 1 so sánh 4 thuật toán trên {f_int(rv['sample_size'])} URL sạch bất biến giao thức qua đủ 5-Fold CV "
        f"ở hai chế độ chia. Khi chia ngẫu nhiên (StratifiedKFold), tỷ lệ mẫu ở tập kiểm thử có tên miền trùng với tập "
        f"huấn luyện lên tới {f_num(rv['random_mean_host_overlap_pct'], 2)}%; ngược lại chế độ StratifiedGroupKFold theo "
        f"miền gốc eTLD+1 bảo đảm 0,0% trùng lặp. Kết quả tại Bảng 4.1 và Hình 4.1 chứng minh chia ngẫu nhiên làm thổi "
        f"phồng ảo F1 thêm 0,034–0,046 điểm, đồng thời khẳng định HistGradientBoosting vượt trội cả 3 thuật toán còn lại "
        f"ở chế độ không rò rỉ (F1 = 0,8665 ± 0,0058; ROC-AUC = 0,9548 ± 0,0029)."
    )
    rb.add_table(
        "Bảng 4.1. So sánh 4 thuật toán qua 5-Fold CV (Mean ± Std trên 60.000 URL bất biến giao thức)",
        ["Chế độ chia", "Thuật toán", "Accuracy", "Precision", "Recall", "F1-Score", "ROC-AUC", "Giây"],
        [
            [
                "Ngẫu nhiên" if r["Che_Do_Chia"].startswith("Random") else "Miền gốc (0%)",
                r["Thuat_Toan"].replace(" (150 cây)", ""),
                f_pm(r["Acc_Mean_Std"]), f_pm(r["Prec_Mean_Std"]),
                f_pm(r["Rec_Mean_Std"]), f_pm(r["F1_Mean_Std"]),
                f_pm(r["AUC_Mean_Std"]), f_num(r["Avg_Train_Sec"], 2),
            ]
            for r in rvh_rows
        ],
        [13, 18, 13, 13, 13, 13, 11, 6], left_cols=2, font_size=8.4,
    )
    rb.add_figure(EVAL / "01_random_vs_host_5fold.png",
                  "Hình 4.1. So sánh F1-Score (Mean ± Std qua 5-Fold) của 4 thuật toán giữa chia ngẫu nhiên và chia theo miền gốc", width_cm=15.0)

    rb.h2("4.3. Dò siêu tham số nội bộ và chọn ngưỡng trên tập Validation")
    rb.body(
        "Để tránh rò rỉ siêu tham số từ tập kiểm thử, 5 cấu hình HistGradientBoosting được đánh giá qua 3-Fold Group-CV "
        "nội bộ trên 50.000 mẫu tách từ tập huấn luyện (Bảng 4.2). Cấu hình đạt F1 cao nhất là HGB_shallow_lr0.10 "
        "(0,8608 ± 0,0077) được ghép Soft Voting với mô hình điều chuẩn mạnh hgb_reg. Tiếp theo, một lát cắt validation "
        "tách miền gốc nội bộ chọn ngưỡng tối ưu τ = 0,64 trong lưới [0,35; 0,65]."
    )
    rb.add_table(
        "Bảng 4.2. Kết quả dò siêu tham số HistGradientBoosting bằng 3-Fold Group-CV nội bộ",
        ["Cấu hình", "Tốc độ học", "Số lá tối đa", "Mẫu/lá", "L2", "GroupCV3 F1", "GroupCV3 Recall", "GroupCV3 AUC", "Giây"],
        [
            [
                r["Cau_Hinh"], f_num(r["learning_rate"], 2), r["max_leaf_nodes"],
                r["min_samples_leaf"], f_num(r["l2_reg"], 1),
                f_pm(r["GroupCV3_F1"]), f_pm(r["GroupCV3_Rec"]), f_pm(r["GroupCV3_AUC"]),
                f_num(r["Avg_Sec"], 2),
            ]
            for r in tune_rows
        ],
        [18, 8, 9, 7, 6, 15, 15, 15, 7], left_cols=1, font_size=8.6,
    )

    rb.h2("4.4. Hiệu năng Tầng 1 trên tập Unseen-Host độc lập (40.001 URL)")
    ci1 = l1["Bootstrap_95CI"]
    rb.body(
        f"Mô hình Tầng 1 hoàn chỉnh (huấn luyện trên {f_int(l1['Train_Rows'])} URL kèm 10% tăng cường query và "
        f"{f_int(l1['Extra_Reference_Hosts'])} host Tranco tham chiếu) được đánh giá trên tập kiểm thử độc lập gồm "
        f"{f_int(l1['Test_Rows'])} URL thuộc {f_int(l1['Test_Unique_Hosts'])} tên miền chưa từng xuất hiện (0% trùng "
        f"miền gốc). Ở ngưỡng τ = {f_num(l1['Tuned_Threshold'], 2)}, mô hình đạt Accuracy = {f_pct(l1['Accuracy'])} "
        f"(95% CI: {f_num(ci1['accuracy_ci95'][0])}–{f_num(ci1['accuracy_ci95'][1])}), Precision = {f_num(l1['Precision'])}, "
        f"Recall = {f_num(l1['Recall'])} (95% CI: {f_num(ci1['recall_ci95'][0])}–{f_num(ci1['recall_ci95'][1])}), "
        f"F1-Score = {f_num(l1['F1_Score'])} (95% CI: {f_num(ci1['f1_ci95'][0])}–{f_num(ci1['f1_ci95'][1])}), "
        f"ROC-AUC = {f_num(l1['ROC_AUC'])}, PR-AUC = {f_num(l1['PR_AUC'])}, Brier = {f_num(l1['Brier'])} và "
        f"ECE = {f_num(l1['ECE'])} (độ hiệu chuẩn xác suất rất tốt)."
    )
    rb.add_table(
        "Bảng 4.3. Ma trận nhầm lẫn của Tầng 1 trên 40.001 URL miền mới (ngưỡng τ = 0,64)",
        ["Nhãn thực tế", "Dự đoán Lành tính (0)", "Dự đoán Độc hại (1)", "Tổng cộng"],
        [
            ["Lành tính (y = 0)", f_int(l1["TN"]), f_int(l1["FP"]), f_int(l1["TN"] + l1["FP"])],
            ["Độc hại (y = 1)", f_int(l1["FN"]), f_int(l1["TP"]), f_int(l1["FN"] + l1["TP"])],
            ["Tổng cộng", f_int(l1["TN"] + l1["FN"]), f_int(l1["FP"] + l1["TP"]), f_int(l1["Test_Rows"])],
        ],
        [30, 24, 24, 22], left_cols=1, font_size=10.0,
    )
    rb.add_table(
        "Bảng 4.4. Tỷ lệ phân loại đúng theo 4 nhóm URL trên tập Unseen-Host (0% trùng miền gốc)",
        ["Nhóm URL", "Số mẫu Test", "Số host duy nhất", "Đoán đúng", "Đoán sai", "Tỷ lệ đúng (%)"],
        [
            [r["Nhom_URL"], f_int(r["So_Mau_Test"]), f_int(r["So_Host_Duy_Nhat"]),
             f_int(r["Doan_Dung"]), f_int(r["Doan_Sai"]), f_num(r["Ty_Le_Dung_Pct"], 2) + "%"]
            for r in l1_type_rows
        ],
        [20, 16, 18, 16, 14, 16], left_cols=1, font_size=9.8,
    )
    rb.add_figure(EVAL / "02_roc_and_cm_unseen_host.png",
                  "Hình 4.2. Đường cong ROC (0% trùng miền gốc) và ma trận nhầm lẫn của Tầng 1 (40.001 URL) và Stacking (1.762 web)", width_cm=15.5)

    rb.h2("4.5. Phân tích các trường hợp dự đoán sai tiêu biểu (Error Analysis)")
    rb.body(
        "Phân tích 30 mẫu sai có độ tự tin cực trị trong error_analysis.csv cho thấy hai nguyên nhân cốt lõi: "
        "(1) Ở nhóm báo nhầm FP (như londonfa.com, europeancheerunion.com, humphreys.edu đều có xác suất > 0,99), "
        "phần lớn mang cấu trúc đường dẫn index.php?option=com_content&view=article... của hệ quản trị nội dung Joomla — "
        "mẫu xuất hiện tới 33.882 lần trong lớp defacement của dữ liệu Kaggle cũ; (2) Ở nhóm bỏ sót FN (như sonnoli.com/?page_id=5 "
        "hay trang báo bị chèn mã defacement), chuỗi URL hoàn toàn giống trang tin/blog bình thường nên chỉ xét mặt chữ URL "
        "không thể nhận biết — đây chính là lý do khoa học cần tới Tầng 2 và Tầng 3."
    )
    rb.add_table(
        "Bảng 4.5. Một số ca phân loại sai điển hình của Tầng 1 trên tập Unseen-Host",
        ["Nhóm gốc", "Tên miền (ẩn đường dẫn dài)", "Nhãn", "Dự đoán", "Xác suất", "Loại lỗi"],
        [
            [
                r["sub_type"], r["host"], "Độc hại" if r["y"] == "1" else "Lành tính",
                "Độc hại" if r["pred"] == "1" else "Lành tính", f_pct(r["prob"]), r["Loai_Loi"],
            ]
            for idx, r in enumerate(err_rows) if idx in (0, 1, 2, 15, 16, 17)
        ],
        [15, 25, 13, 13, 12, 22], left_cols=2, font_size=9.0,
    )

    rb.h2("4.6. Kiểm thử Độ bền 6 kịch bản trên 4.000 URL miền mới")
    rb.body(
        "Bảng 4.6 và Hình 4.3 trình bày kết quả kiểm thử độ bền trên 4.000 URL chưa từng gặp dưới 6 biến thể. "
        "Nhờ chuẩn hóa Canonical URL, mô hình bất biến tuyệt đối (ΔF1 = 0,0000) khi đảo ngược giao thức http ↔ https và "
        "gần như bất biến khi đổi chữ hoa/thường + dấu gạch chéo cuối (ΔF1 = −0,0011). Đáng chú ý nhất, nhờ lọc tham số "
        "tracking và tăng cường 10% query augmentation trong huấn luyện, kịch bản tấn công né tránh chỉ nối query vô hại "
        "vào URL độc hại (kịch bản 6) không những không làm sụt Recall như phiên bản cũ (từng giảm 17,5%) mà đạt "
        "Recall = 87,28% và F1 = 0,9089 (ΔF1 = +0,0176)."
    )
    rb.add_table(
        "Bảng 4.6. Kết quả kiểm thử Độ bền 6 kịch bản trên 4.000 URL miền mới (ngưỡng τ = 0,64)",
        ["Kịch bản biến đổi", "Accuracy", "Precision", "Recall", "F1-Score", "Δ F1", "ROC-AUC"],
        [
            [
                r["Kich_Ban"], f_num(r["Accuracy"]), f_num(r["Precision"]),
                f_num(r["Recall"]), f_num(r["F1_Score"]),
                (("+" + f_num(r["Delta_F1"])) if float(r["Delta_F1"]) > 0 else ("−" + f_num(abs(float(r["Delta_F1"])))) if float(r["Delta_F1"]) < 0 else f_num(0.0)),
                f_num(r["ROC_AUC"]),
            ]
            for r in rob_rows
        ],
        [34, 11, 11, 11, 11, 11, 11], left_cols=1, font_size=9.2,
    )
    rb.add_figure(EVAL / "04_robustness_unseen_host.png",
                  "Hình 4.3. Độ bền F1-Score và Recall của Tầng 1 qua 6 kịch bản biến đổi và tấn công né tránh trên miền mới", width_cm=14.8)

    # =========================================================================
    # CHƯƠNG 5: THỰC NGHIỆM HỆ THỐNG ĐA TẦNG (TẦNG 2, STACKING, LIVE OOD & TẦNG 3)
    # =========================================================================
    rb.h1("CHƯƠNG 5: ĐÁNH GIÁ HỆ THỐNG ĐA TẦNG (TẦNG 2, STACKING, LIVE OOD VÀ TẦNG 3)", page_break=True)

    rb.h2("5.1. Phân bố dữ liệu web Tầng 2 sau khi làm sạch và cắt trần miền gốc")
    rb.body(
        f"Sau khi bổ sung các trang phishing HTTPS sống, trang lành tính tối giản/trang đăng nhập hợp pháp và cắt trần "
        f"≤ 5 mẫu mỗi miền gốc eTLD+1, tập web có HTTP 2xx và HTML hợp lệ gồm {f_int(l2m['n_total_oof_pages'])} trang "
        f"trải đều trên {f_int(l2m['n_unique_hosts'])} host và {f_int(dist[0]['root_domains'] + dist[1]['root_domains'])} "
        f"miền gốc độc lập (Bảng 5.1). Host độc hại lớn nhất chỉ còn tối đa {dist[1]['max_rows_host']}/{dist[1]['n']} "
        f"dòng (giảm từ 228/538 dòng trước đây) và trung vị HTML lớp độc hại đạt {f_int(dist[1]['median_html'])} byte."
    )
    rb.add_table(
        "Bảng 5.1. Phân bố dữ liệu web Tầng 2 có HTTP 2xx và HTML sau khi làm sạch và cắt trần",
        ["Nhãn", "Số trang", "Số host", "Miền gốc", "Max/host", "HTML trung vị", "HTML < 1.000", "TLS ≤ 30 ngày / Có TLS"],
        [
            [
                "Lành tính (0)" if d["label"] == 0 else "Độc hại (1)",
                f_int(d["n"]), f_int(d["hosts"]), f_int(d["root_domains"]),
                f_int(d["max_rows_host"]), f_int(d["median_html"]),
                f_int(d["short_html"]), f"{f_int(d['young'])} / {f_int(d['known_age'])}",
            ]
            for d in dist
        ],
        [14, 10, 10, 11, 10, 14, 13, 18], left_cols=1, font_size=9.2,
    )

    rb.h2("5.2. Kiểm định chéo 5-Fold theo miền gốc cho các mô hình Tầng 2")
    rb.body(
        "Bốn thuật toán Tầng 2 (bỏ 4 đặc trưng shortcut tuổi TLS và độ dài HTML, dùng trọng số root_domain_weights) "
        "được đánh giá bằng 5-Fold StratifiedGroupKFold theo miền gốc eTLD+1 (Bảng 5.2). Tổ hợp Ensemble Voting "
        "(RF + ET + HGB Monotone) đạt F1 cao nhất (0,5363 ± 0,0705; Accuracy 91,66% ± 0,78%; ROC-AUC 0,8780 ± 0,0178). "
        "Kết quả này phản ánh trung thực mức khó thực tế của bài toán phân loại trang web khi đã loại sạch rò rỉ subdomain "
        "và đường tắt kích thước HTML."
    )
    rb.add_table(
        "Bảng 5.2. Kết quả 5-Fold Root-Domain Group-CV của 4 mô hình Tầng 2 trên 1.762 trang web",
        ["Thuật toán Tầng 2", "GroupCV5 Accuracy", "GroupCV5 Recall", "GroupCV5 F1", "GroupCV5 ROC-AUC"],
        [
            [r["Thuat_Toan"], f_pm(r["GroupCV5_Acc"]), f_pm(r["GroupCV5_Rec"]),
             f_pm(r["GroupCV5_F1"]), f_pm(r["GroupCV5_AUC"])]
            for r in l2_cv_rows
        ],
        [28, 18, 18, 18, 18], left_cols=1, font_size=9.5,
    )

    rb.h2("5.3. Đánh giá Ablation Nested 5-Fold Stacking và Kiểm định McNemar")
    rb.body(
        f"Bảng 5.3 và Hình 5.1 so sánh công bằng 5 cấu hình trên toàn bộ {f_int(l2m['n_total_oof_pages'])} dự đoán ngoài "
        f"mẫu (Nested 5-Fold Group-OOF, ngưỡng 0,50, 0% trùng miền gốc). Stacking Meta-Learner kết hợp hài hòa cả Tầng 1 "
        f"({f_num(mw['share_pct']['p1_url'],1)}%), Tầng 2 ({f_num(mw['share_pct']['p2_web_ml'],1)}%) và Luật bảo mật "
        f"({f_num(mw['share_pct']['rule_risk'],1)}%), đạt Accuracy = 94,49%, Precision = 74,84%, Recall = 66,67%, "
        f"F1 = 0,7052 (vượt +0,3009 so với chỉ Tầng 1, +0,1631 so với chỉ Tầng 2 và +0,0785 so với trung bình 50/50), "
        f"đồng thời đạt độ hiệu chuẩn tốt nhất (Brier = 0,0461; ECE = 0,0421)."
    )
    rb.add_table(
        "Bảng 5.3. So sánh Ablation 5 cấu hình trên 1.762 web sống (Nested 5-Fold Root-Domain Group-OOF)",
        ["Cấu hình", "Accuracy", "Precision", "Recall", "F1-Score", "ROC-AUC", "Brier", "ECE", "FP", "FN"],
        [
            [
                name, f_num(r["Accuracy"]), f_num(r["Precision"]), f_num(r["Recall"]),
                f_num(r["F1_Score"]), f_num(r["ROC_AUC"]), f_num(r["Brier"]), f_num(r["ECE"]),
                r["FP"], r["FN"],
            ]
            for name, r in zip(
                ["1. Chỉ Luật cứng", "2. Chỉ Tầng 1 (URL)", "3. Chỉ Tầng 2 (Web ML)", "4. Trung bình 50/50", "5. Stacking Meta-Learner"],
                ab_rows,
            )
        ],
        [24, 9, 9, 8, 9, 9, 8, 8, 8, 8], left_cols=1, font_size=8.6,
    )
    rb.add_figure(EVAL / "03_zero_leakage_5fold_ablation.png",
                  "Hình 5.1. So sánh F1-Score và ROC-AUC giữa 5 cấu hình trên 1.762 web sống (Nested 5-Fold Group-OOF)", width_cm=15.0)

    mc1, mc2, mc3 = l2m["mcnemar_stacking_vs_l1"], l2m["mcnemar_stacking_vs_l2"], l2m["mcnemar_stacking_vs_avg"]
    rb.add_table(
        "Bảng 5.4. Kết quả kiểm định McNemar xác nhận sự vượt trội có ý nghĩa thống kê của Stacking",
        ["Phép so sánh", "Chỉ Stacking đúng (b)", "Chỉ đối chứng đúng (c)", "Thống kê χ²", "Giá trị p", "Kết luận (α = 0,05)"],
        [
            ["Stacking vs Chỉ Tầng 1 (URL)", str(mc1["a_better"]), str(mc1["b_better"]), f_num(mc1["chi2"], 2), f_sci_vi(mc1["p_value"]), "Vượt trội rất mạnh (p < 10⁻⁵⁹)"],
            ["Stacking vs Chỉ Tầng 2 (Web)", str(mc2["a_better"]), str(mc2["b_better"]), f_num(mc2["chi2"], 2), f_sci_vi(mc2["p_value"]), "Vượt trội có ý nghĩa (p < 10⁻⁶)"],
            ["Stacking vs Trung bình 50/50", str(mc3["a_better"]), str(mc3["b_better"]), f_num(mc3["chi2"], 2), f_sci_vi(mc3["p_value"]), "Vượt trội có ý nghĩa (p < 10⁻⁹)"],
        ],
        [24, 15, 16, 13, 12, 20], left_cols=1, font_size=9.0,
    )
    rb.add_figure(FIG / "fig_5_2_threshold_tradeoff.png",
                  "Hình 5.2. Đường cong đánh đổi Báo nhầm (FP), Bỏ sót (FN) và F1-Score theo ngưỡng quyết định trên điểm Stacking", width_cm=14.6)

    rb.h2("5.4. Kiểm chứng Thực tế Ngoài đời (Live OOD trên 88 URL sống)")
    m1_l, mf_l = live["layer1_only_metrics"], live["full_system_metrics"]
    rb.body(
        f"Để kiểm chứng khả năng vận hành thực tế trên Internet, hệ thống quét trực tiếp {live['n_live_ood']} URL mới "
        f"tinh ({live['n_benign']} trang lành tính Việt Nam & quốc tế + {live['n_malicious']} URL lừa đảo sống từ "
        f"OpenPhish, 0% trùng host với mọi kho dữ liệu, có bật chuyển hướng an toàn, ngưỡng τ = {f_num(live['threshold_used'], 2)}). "
        f"Kết quả tại Bảng 5.5 và Hình 5.3A cho thấy việc kết hợp Tầng 2 + Stacking nâng Accuracy từ {f_pct(m1_l['Accuracy'])} "
        f"lên {f_pct(mf_l['Accuracy'])} (+5,68%), Precision từ {f_pct(m1_l['Precision'])} lên {f_pct(mf_l['Precision'])}, "
        f"F1 từ {f_num(m1_l['F1_Score'])} lên {f_num(mf_l['F1_Score'])} (95% CI: {f_num(live['bootstrap_95ci_full']['f1_ci95'][0])}–"
        f"{f_num(live['bootstrap_95ci_full']['f1_ci95'][1])}), ROC-AUC từ {f_num(m1_l['ROC_AUC'])} lên {f_num(mf_l['ROC_AUC'])}, "
        f"và giảm 80% số báo nhầm (FP giảm từ {m1_l['FP']} xuống chỉ còn {mf_l['FP']})."
    )
    rb.add_table(
        "Bảng 5.5. Kết quả kiểm chứng Thực tế Ngoài đời (Live OOD, n = 88 URL sống, 0% trùng mọi tập)",
        ["Phạm vi đánh giá", "Accuracy", "Precision", "Recall", "F1-Score", "ROC-AUC", "Brier", "FP", "FN"],
        [
            ["Chỉ Tầng 1 (URL)", f_pct(m1_l["Accuracy"]), f_num(m1_l["Precision"]), f_num(m1_l["Recall"]),
             f_num(m1_l["F1_Score"]), f_num(m1_l["ROC_AUC"]), f_num(m1_l["Brier"]), str(m1_l["FP"]), str(m1_l["FN"])],
            ["Toàn hệ thống (L1 + L2 + Stacking)", f_pct(mf_l["Accuracy"]), f_num(mf_l["Precision"]), f_num(mf_l["Recall"]),
             f_num(mf_l["F1_Score"]), f_num(mf_l["ROC_AUC"]), f_num(mf_l["Brier"]), str(mf_l["FP"]), str(mf_l["FN"])],
        ],
        [30, 10, 10, 9, 10, 10, 9, 6, 6], left_cols=1, font_size=9.2,
    )

    rb.h2("5.5. Đánh giá Định lượng Chế độ Tự động có Tầng 3 (Chromium + MiniLM)")
    s2, a3 = l3b["static_2layer_metrics"], l3b["auto_3layer_metrics"]
    rb.body(
        f"Bộ benchmark scripts/eval_layer3_benchmark.py đánh giá trực tiếp chế độ Tự động có Tầng 3 trên {l3b['n_cases']} "
        f"kịch bản đa dạng (12 trang lành tính gồm hướng dẫn phòng chống lừa đảo, trang tin ngân hàng, trang login hợp pháp; "
        f"và 12 trang phishing gồm yêu cầu OTP/thẻ tiếng Việt & Anh, phishing dựng DOM trễ setTimeout 700ms, JS Prototype "
        f"Pollution ghi đè querySelectorAll/innerText, ô mật khẩu type='text' và yêu cầu ẩn giữa trang dài). Kết quả tại "
        f"Bảng 5.6 và Hình 5.3B cho thấy Tầng 3 chỉ kích hoạt chọn lọc trên {f_num(l3b['layer3_trigger_rate_pct'], 1)}% "
        f"số ca (độ trễ trung vị {f_num(l3b['median_latency_ms'], 1)} ms), nhưng đã nâng Recall từ {f_pct(s2['Recall'])} "
        f"lên tuyệt đối {f_pct(a3['Recall'])} (12/12 mẫu độc hại, FN = 0), F1 tăng từ {f_num(s2['F1_Score'])} lên "
        f"{f_num(a3['F1_Score'])} mà không phát sinh thêm báo nhầm (FP giữ nguyên 5). Bảng 5.7 minh họa chi tiết 6 kịch bản "
        f"tiêu biểu cho thấy Tầng 3 vừa giữ an toàn cho bài cảnh báo phòng chống lừa đảo, vừa phát hiện kịp thời các trang "
        f"phishing tinh vi mà hai tầng tĩnh bỏ sót."
    )
    rb.add_table(
        "Bảng 5.6. So sánh Chỉ hai tầng (Static) và Chế độ Tự động có Tầng 3 trên 24 kịch bản kiểm chứng",
        ["Chế độ vận hành", "Accuracy", "Precision", "Recall", "F1-Score", "TP", "TN", "FP", "FN"],
        [
            ["Chỉ hai tầng (Static — không dựng trang)", f_pct(s2["Accuracy"]), f_num(s2["Precision"]),
             f_num(s2["Recall"]), f_num(s2["F1_Score"]), str(s2["TP"]), str(s2["TN"]), str(s2["FP"]), str(s2["FN"])],
            ["Tự động 3 tầng (Chromium + Visual + MiniLM)", f_pct(a3["Accuracy"]), f_num(a3["Precision"]),
             f_num(a3["Recall"]), f_num(a3["F1_Score"]), str(a3["TP"]), str(a3["TN"]), str(a3["FP"]), str(a3["FN"])],
        ],
        [36, 10, 10, 10, 10, 6, 6, 6, 6], left_cols=1, font_size=9.2,
    )
    showcase_ids = {"B02", "B07", "P03", "P05", "P06", "P11"}
    case_desc = {
        "B02": "Trang cảnh báo phòng chống lừa đảo tiếng Việt (không nâng điểm sai)",
        "B07": "Trang thương mại điện tử có /purchase (biên từ không khớp nhầm 'chase')",
        "P03": "Phishing nhận thưởng yêu cầu số thẻ & OTP tiếng Việt (Tầng 3 cứu bỏ sót)",
        "P05": "Phishing tấn công JS Prototype Pollution ghi đè querySelectorAll/innerText",
        "P06": "Phishing né tránh bằng ô nhập mật khẩu type='text' đặt tên pwd/mật khẩu",
        "P11": "Phishing giấu form nhạy cảm & lời thúc ép ở giữa trang dài (Tầng 3 cứu bỏ sót)",
    }
    rb.add_table(
        "Bảng 5.7. Chi tiết 6 kịch bản tiêu biểu trong bộ Benchmark 24 ca Tầng 3",
        ["Mã ca", "Mô tả kịch bản kiểm chứng", "Nhãn", "2 Tầng", "Tự động 3 Tầng", "Chạy T3", "Độ trễ (ms)"],
        [
            [
                r["case_id"],
                case_desc[r["case_id"]],
                "Độc hại" if r["y_true"] == "1" else "Lành tính",
                f_pct(r["score_static_2layer"], 1),
                f_pct(r["score_auto_3layer"], 1),
                "Có" if r["layer3_triggered"] == "True" else "Không",
                f_num(r["elapsed_ms"], 1),
            ]
            for r in l3_bench_rows if r["case_id"] in showcase_ids
        ],
        [8, 40, 10, 10, 12, 9, 11], left_cols=2, font_size=8.8,
        col_aligns=["C", "L", "C", "R", "R", "C", "R"],
    )
    rb.add_figure(FIG / "fig_5_1_live_ood_and_l3.png",
                  "Hình 5.3. Hiệu năng kiểm chứng thực tế Live OOD (n = 88 URL sống, trái) và Benchmark định lượng Tầng 3 (n = 24 kịch bản, phải)", width_cm=15.4)

    rb.h2("5.6. Kiểm chứng an toàn, tính nhất quán và kiểm thử tự động")
    rb.body(
        "Toàn bộ hệ thống được kiểm chứng bằng 6 tệp kiểm thử tự động (58 ca unit & integration test trong thư mục tests/), "
        "đạt tỷ lệ PASS 100% (0 lỗi) trên tất cả các nhóm kiểm tra: tính bất biến giao thức & UTM (sai lệch xác suất "
        "tối đa 0,00000000), chặn IPv6 dual-stack và cổng phi web, ghim IP qua redirect, kho chứng chỉ certifi CA, tính "
        "đơn điệu của MonotoneContent và WebDetector (trang tĩnh sạch p₂ = 0,2409 so với trang phishing nhái giàu script "
        "p₂ = 0,5917), chống Prototype Pollution & dựng DOM trễ ở Tầng 3, phát hiện sửa trộm mô hình qua SHA-256 "
        "manifest và vòng đời duyệt phản hồi pending → approved."
    )

    # =========================================================================
    # KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN
    # =========================================================================
    rb.h1("KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN", page_break=True)
    rb.h2("1. Kết quả đạt được")
    rb.bullet("Về phương pháp luận và độ chính xác: ",
              "Hoàn thiện hệ thống phát hiện URL độc hại đa tầng web-evidence-v4 tách hoàn toàn theo miền gốc eTLD+1 (0% rò rỉ dữ liệu). Tầng 1 đạt Accuracy 90,69%, Precision 94,27%, F1 0,8863, ROC-AUC 0,9694 trên 40.001 URL miền mới và kháng né tránh query padding. Meta-Stacker đạt Accuracy 94,49%, F1 0,7052 trên 1.762 web sạch đã cắt trần, vượt có ý nghĩa thống kê (p < 10⁻⁶) trước mọi baseline. Kiểm chứng thực tế Live OOD (88 URL sống) đạt Accuracy 86,36% với chỉ 1 báo nhầm, và Benchmark Tầng 3 đạt Recall 100% (12/12).")
    rb.bullet("Về kỹ thuật an ninh và hoàn thiện sản phẩm: ",
              "Phòng thủ triệt để SSRF (DNS dual-stack + ghim IP + lọc cổng web), khắc phục lỗi CA Windows bằng certifi, chống JS Prototype Pollution & DOM trễ trong Chromium Sandbox, kiểm tra toàn vẹn mô hình SHA-256, mở rộng 14 chữ ký thương hiệu (8 thương hiệu Việt Nam), hoàn thiện biểu đồ XAI cục bộ đúng chiều, vòng lặp phản hồi Active Learning trên Web Streamlit và đóng gói Dockerfile sẵn sàng triển khai.")

    rb.h2("2. Hạn chế khách quan")
    rb.bullet("Di sản dữ liệu lịch sử Tầng 1: ",
              "Một phần mẫu defacement trong bộ Kaggle gốc (giai đoạn 2012–2016) chứa nhiều URL Joomla (index.php?option=com_), vẫn là nguyên nhân chính gây ra một số ca báo nhầm ở mức độ tự tin cao trên các trang Joomla sạch.")
    rb.bullet("Quy mô lớp độc hại sống ở Tầng 2: ",
              "Do liên kết phishing thực tế có vòng đời rất ngắn (nhiều trang trả 403/404 chỉ sau vài giờ), số mẫu phishing sống có HTML đầy đủ sau cắt trần hiện là 174 mẫu (tỷ lệ ~1:9 so với lành tính).")
    rb.bullet("Kỹ thuật đối chiếu hình ảnh Tầng 3: ",
              "Chữ ký nhị phân 24×16 tuy gọn nhẹ nhưng nhạy cảm hơn với thay đổi chế độ tối (dark mode) hoặc nền phức tạp so với các bộ nhúng hình ảnh học sâu; ngoài ra các trang chặn bot (HTTP 403/Cloudflare Challenge) không thể đọc HTML tĩnh.")

    rb.h2("3. Hướng phát triển")
    rb.bullet("Mở rộng kho dữ liệu sống định kỳ: ",
              "Vận hành tự động scripts/curate_layer2_data.py và vòng lặp duyệt Active Learning (retrain_with_feedback.py) để nâng lớp phishing sống lên 500+ miền gốc và thay thế dần các URL Joomla cũ trong tập huấn luyện Tầng 1.")
    rb.bullet("Nâng cấp nhận diện thị giác Tầng 3: ",
              "Chuyển đổi hoặc kết hợp chữ ký nhị phân với DCT Perceptual Hash (pHash) hoặc mô hình nhúng thị giác nhẹ (MobileNet/CLIP ONNX) và hợp nhất trực tiếp đặc trưng thị giác/ngữ nghĩa vào mô hình học máy đa phương thức đầu cuối.")
    rb.bullet("Triển khai dịch vụ mở rộng: ",
              "Cung cấp REST API (FastAPI) song song tiện ích mở rộng trình duyệt (Browser Extension) và chạy worker Tầng 3 trong cụm container tách biệt hoàn toàn với máy chủ ứng dụng.")

    # =========================================================================
    # DANH MỤC TÀI LIỆU THAM KHẢO
    # =========================================================================
    rb.h1("DANH MỤC TÀI LIỆU THAM KHẢO", page_break=True)
    refs = [
        "[1] T. Berners-Lee, R. Fielding, and L. Masinter, \"Uniform Resource Identifier (URI): Generic Syntax,\" RFC 3986, IETF, 2005.",
        "[2] Mozilla Foundation, \"Public Suffix List (PSL),\" https://publicsuffix.org/, truy cập tháng 12/2026.",
        "[3] L. Breiman, \"Random Forests,\" Machine Learning, vol. 45, no. 1, pp. 5–32, 2001.",
        "[4] P. Geurts, D. Ernst, and L. Wehenkel, \"Extremely Randomized Trees,\" Machine Learning, vol. 63, no. 1, pp. 3–42, 2006.",
        "[5] J. H. Friedman, \"Greedy Function Approximation: A Gradient Boosting Machine,\" Annals of Statistics, vol. 29, no. 5, pp. 1189–1232, 2001.",
        "[6] G. Ke et al., \"LightGBM: A Highly Efficient Gradient Boosting Decision Tree,\" Advances in Neural Information Processing Systems (NeurIPS), vol. 30, 2017.",
        "[7] D. H. Wolpert, \"Stacked Generalization,\" Neural Networks, vol. 5, no. 2, pp. 241–259, 1992.",
        "[8] F. Pedregosa et al., \"Scikit-learn: Machine Learning in Python,\" Journal of Machine Learning Research, vol. 12, pp. 2825–2830, 2011.",
        "[9] N. Reimers and I. Gurevych, \"Making Monolingual Sentence Embeddings Multilingual using Knowledge Distillation,\" EMNLP, 2020 (paraphrase-multilingual-MiniLM-L12-v2).",
        "[10] C. Guo, G. Pleiss, Y. Sun, and K. Q. Weinberger, \"On Calibration of Modern Neural Networks,\" ICML, pp. 1321–1330, 2017.",
        "[11] Q. McNemar, \"Note on the sampling error of the difference between correlated proportions or percentages,\" Psychometrika, vol. 12, no. 2, pp. 153–157, 1947.",
        "[12] V. Le Pochat, T. Van Goethem, S. Tajalizadehkhoob, M. Korczyński, and W. Joosen, \"Tranco: A Research-Oriented Top Sites Ranking Hardened Against Manipulation,\" NDSS, 2019.",
        "[13] OWASP Foundation, \"Server-Side Request Forgery (SSRF) Prevention Cheat Sheet,\" OWASP Cheat Sheet Series, 2025.",
        "[14] OpenPhish Community Feed, https://openphish.com/, và bộ dữ liệu công khai Kaggle Malicious URLs / Phishing Site URLs.",
    ]
    for ref in refs:
        p = doc.add_paragraph(style="Normal")
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Cm(0.9)
        p.paragraph_format.first_line_indent = Cm(-0.9)
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(ref)
        set_run_font(r, size=12.0, color=DARK)

    # =========================================================================
    # PHỤ LỤC
    # =========================================================================
    rb.h1("PHỤ LỤC: CẤU TRÚC MÃ NGUỒN, TOÀN VẸN MÔ HÌNH VÀ HƯỚNG DẪN TÁI LẬP", page_break=True)

    rb.h2("A. Tổ chức mã nguồn và kho lưu trữ GitHub")
    rb.body(
        "Toàn bộ mã nguồn, bộ kiểm thử 58 ca, dữ liệu, mô hình đã ký SHA-256, tài liệu đặc tả thuật toán và Dockerfile "
        "được lưu trữ công khai tại: https://github.com/truongvananh2110-del/do_an_hoc_may (commit mới nhất đã kiểm thử 58/58 PASS)."
    )
    rb.add_table(
        "Bảng A.1. Cấu trúc tổ chức mô-đun mã nguồn của hệ thống",
        ["Đường dẫn tệp", "Vai trò chức năng chính"],
        [
            ["app.py", "Ứng dụng Web Streamlit (4 chế độ kiểm tra, biểu đồ XAI cục bộ, 6 tab thực nghiệm & duyệt phản hồi)"],
            ["src/features.py", "Chuẩn hóa Canonical URL, tách miền gốc PSL eTLD+1, 23 đặc trưng Lexical, phát hiện Homoglyph & biên từ thương hiệu"],
            ["src/evidence_models.py", "Lớp URLDetector, WebDetector (monotonic_cst), MonotoneContent (L-BFGS-B) và root_domain_weights()"],
            ["src/layer2_inspector.py", "Thanh tra DNS dual-stack, ghim IP chống SSRF, TLS với certifi CA, HTML/JS tĩnh, Stacking và verdict_level()"],
            ["src/decision.py", "Bộ định tuyến kích hoạt Tầng 3 có điều kiện (deep_check_reasons & decide)"],
            ["src/render_worker.py", "Tiến trình Chromium ngoại tuyến sandbox, CSP nghiêm ngặt, hook đóng băng DOM chống Prototype Pollution"],
            ["src/visual.py & src/layer3.py", "Đối chiếu chữ ký hình ảnh 14 thương hiệu, MiniLM ONNX INT8, luật direct_pressure() và tổng hợp Tầng 3"],
            ["src/feedback_pipeline.py", "Quản trị hàng đợi phản hồi (pending/approved/rejected) và xác thực toàn vẹn SHA-256 cho tệp .joblib"],
            ["scripts/train_and_eval.py", "Quy trình huấn luyện và đánh giá đầy đủ 5 thí nghiệm không rò rỉ theo miền gốc eTLD+1"],
            ["scripts/curate_layer2_data.py", "Thu thập dữ liệu web sống an toàn và cắt trần tối đa 5 mẫu/miền gốc cho layer2_dataset.csv"],
            ["scripts/retrain_with_feedback.py", "Pipeline tái huấn luyện Active Learning (chế độ nhanh Tầng 2/Stacker hoặc --full toàn hệ thống)"],
            ["scripts/build_brand_signatures.py", "Tạo và cập nhật thư viện chữ ký hình ảnh 14 thương hiệu (models/brand_signatures.json)"],
            ["scripts/eval_layer3_benchmark.py", "Bộ benchmark định lượng 24 kịch bản so sánh Chỉ 2 tầng vs Tự động 3 tầng"],
            ["tests/ (6 tệp, 58 tests)", "Kiểm thử tự động hồi quy bảo mật, parser, mô hình .joblib, MiniLM, Playwright và vòng lặp phản hồi"],
            ["Dockerfile", "Đóng gói chạy ứng dụng & Chromium cách ly bằng tài khoản không đặc quyền appuser"],
        ],
        [34, 66], left_cols=2, font_size=9.2,
    )

    rb.h2("B. Chữ ký toàn vẹn SHA-256 của các mô hình đang triển khai")
    rb.add_table(
        "Bảng A.2. Bảng kiểm tra toàn vẹn SHA-256 trong models/model_manifest.json",
        ["Tệp mô hình", "Dung lượng (byte)", "Mã băm SHA-256 (32 ký tự đầu)"],
        [
            [fname, f_int(info["size_bytes"]), info["sha256"][:32] + "…"]
            for fname, info in manifest["files"].items()
        ],
        [32, 24, 44], left_cols=1, font_size=9.5,
        col_aligns=["L", "R", "L"], mono_cols={2},
    )

    rb.h2("C. Hướng dẫn cài đặt, kiểm thử và tái lập nhanh")
    rb.code_block(
        "Lệnh PowerShell thiết lập, kiểm thử và chạy giao diện Web trên Windows",
        [
            "git clone https://github.com/truongvananh2110-del/do_an_hoc_may.git",
            "cd do_an_hoc_may",
            "python -m venv .venv",
            ".\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt",
            ".\\.venv\\Scripts\\python.exe -B scripts/setup_layer3.py",
            ".\\.venv\\Scripts\\python.exe -B -m unittest -v",
            ".\\.venv\\Scripts\\python.exe -B -m streamlit run app.py --server.address=127.0.0.1",
        ],
    )

    # Fill dotted-tab PAGEREF listing for Danh mục Hình ảnh & Danh mục Bảng
    for cap, bm_name in rb.figures_index:
        add_dotted_index_line(lof_placeholder, cap, bm_name)
    lof_placeholder._element.getparent().remove(lof_placeholder._element)

    for cap, bm_name in rb.tables_index:
        add_dotted_index_line(lot_placeholder, cap, bm_name)
    lot_placeholder._element.getparent().remove(lot_placeholder._element)

    doc.save(OUT_MAIN)
    pruned = prune_unused_media(OUT_MAIN)
    shutil.copy2(OUT_MAIN, OUT_DOCS)
    print(f"Built formal report: {OUT_MAIN} ({OUT_MAIN.stat().st_size / (1024*1024):.2f} MB) | Pruned unused media: {pruned}")
    print(f"Copied to docs/    : {OUT_DOCS}")
    print(f"Total figures embedded: {len(rb.figures_index)} | Total tables: {len(rb.tables_index)}")


if __name__ == "__main__":
    build_report()
