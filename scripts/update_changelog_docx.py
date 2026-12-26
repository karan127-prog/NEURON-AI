from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DOCX = REPO_ROOT / "docs" / "NEURON_AI_CHANGELOG.docx"
IST = timezone(timedelta(hours=5, minutes=30))

BLACK = RGBColor(0x11, 0x11, 0x11)
DARK = RGBColor(0x26, 0x26, 0x26)
MUTED = RGBColor(0x66, 0x66, 0x66)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=80, bottom=80, left=110, right=110) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders(table, border_color="D4D4D4") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E5E5E5"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def _add_page_number(paragraph) -> None:
    run = paragraph.add_run("Page ")
    run.font.size = Pt(8.5)
    run.font.color.rgb = MUTED
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    paragraph._p.append(fld)
    run2 = paragraph.add_run(" of ")
    run2.font.size = Pt(8.5)
    run2.font.color.rgb = MUTED
    fld2 = OxmlElement("w:fldSimple")
    fld2.set(qn("w:instr"), "NUMPAGES")
    paragraph._p.append(fld2)


def _get_app_version() -> str:
    main_py = (REPO_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', main_py, flags=re.M)
    return m.group(1) if m else "unknown"


def _get_commits() -> list[dict[str, str]]:
    res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "log", "--reverse", "--format=%h|%ai|%s"],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
    )
    commits = []
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        sha, ai, subject = parts[0].strip(), parts[1].strip(), parts[2].strip()
        # Parse "2026-12-25 01:06:22 +0530"
        dt = datetime.strptime(ai, "%Y-%m-%d %H:%M:%S %z").astimezone(IST)
        m_ver = re.search(r"\bv(\d+\.\d+\.\d+)\b", subject, flags=re.I)
        ver = f"v{m_ver.group(1)}" if m_ver else "—"
        # Clean conventional-commit prefix for crisp description while preserving full meaning
        desc = re.sub(r"^(?:feat|fix|chore|docs)\((?:v?\d+\.\d+\.\d+|release)\)\s*:\s*", "", subject, flags=re.I)
        desc = re.sub(r"^v\d+\.\d+\.\d+\s*:\s*", "", desc, flags=re.I)
        desc = re.sub(r"^(?:feat|fix|chore|docs|auth)\s*:\s*", "", desc, flags=re.I)
        desc = desc[:1].upper() + desc[1:] if desc else subject
        commits.append(
            {
                "sha": sha,
                "date_key": dt.strftime("%Y-%m-%d"),
                "date_label": dt.strftime("%d %B %Y"),
                "time_ist": dt.strftime("%I:%M %p"),
                "version": ver,
                "subject": subject,
                "desc": desc,
            }
        )
    return commits


def build_changelog_docx(extra_copy_path: pathlib.Path | None = None) -> pathlib.Path:
    commits = _get_commits()
    app_ver = _get_app_version()
    now_ist = datetime.now(IST).strftime("%d %B %Y, %I:%M %p IST")

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.65)
        section.bottom_margin = Inches(0.65)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)
        footer_p = section.footer.paragraphs[0]
        footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_f = footer_p.add_run("NEURON AI · Official Update Log · Created by Karan Kumar   |   ")
        r_f.font.name = "Calibri"
        r_f.font.size = Pt(8.5)
        r_f.font.color.rgb = MUTED
        _add_page_number(footer_p)

    # Normal style
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(9.5)
    normal_style.font.color.rgb = DARK

    # Dark monochrome header banner
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bcell = banner.cell(0, 0)
    _set_cell_bg(bcell, "111111")
    _set_cell_margins(bcell, top=220, bottom=220, left=260, right=260)
    bp = bcell.paragraphs[0]
    bp.paragraph_format.space_before = Pt(0)
    bp.paragraph_format.space_after = Pt(4)
    rt = bp.add_run("NEURON AI — Official Update & Changelog")
    rt.font.name = "Calibri"
    rt.font.size = Pt(20)
    rt.font.bold = True
    rt.font.color.rgb = WHITE
    bp2 = bcell.add_paragraph()
    bp2.paragraph_format.space_before = Pt(0)
    bp2.paragraph_format.space_after = Pt(0)
    rs = bp2.add_run(f"Complete chronological record of every release, feature & fix  ·  Current Version: v{app_ver}")
    rs.font.name = "Calibri"
    rs.font.size = Pt(10)
    rs.font.color.rgb = RGBColor(0xD4, 0xD4, 0xD4)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Metadata Summary Grid
    meta_rows = [
        ("Creator", "Karan Kumar (B.Tech CSE, Raffles University · Rewari, Haryana)"),
        ("Launch Date", "25 December 2026 (01:06 AM IST)"),
        ("Current Live Version", f"v{app_ver}"),
        ("Total Recorded Updates", f"{len(commits)} commits"),
        ("Last Synced", now_ist),
        ("Live App URL", "https://neuron-ai-5c2w.onrender.com"),
        ("GitHub Repository", "https://github.com/karan127-prog/NEURON-AI"),
        ("Creator Portfolio", "https://portfolio-d8mv.onrender.com/"),
    ]
    mtbl = doc.add_table(rows=len(meta_rows), cols=2)
    mtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(mtbl, "CCCCCC")
    for idx, (k, v) in enumerate(meta_rows):
        c0, c1 = mtbl.rows[idx].cells
        c0.width = Inches(2.05)
        c1.width = Inches(5.15)
        bg = "F7F7F7" if idx % 2 == 0 else "FFFFFF"
        _set_cell_bg(c0, bg)
        _set_cell_bg(c1, bg)
        _set_cell_margins(c0, top=60, bottom=60, left=100, right=80)
        _set_cell_margins(c1, top=60, bottom=60, left=80, right=100)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(0)
        rk = p0.add_run(k)
        rk.font.bold = True
        rk.font.size = Pt(9.2)
        rk.font.color.rgb = BLACK
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(0)
        rv = p1.add_run(v)
        rv.font.size = Pt(9.2)
        rv.font.color.rgb = DARK

    # Group commits by date
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    labels: dict[str, str] = {}
    for c in commits:
        grouped[c["date_key"]].append(c)
        labels[c["date_key"]] = c["date_label"]

    running_num = 1
    for day_idx, date_key in enumerate(sorted(grouped.keys()), start=1):
        day_commits = grouped[date_key]
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        h.paragraph_format.space_after = Pt(5)
        h.paragraph_format.keep_with_next = True
        rh = h.add_run(f"Day {day_idx} — {labels[date_key]}  ({len(day_commits)} updates)")
        rh.font.name = "Calibri"
        rh.font.size = Pt(12.5)
        rh.font.bold = True
        rh.font.color.rgb = BLACK
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="10" w:space="3" w:color="111111"/></w:pBdr>')
        h._p.get_or_add_pPr().append(pBdr)

        tbl = doc.add_table(rows=1, cols=5)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        _set_table_borders(tbl, "BFBFBF")

        widths = [Inches(0.38), Inches(0.82), Inches(0.76), Inches(0.74), Inches(4.50)]
        headers = ["#", "Time (IST)", "Version", "Commit", "Update Description"]
        hdr_cells = tbl.rows[0].cells
        # Repeat header row across pages
        trPr = tbl.rows[0]._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:tblHeader"))
        for col_i, title in enumerate(headers):
            cell = hdr_cells[col_i]
            cell.width = widths[col_i]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_bg(cell, "1F1F1F")
            _set_cell_margins(cell, top=80, bottom=80, left=75, right=75)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_i in (0, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(title)
            r.font.bold = True
            r.font.size = Pt(8.6)
            r.font.color.rgb = WHITE

        for row_i, c in enumerate(day_commits):
            row = tbl.add_row()
            rPr = row._tr.get_or_add_trPr()
            rPr.append(OxmlElement("w:cantSplit"))
            bg = "F8F8F8" if row_i % 2 == 1 else "FFFFFF"
            vals = [str(running_num), c["time_ist"], c["version"], c["sha"], c["desc"]]
            for col_i, val in enumerate(vals):
                cell = row.cells[col_i]
                cell.width = widths[col_i]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                _set_cell_bg(cell, bg)
                _set_cell_margins(cell, top=65, bottom=65, left=75, right=75)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if col_i in (0, 2, 3) else WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run(val)
                r.font.name = "Consolas" if col_i == 3 else "Calibri"
                r.font.size = Pt(8.1 if col_i == 3 else 8.9)
                if col_i == 2 and val != "—":
                    r.font.bold = True
                    r.font.color.rgb = BLACK
                elif col_i in (0, 1, 3):
                    r.font.color.rgb = MUTED
                else:
                    r.font.color.rgb = DARK
            running_num += 1

    # Footer note
    note = doc.add_paragraph()
    note.paragraph_format.space_before = Pt(12)
    rn = note.add_run(
        "Auto-Maintained Document: Regenerated from the official NEURON AI Git commit history "
        "via scripts/update_changelog_docx.py on every future release."
    )
    rn.font.italic = True
    rn.font.size = Pt(8.5)
    rn.font.color.rgb = MUTED

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    if extra_copy_path:
        extra_copy_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(OUT_DOCX, extra_copy_path)
    print(f"Saved {OUT_DOCX} ({len(commits)} commits, v{app_ver}, {OUT_DOCX.stat().st_size} bytes)")
    return OUT_DOCX


if __name__ == "__main__":
    artifact_copy = pathlib.Path(
        r"C:\Users\KARAN\.gemini\antigravity\brain\808b1b2a-54a7-4feb-9dbf-bad1cbffd27e\NEURON_AI_CHANGELOG.docx"
    )
    build_changelog_docx(extra_copy_path=artifact_copy)
