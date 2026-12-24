from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageDraw, ImageFont

PALETTE = [
    (245, 245, 245),  # Near White
    (212, 212, 212),  # Light Grey
    (163, 163, 163),  # Mid-Light Grey
    (115, 115, 115),  # Medium Grey
    (82, 82, 82),     # Dark Grey
    (229, 229, 229),  # Soft White
    (138, 138, 138),  # Neutral Grey
    (64, 64, 64),     # Charcoal Grey
]

BG = (10, 10, 10)
PANEL = (20, 20, 20)
GRID = (46, 46, 46)
TEXT = (245, 245, 245)
MUTED = (154, 154, 154)


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _fmt(v: float) -> str:
    if abs(v - round(v)) < 1e-6:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def build_chart_spec_prompt(user_request: str) -> str:
    return f"""Create a clean chart data specification for the user's request (use attached spreadsheet/data numbers accurately if provided!).
Return ONLY valid JSON (no markdown fences, no commentary):
{{
  "chart_type": "bar",
  "title": "Chart Title",
  "subtitle": "Optional short subtitle or units",
  "filename": "short_snake_case_name",
  "labels": ["A", "B", "C"],
  "values": [10, 25, 15],
  "unit": "",
  "summary": "1-2 friendly sentences summarizing the chart insight"
}}
Rules:
- "chart_type" must be one of: "bar", "line", "pie".
- "labels" and "values" must have the exact same length (2 to 14 items).
- "values" must be plain numbers (no strings or currency signs).
- User request: {user_request}"""


def create_chart_png(spec: Dict[str, Any], out_path: Path) -> None:
    w, h = 1120, 680
    img = Image.new("RGB", (w, h), BG)
    draw = ImageDraw.Draw(img)

    f_title = _get_font(30, bold=True)
    f_sub = _get_font(16, bold=False)
    f_lbl = _get_font(15, bold=False)
    f_val = _get_font(15, bold=True)
    f_small = _get_font(13, bold=False)

    chart_type = str(spec.get("chart_type") or "bar").strip().lower()
    if chart_type not in {"bar", "line", "pie"}:
        chart_type = "bar"
    title = str(spec.get("title") or "NEURON AI Chart")[:64]
    subtitle = str(spec.get("subtitle") or "")[:90]
    unit = str(spec.get("unit") or "").strip()

    labels = [str(x)[:20] for x in (spec.get("labels") or [])]
    raw_vals = spec.get("values") or []
    values: List[float] = []
    for v in raw_vals:
        try:
            values.append(float(v))
        except Exception:
            values.append(0.0)

    n = min(len(labels), len(values))
    if n == 0:
        labels, values, n = ["Sample"], [1.0], 1
    labels, values = labels[:n], values[:n]

    # Top accent bar + title
    draw.rectangle([0, 0, w, 6], fill=PALETTE[0])
    draw.text((54, 30), title, fill=TEXT, font=f_title)
    if subtitle:
        draw.text((54, 70), subtitle, fill=MUTED, font=f_sub)

    plot_box = (54, 114, w - 54, h - 62)
    draw.rounded_rectangle(plot_box, radius=18, fill=PANEL, outline=GRID, width=2)

    if chart_type == "pie":
        cx, cy = 370, 370
        radius = 195
        total = sum(max(0.0, v) for v in values) or 1.0
        angle = -90.0
        for i, v in enumerate(values):
            val = max(0.0, v)
            sweep = (val / total) * 360.0
            col = PALETTE[i % len(PALETTE)]
            if sweep > 0:
                draw.pieslice(
                    [cx - radius, cy - radius, cx + radius, cy + radius],
                    start=angle,
                    end=angle + sweep,
                    fill=col,
                    outline=PANEL,
                    width=3,
                )
            angle += sweep

        # Legend on right
        lx, ly = 640, 175
        for i, (lbl, val) in enumerate(zip(labels, values)):
            if ly > h - 105:
                break
            col = PALETTE[i % len(PALETTE)]
            pct = (max(0.0, val) / total) * 100.0
            draw.rounded_rectangle([lx, ly + 4, lx + 20, ly + 22], radius=5, fill=col)
            draw.text((lx + 32, ly), f"{lbl}: {_fmt(val)}{(' ' + unit) if unit else ''} ({pct:.1f}%)", fill=TEXT, font=f_lbl)
            ly += 38
    else:
        left, top, right, bottom = 128, 172, w - 92, h - 132
        max_val = max(values) if values else 1.0
        min_val = min(0.0, min(values)) if values else 0.0
        span = (max_val - min_val) or 1.0

        # Gridlines & Y labels
        for step in range(5):
            frac = step / 4.0
            y = bottom - frac * (bottom - top)
            yv = min_val + frac * span
            draw.line([(left, y), (right, y)], fill=GRID, width=1)
            draw.text((66, y - 9), _fmt(yv), fill=MUTED, font=f_small)

        slot_w = (right - left) / max(n, 1)
        if chart_type == "bar":
            bar_w = min(84, slot_w * 0.58)
            for i, (lbl, val) in enumerate(zip(labels, values)):
                cx = left + slot_w * (i + 0.5)
                x1 = cx - bar_w / 2
                x2 = cx + bar_w / 2
                y0 = bottom - ((0.0 - min_val) / span) * (bottom - top)
                yv = bottom - ((val - min_val) / span) * (bottom - top)
                col = PALETTE[i % len(PALETTE)]
                draw.rounded_rectangle([x1, min(y0, yv), x2, max(y0, yv)], radius=8, fill=col)
                vtxt = _fmt(val) + (f" {unit}" if unit else "")
                tw = draw.textlength(vtxt, font=f_val)
                draw.text((cx - tw / 2, min(y0, yv) - 24), vtxt, fill=TEXT, font=f_val)
                ltw = draw.textlength(lbl, font=f_small)
                draw.text((cx - ltw / 2, bottom + 14), lbl, fill=MUTED, font=f_small)
        else:
            pts = []
            for i, (lbl, val) in enumerate(zip(labels, values)):
                cx = left + slot_w * (i + 0.5)
                yv = bottom - ((val - min_val) / span) * (bottom - top)
                pts.append((cx, yv))
            if len(pts) >= 2:
                draw.line(pts, fill=PALETTE[0], width=4)
            for i, ((cx, yv), lbl, val) in enumerate(zip(pts, labels, values)):
                draw.ellipse([cx - 7, yv - 7, cx + 7, yv + 7], fill=PALETTE[1], outline=TEXT, width=2)
                vtxt = _fmt(val)
                tw = draw.textlength(vtxt, font=f_val)
                draw.text((cx - tw / 2, yv - 28), vtxt, fill=TEXT, font=f_val)
                ltw = draw.textlength(lbl, font=f_small)
                draw.text((cx - ltw / 2, bottom + 14), lbl, fill=MUTED, font=f_small)

    draw.text((54, h - 40), "Generated by NEURON AI", fill=MUTED, font=f_small)
    img.save(str(out_path), format="PNG", optimize=True)
