from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from pypdf import PdfReader

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
PDF_EXTENSIONS = {".pdf"}
DOCX_EXTENSIONS = {".docx"}
SPREADSHEET_EXTENSIONS = {".xlsx", ".xlsm", ".csv", ".tsv"}
TEXT_EXTENSIONS = {
    ".txt", ".md", ".json", ".log", ".py", ".js", ".ts", ".jsx", ".tsx",
    ".html", ".css", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".sql", ".sh",
}

SUPPORTED_EXTENSIONS = (
    IMAGE_EXTENSIONS | PDF_EXTENSIONS | DOCX_EXTENSIONS | SPREADSHEET_EXTENSIONS | TEXT_EXTENSIONS
)

MAX_IMAGE_EDGE = 2400
MAX_OCR_IMAGE_EDGE = 2000
MAX_SHEET_FULL_ROWS = 120
MAX_SHEET_PREVIEW_ROWS = 30
MAX_TEXT_CHARS_TOTAL = 60_000


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).replace("\r", " ").replace("\n", " ").strip()
    return text.replace("|", "\\|")


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if math.isfinite(float(val)):
            return float(val)
        return None
    s = str(val).strip()
    if not s:
        return None
    # Handle currency / comma formatting gracefully
    s = s.replace(",", "")
    if s.startswith(("$", "€", "£", "₹")):
        s = s[1:].strip()
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _fmt_num(num: float) -> str:
    if abs(num - round(num)) < 1e-9:
        return f"{int(round(num)):,}"
    return f"{num:,.4f}".rstrip("0").rstrip(".")


def _summarize_table(name: str, headers: List[str], rows: List[List[Any]]) -> Tuple[str, Dict[str, Any]]:
    col_count = len(headers)
    row_count = len(rows)

    lines: List[str] = [
        f"### Sheet: {name}",
        f"- Rows (excluding header): {row_count:,}",
        f"- Columns ({col_count}): {', '.join(headers) if headers else '(none)'}",
    ]

    # Exact column statistics computed in Python (no LLM guessing!)
    col_stats_lines: List[str] = []
    for ci, header in enumerate(headers):
        col_vals = [r[ci] if ci < len(r) else None for r in rows]
        non_empty = [v for v in col_vals if v is not None and str(v).strip() != ""]
        nulls = row_count - len(non_empty)
        nums = [n for n in (_to_float(v) for v in non_empty) if n is not None]

        if non_empty and len(nums) / len(non_empty) >= 0.8:
            total = sum(nums)
            avg = total / len(nums)
            mn = min(nums)
            mx = max(nums)
            s_nums = sorted(nums)
            mid = len(s_nums) // 2
            median = s_nums[mid] if len(s_nums) % 2 == 1 else (s_nums[mid - 1] + s_nums[mid]) / 2
            col_stats_lines.append(
                f"  - **{header}** (numeric, n={len(nums):,}, empty={nulls:,}): "
                f"sum={_fmt_num(total)}, mean={_fmt_num(avg)}, median={_fmt_num(median)}, "
                f"min={_fmt_num(mn)}, max={_fmt_num(mx)}"
            )
        else:
            str_vals = [str(v).strip() for v in non_empty]
            unique_cnt = len(set(str_vals))
            top = Counter(str_vals).most_common(5)
            top_str = ", ".join(f"{k!r} ({c})" for k, c in top) if top else "(none)"
            col_stats_lines.append(
                f"  - **{header}** (text/categorical, n={len(non_empty):,}, empty={nulls:,}, unique={unique_cnt:,}): "
                f"top values: {top_str}"
            )

    if col_stats_lines:
        lines.append("- Exact Python-computed column statistics:")
        lines.extend(col_stats_lines)

    # Markdown table (full if small, preview otherwise)
    if headers:
        show_rows = rows if row_count <= MAX_SHEET_FULL_ROWS else rows[:MAX_SHEET_PREVIEW_ROWS]
        label = "Full Data" if row_count <= MAX_SHEET_FULL_ROWS else f"Preview (first {MAX_SHEET_PREVIEW_ROWS} of {row_count:,} rows)"
        lines.append(f"\n#### {label}")
        lines.append("| Row | " + " | ".join(_clean_cell(h) for h in headers) + " |")
        lines.append("| --- | " + " | ".join("---" for _ in headers) + " |")
        for idx, r in enumerate(show_rows, start=1):
            padded = [_clean_cell(r[ci]) if ci < len(r) else "" for ci in range(col_count)]
            lines.append(f"| {idx} | " + " | ".join(padded) + " |")

    meta = {"sheet": name, "rows": row_count, "columns": col_count, "headers": headers}
    return "\n".join(lines), meta


def _parse_pdf(path: Path) -> Dict[str, Any]:
    reader = PdfReader(str(path))
    chunks: List[Dict[str, str]] = []
    total_chars = 0
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
        if text:
            total_chars += len(text)
            chunks.append({"label": f"Page {i}", "text": text})

    page_count = len(reader.pages)
    is_scanned = total_chars < max(40, page_count * 15)
    summary = f"PDF · {page_count} page{'s' if page_count != 1 else ''}"
    if is_scanned:
        summary += " (scanned/image-based — native vision reading enabled in Gemini)"

    return {
        "kind": "pdf",
        "mime_type": "application/pdf",
        "summary": summary,
        "page_count": page_count,
        "is_scanned": is_scanned,
        "chunks": chunks,
        "preview": "\n\n".join(f"[Page {i+1}]\n{c['text']}" for i, c in enumerate(chunks[:3]))[:2500]
        or "(No selectable text found. Gemini can still read this scanned PDF directly.)",
    }


def _iter_docx_blocks(doc: Document):
    parent_elm = doc.element.body
    for child in parent_elm.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def _parse_docx(path: Path) -> Dict[str, Any]:
    doc = Document(str(path))
    blocks: List[str] = []
    table_count = 0

    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            txt = block.text.strip()
            if not txt:
                continue
            style_name = (block.style.name or "").lower() if block.style else ""
            if "heading" in style_name:
                blocks.append(f"## {txt}")
            else:
                blocks.append(txt)
        elif isinstance(block, Table):
            table_count += 1
            rows_md: List[str] = []
            for ri, row in enumerate(block.rows):
                cells = [_clean_cell(c.text) for c in row.cells]
                rows_md.append("| " + " | ".join(cells) + " |")
                if ri == 0:
                    rows_md.append("| " + " | ".join("---" for _ in cells) + " |")
            if rows_md:
                blocks.append(f"\n[Table {table_count}]\n" + "\n".join(rows_md) + "\n")

    full_text = "\n\n".join(blocks)
    chunks = _split_into_chunks(full_text, prefix="Section")
    summary = f"Word · {len(blocks)} block{'s' if len(blocks) != 1 else ''}"
    if table_count:
        summary += f", {table_count} table{'s' if table_count != 1 else ''}"

    return {
        "kind": "docx",
        "mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "summary": summary,
        "chunks": chunks,
        "preview": full_text[:2500] or "(Document appears empty.)",
    }


def _parse_xlsx(path: Path) -> Dict[str, Any]:
    wb = load_workbook(filename=str(path), data_only=True, read_only=True)
    chunks: List[Dict[str, str]] = []
    sheet_metas: List[Dict[str, Any]] = []
    total_rows = 0

    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            all_rows: List[List[Any]] = []
            for row in ws.iter_rows(values_only=True):
                if row is None or all(v is None or str(v).strip() == "" for v in row):
                    continue
                all_rows.append(list(row))
            if not all_rows:
                chunks.append({"label": f"Sheet: {sheet_name}", "text": f"### Sheet: {sheet_name}\n(empty sheet)"})
                sheet_metas.append({"sheet": sheet_name, "rows": 0, "columns": 0})
                continue

            raw_headers = all_rows[0]
            max_cols = max(len(r) for r in all_rows)
            headers = [
                str(raw_headers[i]).strip() if i < len(raw_headers) and raw_headers[i] is not None and str(raw_headers[i]).strip()
                else f"Column_{i+1}"
                for i in range(max_cols)
            ]
            data_rows = all_rows[1:]
            total_rows += len(data_rows)
            text, meta = _summarize_table(sheet_name, headers, data_rows)
            chunks.append({"label": f"Sheet: {sheet_name}", "text": text})
            sheet_metas.append(meta)
    finally:
        wb.close()

    summary = f"Excel · {len(sheet_metas)} sheet{'s' if len(sheet_metas) != 1 else ''}, {total_rows:,} rows"
    return {
        "kind": "spreadsheet",
        "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "summary": summary,
        "sheets": sheet_metas,
        "chunks": chunks,
        "preview": "\n\n".join(c["text"] for c in chunks)[:3000],
    }


def _parse_csv(path: Path, delimiter: str = ",") -> Dict[str, Any]:
    raw_bytes = path.read_bytes()
    text_data = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text_data), delimiter=delimiter)
    all_rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not all_rows:
        return {
            "kind": "spreadsheet",
            "mime_type": "text/csv",
            "summary": "CSV · empty file",
            "chunks": [{"label": "CSV", "text": "(empty CSV file)"}],
            "preview": "(empty CSV file)",
        }

    max_cols = max(len(r) for r in all_rows)
    headers = [
        all_rows[0][i].strip() if i < len(all_rows[0]) and all_rows[0][i].strip() else f"Column_{i+1}"
        for i in range(max_cols)
    ]
    data_rows = all_rows[1:]
    summary_text, meta = _summarize_table(path.stem, headers, data_rows)
    summary = f"{'TSV' if delimiter == chr(9) else 'CSV'} · {len(data_rows):,} rows, {len(headers)} cols"
    return {
        "kind": "spreadsheet",
        "mime_type": "text/csv",
        "summary": summary,
        "sheets": [meta],
        "chunks": [{"label": "Table", "text": summary_text}],
        "preview": summary_text[:3000],
    }


def _parse_text(path: Path) -> Dict[str, Any]:
    raw = path.read_bytes()
    content = raw.decode("utf-8-sig", errors="replace")
    line_count = content.count("\n") + 1 if content else 0
    chunks = _split_into_chunks(content, prefix="Section")
    summary = f"Text · {line_count:,} lines, {len(content):,} chars"
    return {
        "kind": "text",
        "mime_type": "text/plain",
        "summary": summary,
        "chunks": chunks,
        "preview": content[:2500] or "(empty text file)",
    }


def _parse_image(path: Path) -> Dict[str, Any]:
    with Image.open(path) as img:
        width, height = img.size
        fmt = (img.format or path.suffix.lstrip(".")).upper()
        mode = img.mode
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
    }
    return {
        "kind": "image",
        "mime_type": mime_map.get(path.suffix.lower(), "image/png"),
        "width": width,
        "height": height,
        "summary": f"Image · {fmt} {width}×{height} ({mode})",
        "chunks": [],
        "preview": f"Image ({fmt}, {width}×{height} pixels)",
    }


def _open_normalized_rgb(path: Path, max_edge: int) -> Image.Image:
    with Image.open(path) as img:
        # Reduce decode memory drastically for large phone camera JPEGs on low-RAM servers
        if (img.format or "").upper() == "JPEG":
            try:
                img.draft("RGB", (max_edge, max_edge))
            except Exception:
                pass
        # Fix sideways/upside-down EXIF orientation from phone cameras so OCR/PNR reads upright
        try:
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            out_img = bg
        elif img.mode != "RGB":
            out_img = img.convert("RGB")
        else:
            out_img = img.copy()

        w, h = out_img.size
        if max(w, h) > max_edge:
            out_img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        return out_img


def _build_ocr_enhanced_jpeg(rgb_img: Image.Image) -> bytes:
    """Create a crisp high-contrast grayscale + sharpened copy to disambiguate 1/7, 6/8/9, 0/8, 3/8."""
    gray = rgb_img.convert("L")
    if max(gray.size) > MAX_OCR_IMAGE_EDGE:
        gray.thumbnail((MAX_OCR_IMAGE_EDGE, MAX_OCR_IMAGE_EDGE), Image.Resampling.LANCZOS)
    # Remove glare/tint and expand ink-vs-paper contrast
    gray = ImageOps.autocontrast(gray, cutoff=0.5)
    gray = ImageEnhance.Contrast(gray).enhance(1.38)
    # Mild unsharp mask crisps up top bars (7 vs 1) and loops (6 vs 8 vs 9)
    gray = gray.filter(ImageFilter.UnsharpMask(radius=1.3, percent=170, threshold=2))
    gray = ImageEnhance.Sharpness(gray).enhance(1.30)
    buf = io.BytesIO()
    gray.save(buf, format="JPEG", quality=92, optimize=True)
    return buf.getvalue()


def load_image_for_llm(path: Path) -> Tuple[bytes, str]:
    out_img = _open_normalized_rgb(path, MAX_IMAGE_EDGE)
    max_side = max(out_img.size)
    buf = io.BytesIO()
    if path.suffix.lower() == ".png" and max_side <= 1400:
        out_img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png"
    out_img.save(buf, format="JPEG", quality=94, optimize=True)
    return buf.getvalue(), "image/jpeg"


def load_image_pair_for_vision(path: Path) -> List[Tuple[bytes, str]]:
    """Return [original_clean, auto_enhanced_ocr] for sharper reading of small/faded digits & text."""
    out_img = _open_normalized_rgb(path, MAX_IMAGE_EDGE)
    max_side = max(out_img.size)
    orig_buf = io.BytesIO()
    if path.suffix.lower() == ".png" and max_side <= 1400:
        out_img.save(orig_buf, format="PNG", optimize=True)
        orig_pair = (orig_buf.getvalue(), "image/png")
    else:
        out_img.save(orig_buf, format="JPEG", quality=94, optimize=True)
        orig_pair = (orig_buf.getvalue(), "image/jpeg")

    enhanced_bytes = _build_ocr_enhanced_jpeg(out_img)
    return [orig_pair, (enhanced_bytes, "image/jpeg")]


def _split_into_chunks(text: str, chunk_size: int = 2200, overlap: int = 200, prefix: str = "Part") -> List[Dict[str, str]]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [{"label": f"{prefix} 1", "text": text}]

    chunks: List[Dict[str, str]] = []
    start = 0
    idx = 1
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            nl = text.rfind("\n", start + chunk_size // 2, end)
            if nl != -1:
                end = nl
        piece = text[start:end].strip()
        if piece:
            chunks.append({"label": f"{prefix} {idx}", "text": piece})
            idx += 1
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def parse_file(path: Path, original_name: str) -> Dict[str, Any]:
    ext = Path(original_name).suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        data = _parse_image(path)
    elif ext in PDF_EXTENSIONS:
        data = _parse_pdf(path)
    elif ext in DOCX_EXTENSIONS:
        data = _parse_docx(path)
    elif ext in {".xlsx", ".xlsm"}:
        data = _parse_xlsx(path)
    elif ext == ".csv":
        data = _parse_csv(path, delimiter=",")
    elif ext == ".tsv":
        data = _parse_csv(path, delimiter="\t")
    elif ext in TEXT_EXTENSIONS:
        data = _parse_text(path)
    else:
        raise ValueError(f"Unsupported file type: {ext or '(none)'}")

    data["original_name"] = original_name
    data["extension"] = ext
    return data


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "what",
    "which", "when", "where", "who", "whom", "how", "why", "can", "could", "would",
    "should", "into", "about", "there", "their", "have", "has", "had", "does", "did",
    "your", "you", "our", "all", "any", "but", "not", "also", "tell", "give", "show",
    "please", "file", "document", "read", "explain", "summary", "summarize",
}


def _tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-zA-Z0-9]+", text.lower()) if len(t) > 1 and t not in _STOPWORDS]


def select_relevant_context(
    files_data: List[Dict[str, Any]],
    query: str,
    max_total_chars: int = MAX_TEXT_CHARS_TOTAL,
) -> Tuple[str, List[str]]:
    """
    Build grounded document context with exact citations.
    Includes everything verbatim when total size fits budget; otherwise ranks chunks
    by keyword/TF-IDF relevance so large PDFs/docs stay sharp and fast.
    """
    all_items: List[Tuple[str, str, str]] = []  # (filename, label, text)
    for f in files_data:
        fname = f.get("original_name", "file")
        for ch in f.get("chunks", []):
            all_items.append((fname, ch["label"], ch["text"]))

    if not all_items:
        return "", []

    total_chars = sum(len(t) for _, _, t in all_items)
    if total_chars <= max_total_chars:
        sections: List[str] = []
        citations: List[str] = []
        for fname, label, text in all_items:
            cite = f"{fname} · {label}"
            citations.append(cite)
            sections.append(f"--- SOURCE: [{cite}] ---\n{text}")
        return "\n\n".join(sections), _dedupe(citations)

    # Rank chunks when total document content exceeds prompt budget
    q_tokens = _tokenize(query)
    if not q_tokens:
        # Take evenly spaced chunks (beginning + spread) for broad summaries
        chosen_indices = list(range(min(len(all_items), 20)))
    else:
        n_docs = len(all_items)
        doc_tf: List[Counter] = []
        df: Counter = Counter()
        for _, _, text in all_items:
            toks = _tokenize(text)
            c = Counter(toks)
            doc_tf.append(c)
            for term in set(q_tokens):
                if c[term] > 0:
                    df[term] += 1

        scored: List[Tuple[float, int]] = []
        for idx, c in enumerate(doc_tf):
            score = 0.0
            for term in q_tokens:
                if c[term] > 0:
                    idf = math.log((n_docs + 1) / (df[term] + 1)) + 1.0
                    score += (1.0 + math.log(c[term])) * idf
            # Slight bonus for early overview/sheet summary chunks
            if idx == 0:
                score += 0.25
            scored.append((score, idx))

        scored.sort(key=lambda x: (-x[0], x[1]))
        chosen_indices = []
        used_chars = 0
        for score, idx in scored:
            text_len = len(all_items[idx][2])
            if used_chars + text_len > max_total_chars and chosen_indices:
                continue
            chosen_indices.append(idx)
            used_chars += text_len
            if used_chars >= max_total_chars:
                break
        chosen_indices.sort()

    sections = []
    citations = []
    for idx in chosen_indices:
        fname, label, text = all_items[idx]
        cite = f"{fname} · {label}"
        citations.append(cite)
        sections.append(f"--- SOURCE: [{cite}] ---\n{text}")

    note = f"(Showing the {len(chosen_indices)} most relevant sections out of {len(all_items)} total sections.)\n\n"
    return note + "\n\n".join(sections), _dedupe(citations)


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
