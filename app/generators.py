from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from google import genai
from google.genai import types
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PptInches, Pt as PptPt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.config import DATA_DIR, get_settings

GENERATED_DIR = DATA_DIR.parent / "generated"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)
GENERATED_REGISTRY = DATA_DIR / "generated.json"

KIND_META = {
    "pdf": {"ext": ".pdf", "mime": "application/pdf", "label": "PDF Document"},
    "docx": {
        "ext": ".docx",
        "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "label": "Word Document",
    },
    "xlsx": {
        "ext": ".xlsx",
        "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "label": "Excel Spreadsheet",
    },
    "pptx": {
        "ext": ".pptx",
        "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "label": "PowerPoint Presentation",
    },
    "image": {"ext": ".png", "mime": "image/png", "label": "Generated Image"},
}


def load_generated_registry() -> Dict[str, Dict[str, Any]]:
    if not GENERATED_REGISTRY.exists():
        return {}
    try:
        return json.loads(GENERATED_REGISTRY.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_generated_registry(reg: Dict[str, Dict[str, Any]]) -> None:
    GENERATED_REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")


def _safe_slug(title: str, fallback: str = "neuron_file") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (title or "").strip()).strip("_").lower()
    return (slug[:45] or fallback)


def _xml_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def extract_json_object(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    # Strip markdown code fences if present
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # Fallback: find outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        obj = json.loads(text[start : end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("The AI did not return valid structured JSON for file creation.")


def extract_requested_page_count(user_request: str) -> Optional[int]:
    """Detect requested page/slide count from English or Hinglish prompts (clamped 1..40)."""
    text = (user_request or "").lower()
    patterns = [
        r"\b(\d{1,2})\s*[- ]?\s*(?:pages?|pgs?|pg|panna|panne|slides?|sheets?)\b",
        r"\b(?:of|with|about|around|min|minimum|at\s+least|exact|exactly)\s+(\d{1,2})\s*(?:pages?|pgs?|slides?)\b",
        r"\b(\d{1,2})\s*(?:page|pg|slide)\s*(?:ka|ki|ke|wala|wali)\b",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 40:
                return n
    return None


def build_spec_prompt(kind: str, user_request: str, language_label: str, target_count: Optional[int] = None) -> str:
    if target_count is None:
        target_count = extract_requested_page_count(user_request)

    if kind == "pdf" or kind == "docx":
        if target_count:
            # Generate richly filled content that naturally fills ~N real pages without artificial half-empty page breaks!
            target_sections = max(target_count, int(round(target_count * 1.4)))
            count_rule = (
                f"- **CRITICAL FULL-PAGE DENSITY REQUIREMENT**: The user asked for **{target_count} FULL, dense pages** (NO blank half-pages!). "
                f"Generate rich, textbook-quality content with **at least {min(target_sections, 8)} deep sections in this batch** (each section ~350–450 words: "
                "3–4 detailed explanatory paragraphs + 6–8 substantive bullet points + a concrete `code` snippet if technical + a rich 4–6 row `table` + a short `tip` exam/key takeaway). "
                "Write genuinely helpful, detailed examples — never short 1-line placeholders!"
            )
            page_break_line = ""
        else:
            count_rule = "- Include 5 to 8 rich, genuinely useful sections with real explanations, examples, bullets, and tables where helpful."
            page_break_line = ""
        return f"""Create a rich, accurate, textbook-quality document specification for the user's request.
Return ONLY valid JSON (no markdown fences, no commentary) matching this exact schema:
{{
  "title": "Document Title",
  "subtitle": "Short subtitle or author/date line",
  "filename": "short_snake_case_name",
{page_break_line}  "sections": [
    {{
      "heading": "Section Heading",
      "paragraphs": ["Detailed paragraph 1 (3-5 sentences).", "Detailed paragraph 2 with clear real-world example."],
      "bullets": ["Detailed point 1", "Detailed point 2", "Detailed point 3", "Detailed point 4"],
      "code": "optional short code example (plain string, use \\n for newlines)",
      "table": {{
        "headers": ["Col 1", "Col 2"],
        "rows": [["Val 1", "Val 2"], ["Val 3", "Val 4"]]
      }},
      "tip": "Optional 1-2 sentence exam tip or key takeaway"
    }}
  ],
  "summary": "1-2 friendly sentences explaining what was created"
}}
Rules:
- Omit "table", "code", or "tip" only when genuinely not relevant for that section.
{count_rule}
- Write prose in {language_label} (keep JSON keys in English). Note: for PDF non-Latin scripts may show boxes if fonts lack glyphs, so prefer clean English or Roman-script Hinglish for PDF when possible unless asked otherwise.
- User request: {user_request}"""

    if kind == "xlsx":
        return f"""Create a polished, accurate Excel workbook specification for the user's request.
Return ONLY valid JSON (no markdown fences, no commentary) matching this exact schema:
{{
  "title": "Workbook Title",
  "filename": "short_snake_case_name",
  "sheets": [
    {{
      "name": "SheetName",
      "headers": ["Item", "Category", "Quantity", "Unit Price", "Total"],
      "rows": [
        ["Notebook", "Study", 3, 120, "=C2*D2"],
        ["Pen Pack", "Study", 2, 80, "=C3*D3"]
      ],
      "totals_row": ["TOTAL", "", "=SUM(C2:C3)", "", "=SUM(E2:E3)"]
    }}
  ],
  "summary": "1-2 friendly sentences explaining the spreadsheet and formulas included"
}}
Rules:
- Row 1 is the header row; data rows start at row 2! Double-check every Excel formula reference (like `=SUM(E2:E11)` or `=C2*D2`) so ranges are 100% accurate.
- Use actual numbers (not strings with currency symbols) in numeric cells so Excel formulas work cleanly!
- Limit sheet names to <= 31 characters with no special chars (`:`, `\\`, `/`, `?`, `*`, `[`, `]`).
- Include 1 to 3 genuinely helpful sheets with realistic, useful rows (8–20 rows if appropriate).
- User request: {user_request}"""

    if kind == "pptx":
        if target_count:
            content_slides = max(1, target_count - 1)  # +1 cover title slide = exact target_count total slides!
            slide_rule = (
                f"- **CRITICAL SLIDE COUNT REQUIREMENT**: The user explicitly asked for **{target_count} slides/pages**. "
                f"Because 1 cover title slide is added automatically, you MUST include **EXACTLY {content_slides} slides** in the `slides` array "
                f"(so total deck size = {target_count} slides). Do NOT return fewer than {content_slides} slides!"
            )
        else:
            slide_rule = "- Include 6 to 9 well-paced slides (Overview/Agenda, core ideas, examples/data, challenges/tips, Key Takeaways / Conclusion)."
        return f"""Create an engaging, modern PowerPoint slide deck specification for the user's request.
Return ONLY valid JSON (no markdown fences, no commentary) matching this exact schema:
{{
  "title": "Presentation Title",
  "subtitle": "Short engaging subtitle",
  "filename": "short_snake_case_name",
  "slides": [
    {{
      "title": "Slide Title",
      "bullets": ["Crisp bullet 1 (max 15 words)", "Crisp bullet 2", "Crisp bullet 3", "Crisp bullet 4"],
      "notes": "Helpful speaker notes for this slide"
    }}
  ],
  "summary": "1-2 friendly sentences summarizing the presentation"
}}
Rules:
{slide_rule}
- Keep every bullet punchy and presentation-ready (not giant essays).
- Write slide text in {language_label} (keep JSON keys in English).
- User request: {user_request}"""

    raise ValueError(f"Unsupported spec kind: {kind}")


# ---------------------------------------------------------------------------
# PDF Generator (ReportLab)
# ---------------------------------------------------------------------------
def create_pdf_file(spec: Dict[str, Any], out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=0.72 * inch,
        rightMargin=0.72 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title=str(spec.get("title") or "NEURON AI Document"),
        author="NEURON AI",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "NeuronTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=29,
        textColor=colors.HexColor("#ffffff"),
        alignment=0,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "NeuronSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#cbd5e1"),
        alignment=0,
    )
    h2_style = ParagraphStyle(
        "NeuronH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=14,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "NeuronBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.2,
        leading=15,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    )
    bullet_style = ParagraphStyle(
        "NeuronBullet",
        parent=body_style,
        leftIndent=6,
        spaceAfter=3,
    )

    story: List[Any] = []

    # Styled hero banner
    title_text = _xml_escape(spec.get("title") or "NEURON AI Document")
    subtitle_text = _xml_escape(spec.get("subtitle") or "Created with NEURON AI")
    banner_content = [[Paragraph(title_text, title_style)], [Paragraph(subtitle_text, subtitle_style)]]
    banner = Table(banner_content, colWidths=[doc.width])
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                ("LINEBELOW", (0, -1), (-1, -1), 3.5, colors.HexColor("#22d3ee")),
                ("LEFTPADDING", (0, 0), (-1, -1), 18),
                ("RIGHTPADDING", (0, 0), (-1, -1), 18),
                ("TOPPADDING", (0, 0), (0, 0), 18),
                ("BOTTOMPADDING", (0, 0), (0, 0), 2),
                ("TOPPADDING", (0, 1), (0, 1), 2),
                ("BOTTOMPADDING", (0, 1), (0, 1), 16),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 14))

    page_break_each = bool(spec.get("page_break_each"))
    sections_list = list(spec.get("sections") or [])
    for s_idx, sec in enumerate(sections_list):
        if page_break_each and s_idx > 0:
            story.append(PageBreak())
        heading = str(sec.get("heading") or "").strip()
        if heading:
            story.append(Paragraph(_xml_escape(heading), h2_style))
            story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#22d3ee"), spaceAfter=7))

        for para in sec.get("paragraphs") or []:
            p = str(para or "").strip()
            if p:
                story.append(Paragraph(_xml_escape(p), body_style))

        bullets = [str(b or "").strip() for b in (sec.get("bullets") or []) if str(b or "").strip()]
        if bullets:
            items = [ListItem(Paragraph(_xml_escape(b), bullet_style), leftIndent=14) for b in bullets]
            story.append(ListFlowable(items, bulletType="bullet", start="•", bulletColor=colors.HexColor("#0284c7")))
            story.append(Spacer(1, 5))

        code_txt = str(sec.get("code") or "").strip()
        if code_txt:
            code_style = ParagraphStyle(
                "NeuronCode",
                parent=body_style,
                fontName="Courier",
                fontSize=8.6,
                leading=12,
                textColor=colors.HexColor("#0f172a"),
                spaceAfter=0,
            )
            code_html = _xml_escape(code_txt).replace("\n", "<br/>").replace("  ", "&nbsp;&nbsp;")
            code_tbl = Table([[Paragraph(code_html, code_style)]], colWidths=[doc.width])
            code_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#0f172a")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.append(Spacer(1, 4))
            story.append(code_tbl)
            story.append(Spacer(1, 6))

        tbl = sec.get("table")
        if isinstance(tbl, dict) and tbl.get("headers"):
            headers = [str(h) for h in tbl["headers"]]
            rows = tbl.get("rows") or []
            data = [[Paragraph(f"<b>{_xml_escape(h)}</b>", ParagraphStyle("TH", parent=body_style, textColor=colors.white, fontSize=9.2)) for h in headers]]
            for r in rows:
                data.append([
                    Paragraph(_xml_escape(r[ci] if ci < len(r) else ""), ParagraphStyle("TD", parent=body_style, fontSize=9.0, spaceAfter=0))
                    for ci in range(len(headers))
                ])
            col_w = doc.width / max(len(headers), 1)
            rl_table = Table(data, colWidths=[col_w] * len(headers), repeatRows=1)
            rl_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f8fafc"), colors.white]),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(Spacer(1, 5))
            story.append(rl_table)
            story.append(Spacer(1, 7))

        tip_txt = str(sec.get("tip") or "").strip()
        if tip_txt:
            tip_style = ParagraphStyle(
                "NeuronTip", parent=body_style, fontSize=9.2, leading=13.5, textColor=colors.HexColor("#0f172a"), spaceAfter=0
            )
            tip_tbl = Table([[Paragraph(f"<b>Key Takeaway / Exam Tip:</b> {_xml_escape(tip_txt)}", tip_style)]], colWidths=[doc.width])
            tip_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ecfeff")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#0891b2")),
                        ("LEFTPADDING", (0, 0), (-1, -1), 10),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story.append(Spacer(1, 4))
            story.append(tip_tbl)
            story.append(Spacer(1, 8))

    def _draw_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(0.72 * inch, 0.42 * inch, "Generated by NEURON AI")
        canvas.drawRightString(A4[0] - 0.72 * inch, 0.42 * inch, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)


# ---------------------------------------------------------------------------
# Word Generator (python-docx)
# ---------------------------------------------------------------------------
def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def create_docx_file(spec: Dict[str, Any], out_path: Path) -> None:
    doc = DocxDocument()

    # Margins
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.8)
        section.right_margin = Inches(0.8)

    # Title Banner Table
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = banner.cell(0, 0)
    _set_cell_bg(cell, "0F172A")
    tp = cell.paragraphs[0]
    tp.paragraph_format.space_before = Pt(10)
    tp.paragraph_format.space_after = Pt(4)
    trun = tp.add_run(str(spec.get("title") or "NEURON AI Document"))
    trun.bold = True
    trun.font.size = Pt(22)
    trun.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    sp = cell.add_paragraph()
    sp.paragraph_format.space_after = Pt(10)
    srun = sp.add_run(str(spec.get("subtitle") or "Created with NEURON AI"))
    srun.font.size = Pt(10.5)
    srun.font.color.rgb = RGBColor(0x22, 0xD3, 0xEE)

    doc.add_paragraph()

    page_break_each = bool(spec.get("page_break_each"))
    sections_list = list(spec.get("sections") or [])
    for s_idx, sec in enumerate(sections_list):
        if page_break_each and s_idx > 0:
            doc.add_page_break()
        heading = str(sec.get("heading") or "").strip()
        if heading:
            hp = doc.add_heading(heading, level=1)
            for run in hp.runs:
                run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                run.font.size = Pt(14.5)
            # Subtle bottom border on heading
            pPr = hp._p.get_or_add_pPr()
            pBdr = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "8")
            bottom.set(qn("w:space"), "3")
            bottom.set(qn("w:color"), "22D3EE")
            pBdr.append(bottom)
            pPr.append(pBdr)

        for para in sec.get("paragraphs") or []:
            p_txt = str(para or "").strip()
            if p_txt:
                p = doc.add_paragraph(p_txt)
                p.paragraph_format.space_after = Pt(6)
                for r in p.runs:
                    r.font.size = Pt(10.5)

        for b in sec.get("bullets") or []:
            b_txt = str(b or "").strip()
            if b_txt:
                bp = doc.add_paragraph(b_txt, style="List Bullet")
                bp.paragraph_format.space_after = Pt(2)
                for r in bp.runs:
                    r.font.size = Pt(10.2)

        code_txt = str(sec.get("code") or "").strip()
        if code_txt:
            ct = doc.add_table(rows=1, cols=1)
            cc = ct.cell(0, 0)
            _set_cell_bg(cc, "F1F5F9")
            cp = cc.paragraphs[0]
            cp.paragraph_format.space_before = Pt(4)
            cp.paragraph_format.space_after = Pt(4)
            cr = cp.add_run(code_txt)
            cr.font.name = "Courier New"
            cr.font.size = Pt(9)

        tip_txt = str(sec.get("tip") or "").strip()
        if tip_txt:
            tt = doc.add_table(rows=1, cols=1)
            tc = tt.cell(0, 0)
            _set_cell_bg(tc, "ECFEFF")
            tp2 = tc.paragraphs[0]
            tr_b = tp2.add_run("Key Takeaway / Exam Tip: ")
            tr_b.bold = True
            tr_b.font.size = Pt(9.5)
            tr_t = tp2.add_run(tip_txt)
            tr_t.font.size = Pt(9.5)

        tbl = sec.get("table")
        if isinstance(tbl, dict) and tbl.get("headers"):
            headers = [str(h) for h in tbl["headers"]]
            rows = tbl.get("rows") or []
            wt = doc.add_table(rows=1 + len(rows), cols=len(headers))
            wt.alignment = WD_TABLE_ALIGNMENT.CENTER
            wt.style = "Table Grid"
            for ci, h in enumerate(headers):
                hc = wt.cell(0, ci)
                _set_cell_bg(hc, "1E293B")
                hp = hc.paragraphs[0]
                hr = hp.add_run(h)
                hr.bold = True
                hr.font.size = Pt(9.5)
                hr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            for ri, row in enumerate(rows, start=1):
                bg = "F8FAFC" if ri % 2 == 1 else "FFFFFF"
                for ci in range(len(headers)):
                    dc = wt.cell(ri, ci)
                    _set_cell_bg(dc, bg)
                    dp = dc.paragraphs[0]
                    val = str(row[ci]) if ci < len(row) else ""
                    dr = dp.add_run(val)
                    dr.font.size = Pt(9.2)
            doc.add_paragraph()

    # Footer
    footer_p = doc.sections[0].footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer_p.add_run("Generated by NEURON AI")
    fr.font.size = Pt(8.5)
    fr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    doc.save(str(out_path))


# ---------------------------------------------------------------------------
# Excel Generator (openpyxl with real formulas!)
# ---------------------------------------------------------------------------
def _clean_sheet_title(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[:\\/?*\[\]]+", " ", str(name or fallback)).strip()
    return (cleaned[:31] or fallback)


def create_xlsx_file(spec: Dict[str, Any], out_path: Path) -> None:
    wb = Workbook()
    # Remove default blank sheet
    wb.remove(wb.active)

    sheets = spec.get("sheets") or []
    if not sheets:
        sheets = [{"name": "Data", "headers": ["Item", "Value"], "rows": [["Sample", 1]]}]

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    zebra_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    total_fill = PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10.5, color="0F172A")
    total_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    thin_side = Side(border_style="thin", color="CBD5E1")
    double_bottom = Side(border_style="medium", color="0284C7")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    total_border = Border(left=thin_side, right=thin_side, top=double_bottom, bottom=double_bottom)

    used_titles = set()
    for si, sh in enumerate(sheets, start=1):
        base_title = _clean_sheet_title(sh.get("name"), f"Sheet{si}")
        title = base_title
        n = 2
        while title in used_titles:
            title = f"{base_title[:27]}_{n}"
            n += 1
        used_titles.add(title)

        ws = wb.create_sheet(title=title)
        headers = [str(h) for h in (sh.get("headers") or [])]
        rows = sh.get("rows") or []
        totals_row = sh.get("totals_row")

        if headers:
            for ci, h in enumerate(headers, start=1):
                c = ws.cell(row=1, column=ci, value=h)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c.border = border
            ws.row_dimensions[1].height = 24
            ws.freeze_panes = "A2"

        for ri, row in enumerate(rows, start=2):
            for ci in range(1, max(len(headers), len(row)) + 1):
                val = row[ci - 1] if ci - 1 < len(row) else ""
                c = ws.cell(row=ri, column=ci, value=val)
                c.font = body_font
                c.border = border
                if ri % 2 == 1:
                    c.fill = zebra_fill
                if isinstance(val, (int, float)) or (isinstance(val, str) and val.startswith("=")):
                    c.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        last_data_row = 1 + len(rows)
        if totals_row and isinstance(totals_row, list):
            tr_idx = last_data_row + 1
            for ci in range(1, max(len(headers), len(totals_row)) + 1):
                val = totals_row[ci - 1] if ci - 1 < len(totals_row) else ""
                c = ws.cell(row=tr_idx, column=ci, value=val)
                c.fill = total_fill
                c.font = total_font
                c.border = total_border
                if isinstance(val, (int, float)) or (isinstance(val, str) and val.startswith("=")):
                    c.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    c.alignment = Alignment(horizontal="left", vertical="center")
            ws.row_dimensions[tr_idx].height = 22

        if headers and last_data_row >= 2:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{last_data_row}"

        # Auto-fit column widths
        for ci in range(1, ws.max_column + 1):
            max_len = 10
            for r in range(1, min(ws.max_row + 1, 200)):
                v = ws.cell(row=r, column=ci).value
                if v is None:
                    continue
                s = str(v)
                if s.startswith("="):
                    max_len = max(max_len, 14)
                else:
                    max_len = max(max_len, min(len(s), 44))
            ws.column_dimensions[get_column_letter(ci)].width = max_len + 4

    wb.save(str(out_path))


# ---------------------------------------------------------------------------
# PowerPoint Generator (python-pptx — 16:9 Modern Theme)
# ---------------------------------------------------------------------------
def create_pptx_file(spec: Dict[str, Any], out_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = PptInches(13.333)
    prs.slide_height = PptInches(7.5)
    blank = prs.slide_layouts[6]

    navy = PptRGB(0x0B, 0x12, 0x20)
    panel = PptRGB(0x11, 0x1C, 0x33)
    cyan = PptRGB(0x22, 0xD3, 0xEE)
    indigo = PptRGB(0x81, 0x8C, 0xF8)
    white = PptRGB(0xF8, 0xFA, 0xFC)
    muted = PptRGB(0x94, 0xA3, 0xB8)

    def _set_bg(slide, color):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = color

    # Slide 1: Hero Title Slide
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, navy)

    accent = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptInches(0), PptInches(0), PptInches(0.28), PptInches(7.5))
    accent.fill.solid()
    accent.fill.fore_color.rgb = cyan
    accent.line.fill.background()

    stripe = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptInches(1.1), PptInches(2.2), PptInches(1.3), PptInches(0.08))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = indigo
    stripe.line.fill.background()

    tb = s1.shapes.add_textbox(PptInches(1.1), PptInches(2.45), PptInches(11.2), PptInches(2.0))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(spec.get("title") or "NEURON AI Presentation")
    p.font.size = PptPt(44)
    p.font.bold = True
    p.font.color.rgb = white

    stb = s1.shapes.add_textbox(PptInches(1.1), PptInches(4.5), PptInches(10.5), PptInches(1.1))
    stf = stb.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = str(spec.get("subtitle") or "Created with NEURON AI")
    sp.font.size = PptPt(20)
    sp.font.color.rgb = muted

    ft = s1.shapes.add_textbox(PptInches(1.1), PptInches(6.65), PptInches(5), PptInches(0.4))
    fp = ft.text_frame.paragraphs[0]
    fp.text = "NEURON AI"
    fp.font.size = PptPt(12)
    fp.font.bold = True
    fp.font.color.rgb = cyan

    # Content Slides
    slides = spec.get("slides") or []
    for idx, sl in enumerate(slides, start=2):
        slide = prs.slides.add_slide(blank)
        _set_bg(slide, navy)

        top_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptInches(0), PptInches(0), PptInches(13.333), PptInches(0.1))
        top_bar.fill.solid()
        top_bar.fill.fore_color.rgb = cyan
        top_bar.line.fill.background()

        title_box = slide.shapes.add_textbox(PptInches(0.85), PptInches(0.55), PptInches(11.6), PptInches(0.9))
        ttf = title_box.text_frame
        ttf.word_wrap = True
        tp = ttf.paragraphs[0]
        tp.text = str(sl.get("title") or f"Slide {idx - 1}")
        tp.font.size = PptPt(30)
        tp.font.bold = True
        tp.font.color.rgb = white

        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptInches(0.85), PptInches(1.65), PptInches(11.6), PptInches(4.9))
        card.fill.solid()
        card.fill.fore_color.rgb = panel
        card.line.color.rgb = PptRGB(0x1E, 0x29, 0x3B)

        b_box = slide.shapes.add_textbox(PptInches(1.25), PptInches(2.0), PptInches(10.8), PptInches(4.2))
        btf = b_box.text_frame
        btf.word_wrap = True
        bullets = [str(b or "").strip() for b in (sl.get("bullets") or []) if str(b or "").strip()]
        for bi, btxt in enumerate(bullets):
            bp = btf.paragraphs[0] if bi == 0 else btf.add_paragraph()
            bp.text = f"▸  {btxt}"
            bp.font.size = PptPt(20)
            bp.font.color.rgb = white
            bp.space_after = PptPt(16)

        foot = slide.shapes.add_textbox(PptInches(0.85), PptInches(6.9), PptInches(8), PptInches(0.35))
        fpp = foot.text_frame.paragraphs[0]
        fpp.text = "Generated by NEURON AI"
        fpp.font.size = PptPt(10)
        fpp.font.color.rgb = muted

        num_box = slide.shapes.add_textbox(PptInches(11.6), PptInches(6.9), PptInches(0.9), PptInches(0.35))
        np_ = num_box.text_frame.paragraphs[0]
        np_.alignment = PP_ALIGN.RIGHT
        np_.text = f"{idx}/{len(slides) + 1}"
        np_.font.size = PptPt(10)
        np_.font.color.rgb = cyan

        notes_text = str(sl.get("notes") or "").strip()
        if notes_text:
            slide.notes_slide.notes_text_frame.text = notes_text

    prs.save(str(out_path))


# ---------------------------------------------------------------------------
# AI Image Generator (Free Cloudflare FLUX.1 Schnell + Gemini fallback)
# ---------------------------------------------------------------------------
def _generate_via_cloudflare(prompt: str, out_path: Path, account_id: str, api_token: str) -> Tuple[str, str]:
    import base64
    import io
    import httpx
    from PIL import Image

    model_id = "@cf/black-forest-labs/flux-1-schnell"
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_id}"
    headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=45.0) as client:
        r = client.post(url, headers=headers, json={"prompt": prompt, "steps": 4})
        if r.status_code >= 400:
            raise RuntimeError(f"Cloudflare Workers AI HTTP {r.status_code}: {r.text[:240]}")
        data = r.json()

    if not data.get("success", True):
        raise RuntimeError(f"Cloudflare Workers AI error: {data.get('errors')}")

    b64_img = ((data.get("result") or {}).get("image") or "").strip()
    if not b64_img:
        raise RuntimeError("Cloudflare Workers AI did not return image bytes.")

    raw_bytes = base64.b64decode(b64_img)
    # Normalize to crisp PNG so extension & MIME type always match
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img.save(str(out_path), format="PNG", optimize=True)
    return "flux-1-schnell", "cloudflare"


def create_image_file(prompt: str, out_path: Path) -> Tuple[str, str]:
    settings = get_settings()
    cf_account = settings.get("CF_ACCOUNT_ID", "").strip()
    cf_token = settings.get("CF_API_TOKEN", "").strip()

    # 1) Best free option: Cloudflare Workers AI (FLUX.1 Schnell — no credit card, ~200 free images/day)
    if cf_account and cf_token:
        return _generate_via_cloudflare(prompt, out_path, cf_account, cf_token)

    # 2) Fallback: Gemini / Imagen (works once billing/Google AI Pro/Ultra credits are linked)
    api_key = settings.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "To generate free AI images, add your free Cloudflare Workers AI Account ID + API Token in Settings "
            "(no credit card needed, ~200 FLUX images/day!)."
        )

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=45000))

    # Discover image-capable models exposed to this key
    imagen_models: List[str] = []
    gemini_image_models: List[str] = []
    try:
        for m in client.models.list():
            name = (getattr(m, "name", "") or "").replace("models/", "")
            low = name.lower()
            if "imagen" in low:
                imagen_models.append(name)
            elif "gemini" in low and "image" in low:
                gemini_image_models.append(name)
    except Exception:
        pass

    imagen_models = sorted(set(imagen_models), reverse=True)
    gemini_image_models = sorted(set(gemini_image_models), reverse=True)

    errors: List[str] = []

    # 1) Try native Gemini multimodal image-output models
    for model_name in gemini_image_models[:3]:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
            )
            for cand in (getattr(resp, "candidates", None) or []):
                content = getattr(cand, "content", None)
                for part in (getattr(content, "parts", None) or []):
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        out_path.write_bytes(inline.data)
                        return model_name, "gemini"
        except Exception as e:
            errors.append(f"{model_name}: {str(e)[:180]}")

    # 2) Try Imagen models
    for model_name in imagen_models[:3]:
        try:
            resp = client.models.generate_images(
                model=model_name,
                prompt=prompt,
                config=types.GenerateImagesConfig(number_of_images=1, output_mime_type="image/png"),
            )
            imgs = getattr(resp, "generated_images", None) or []
            if imgs and getattr(imgs[0], "image", None) and getattr(imgs[0].image, "image_bytes", None):
                out_path.write_bytes(imgs[0].image.image_bytes)
                return model_name, "gemini"
        except Exception as e:
            errors.append(f"{model_name}: {str(e)[:180]}")

    if any("429" in err or "quota" in err.lower() or "billing" in err.lower() for err in errors):
        raise RuntimeError(
            "Gemini's free tier limits AI image generation to 0. For **100% FREE images (no credit card, ~200/day!)**, "
            "open **API Keys & Settings** and add a free **Cloudflare Workers AI** Account ID + API Token (FLUX.1 Schnell) — "
            "OR link your Google AI Pro/Ultra credits in AI Studio Billing!"
        )
    if not imagen_models and not gemini_image_models:
        raise RuntimeError(
            "No image generation models available on your Gemini key. Add a free **Cloudflare Workers AI** Account ID + Token in Settings for FLUX.1 Schnell!"
        )
    raise RuntimeError("Could not generate image: " + " | ".join(errors[:2]))


def register_generated_file(
    kind: str,
    title: str,
    filename: str,
    stored_path: Path,
    summary: str = "",
    owner: Optional[str] = None,
) -> Dict[str, Any]:
    from app.db import db_insert_generated

    gen_id = uuid.uuid4().hex[:12]
    meta = KIND_META[kind]
    entry: Dict[str, Any] = {
        "id": gen_id,
        "owner": owner,
        "kind": kind,
        "label": meta["label"],
        "title": title,
        "filename": filename,
        "mime_type": meta["mime"],
        "stored_path": str(stored_path),
        "size_bytes": stored_path.stat().st_size if stored_path.exists() else 0,
        "summary": summary,
        "created_at": int(time.time()),
        "download_url": f"/api/generated/{gen_id}/download",
        "view_url": f"/api/generated/{gen_id}/view" if kind == "image" else None,
    }
    db_insert_generated(entry, owner=owner)
    return {k: v for k, v in entry.items() if k != "stored_path"}


# ---------------------------------------------------------------------------
# Natural-language creation detector (English + Hinglish!)
# ---------------------------------------------------------------------------
def detect_creation_intent(message: str) -> Optional[str]:
    low = (message or "").lower().strip()
    if not low or len(low) < 3:
        return None

    # Ignore pure questions asking how/about/read/summarize
    if re.search(r"\b(summarize|summary|explain|read|analyze|what is in|from this|attached)\b", low):
        if not re.search(r"\b(create|generate|make|build|design|draw|export|convert|turn|save|banao|bana do|banana)\b", low):
            return None

    # Direct short conversion requests without an explicit verb (e.g. "into a pdf", "as ppt", "pdf me", "iska pdf")
    short_target = (
        re.search(r"^\s*(?:convert\s+(?:this|it)\s+)?(?:into|as|in|to)\s+(?:a\s+|an\s+)?(pdf|ppt|pptx|excel|xlsx|word|docx)\s*(?:file|doc|document|format)?[.!?]*\s*$", low)
        or re.search(r"\b(pdf|ppt|pptx|excel|xlsx|word|docx)\s+(?:me|mein|format|version|download)\b", low)
        or re.search(r"\b(?:iska|iske|is|ye|yeh)\s+(pdf|ppt|pptx|excel|xlsx|word|docx)\b", low)
        or re.search(r"^\s*(pdf|ppt|pptx|excel|xlsx|word|docx)\s*(?:please|pls|plz)?\s*[.!?]*\s*$", low)
    )
    if short_target:
        tok = short_target.group(1)
        if tok in ("ppt", "pptx"):
            return "pptx"
        if tok in ("excel", "xlsx"):
            return "xlsx"
        if tok in ("word", "docx"):
            return "docx"
        if tok == "pdf":
            return "pdf"

    has_verb = bool(
        re.search(
            r"\b(create|generate|make|build|design|draw|prepare|export|write|convert|turn|put|save|download|give|send|"
            r"banao|bana\s*do|banado|bana\s*de|banade|bna\s*do|bnado|bnao|tayar|taiyar|"
            r"kar\s*do|kardo|kar\s*de|karde|de\s*do|dedo|chahiye)\b",
            low,
        )
    )
    if not has_verb:
        return None

    if re.search(r"\b(ppt|pptx|powerpoint|presentation|slide\s*deck|slides)\b", low):
        return "pptx"
    if re.search(r"\b(excel|xlsx|spreadsheet|workbook|excel\s*sheet|budget\s*sheet|marksheet)\b", low):
        return "xlsx"
    if re.search(r"\b(pdf|pdf\s*file|pdf\s*document|resume\s*pdf)\b", low):
        return "pdf"
    if re.search(r"\b(word|docx|word\s*file|word\s*doc|word\s*document)\b", low):
        return "docx"
    if re.search(r"\b(image|photo|picture|pic|poster|logo|wallpaper|illustration|artwork|drawing|tasveer)\b", low):
        return "image"
    return None
