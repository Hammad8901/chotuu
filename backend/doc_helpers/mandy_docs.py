"""Markdown -> real Word / PDF formatting. Importable from code Mandy generates (dir is on sys.path).

Supports rich documents: headings, paragraphs, **bold**/*italic*/`code`, lists, tables, code blocks, horizontal
rules, PICTURES (![caption](url-or-local-path)) and CHARTS/GRAPHS (a ```chart fenced block holding a small JSON
spec). Pictures are downloaded/loaded and embedded; charts are drawn with matplotlib and embedded as images.

Chart JSON spec (inside a ```chart ... ``` fence):
    {"type": "bar"|"line"|"pie", "title": "...",
     "x": ["Jan","Feb",...],                       # category labels (bar/line)
     "series": [{"name": "Views", "data": [1,2,3]}, ...],   # one or more series (bar/line)
     "labels": ["A","B"], "values": [60,40]}       # pie only
"""

import hashlib
import io
import json
import os
import re
import tempfile
import time
from pathlib import Path
from xml.sax.saxutils import escape

INLINE = re.compile(r"(\*\*.+?\*\*|__.+?__|`[^`]+`|(?<![\w*])\*(?!\s)[^*]+?(?<!\s)\*(?![\w*]))")
LIST_ITEM = re.compile(r"^(\s*)([-*+•]|\d+[.)])\s+(.*)$")
IMAGE_LINE = re.compile(r"^!\[(.*?)\]\((.+?)\)\s*$")  # source may contain spaces (e.g. `search: vice city skyline`)

_CHART_COLORS = ["#2563EB", "#16A34A", "#EA580C", "#9333EA", "#DC2626", "#0891B2", "#CA8A04", "#DB2777"]
_ASSET_DIR = None

# Persistent, cross-run cache on F: — each generated doc runs in a fresh subprocess, so without this every
# document would re-run the slow web image search and re-download every picture. Charts stay per-process (cheap).
_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "cache" / "doc_images"
_URL_CACHE = _CACHE_DIR / "search_urls.json"
_URL_TTL = 30 * 86400  # remembered image searches are reused for 30 days


def _asset_dir() -> str:
    """A temp folder that holds rendered charts (and local-file pictures) for the life of this process."""
    global _ASSET_DIR
    if _ASSET_DIR is None:
        _ASSET_DIR = tempfile.mkdtemp(prefix="mandy_doc_")
    return _ASSET_DIR


def _persist_dir() -> str:
    """Folder on F: where downloaded web pictures are kept so later documents reuse them instead of re-downloading."""
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return str(_CACHE_DIR)


def _url_cache_get(query: str):
    try:
        e = json.loads(_URL_CACHE.read_text(encoding="utf-8")).get(query)
        if e and time.time() - e.get("t", 0) < _URL_TTL:
            return e.get("url")
    except Exception:
        pass
    return None


def _url_cache_put(query: str, url: str):
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            d = json.loads(_URL_CACHE.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        d[query] = {"url": url, "t": int(time.time())}
        tmp = _URL_CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, _URL_CACHE)  # atomic so a second doc running at the same time can't read half a file
    except Exception:
        pass


def _search_image_url(query: str):
    """Find a real, relevant photo on the web for `query` and return its URL (used by `![cap](search: query)`).
    Results are cached on disk for 30 days so repeated/related documents don't re-run the slow web search."""
    cached = _url_cache_get(query)
    if cached:
        return cached
    try:
        from ddgs import DDGS
        for r in DDGS().images(query, max_results=10, safesearch="moderate"):
            u = r.get("image") or ""
            if re.match(r"^https?://", u) and min(int(r.get("width") or 0), int(r.get("height") or 0)) >= 300:
                _url_cache_put(query, u)
                return u
    except Exception as e:
        print(f"[mandy_docs] image search failed ({query}): {e}")
    return None


def _resolve_image(src: str):
    """Return a local PNG path for a picture given a URL, a local path, or `search: <description>`
    (which finds a relevant photo on the web). Returns None if nothing usable can be fetched/opened."""
    try:
        from PIL import Image
        if src.lower().startswith("search:"):
            url = _search_image_url(src.split(":", 1)[1].strip())
            if not url:
                return None
            src = url
        is_url = bool(re.match(r"^https?://", src, re.I))
        key = hashlib.md5(src.encode("utf-8")).hexdigest()[:12]
        # web pictures are cached on F: across runs; local-file pictures stay in the per-process temp
        dst = os.path.join(_persist_dir() if is_url else _asset_dir(), f"pic_{key}.png")
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            return dst
        if is_url:
            import requests
            resp = requests.get(src, timeout=20, stream=True, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            data = b""
            for chunk in resp.iter_content(65536):
                data += chunk
                if len(data) > 25_000_000:
                    break
            im = Image.open(io.BytesIO(data))
        else:
            if not os.path.exists(src):
                return None
            im = Image.open(src)
        im = im.convert("RGB")
        im.thumbnail((1600, 1600))
        im.save(dst, "PNG")
        return dst
    except Exception as e:
        print(f"[mandy_docs] picture failed ({src}): {e}")
        return None


def _render_chart(spec: dict):
    """Draw a bar/line/pie chart with matplotlib; return a local PNG path, or None on failure."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        typ = (spec.get("type") or "bar").lower()
        title = spec.get("title") or ""
        fig, ax = plt.subplots(figsize=(6.6, 3.7), dpi=150)
        if typ == "pie":
            labels = spec.get("labels") or [s.get("name", "") for s in spec.get("series", [])]
            values = spec.get("values")
            if values is None and spec.get("series"):
                values = spec["series"][0].get("data", [])
            ax.pie(values or [], labels=labels, autopct="%1.0f%%", colors=_CHART_COLORS, startangle=90)
            ax.axis("equal")
        else:
            x = spec.get("x") or spec.get("labels") or []
            series = spec.get("series")
            if not series and spec.get("values") is not None:
                series = [{"name": "", "data": spec["values"]}]
            series = series or []
            idx = list(range(len(x)))
            n = max(len(series), 1)
            for i, s in enumerate(series):
                data = s.get("data", [])
                color = _CHART_COLORS[i % len(_CHART_COLORS)]
                if typ == "line":
                    ax.plot(idx, data, marker="o", label=s.get("name", ""), color=color, linewidth=2)
                else:  # grouped bars
                    w = 0.8 / n
                    offs = [j - 0.4 + w * (i + 0.5) for j in idx]
                    ax.bar(offs, data, width=w, label=s.get("name", ""), color=color)
            ax.set_xticks(idx)
            ax.set_xticklabels([str(v) for v in x], rotation=0)
            if any(s.get("name") for s in series):
                ax.legend(fontsize=8)
            ax.grid(axis="y", alpha=0.3)
        if title:
            ax.set_title(title, fontsize=12, fontweight="bold")
        fig.tight_layout()
        dst = os.path.join(_asset_dir(), f"chart_{hashlib.md5(repr(spec).encode()).hexdigest()[:12]}.png")
        fig.savefig(dst, bbox_inches="tight")
        plt.close(fig)
        return dst
    except Exception as e:
        print(f"[mandy_docs] chart failed: {e}")
        return None


def parse_markdown(md: str) -> list:
    """Block list: ('h', level, text) ('bullet'|'num', level, marker, text) ('p', text) ('table', rows) ('code', text) ('hr',)"""
    blocks, para = [], []
    lines = md.replace("\r\n", "\n").strip("\n").split("\n")

    def flush():
        if para:
            blocks.append(("p", " ".join(s.strip() for s in para)))
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush()
            lang = stripped[3:].strip().lower()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            if lang == "chart":
                try:
                    blocks.append(("chart", json.loads("\n".join(code))))
                except Exception:
                    blocks.append(("code", "\n".join(code)))  # bad JSON: show it rather than lose it
            else:
                blocks.append(("code", "\n".join(code)))
        elif not stripped:
            flush()
        elif re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            flush()
            blocks.append(("hr",))
        elif m := re.match(r"^(#{1,6})\s+(.*?)\s*#*$", stripped):
            flush()
            blocks.append(("h", len(m.group(1)), m.group(2)))
        elif m := IMAGE_LINE.match(stripped):
            flush()
            blocks.append(("image", m.group(2), m.group(1)))
        elif stripped.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                width = max(len(r) for r in rows)
                blocks.append(("table", [r + [""] * (width - len(r)) for r in rows]))
            continue
        elif m := LIST_ITEM.match(line):
            flush()
            level = min(len(m.group(1).replace("\t", "    ")) // 2, 2)
            kind = "num" if m.group(2)[0].isdigit() else "bullet"
            blocks.append((kind, level, m.group(2), m.group(3)))
        else:
            para.append(line)
        i += 1
    flush()
    return blocks


def _inline_parts(text: str):
    """Yield (text, bold, italic, code) spans"""
    for part in INLINE.split(text):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**") or part.startswith("__") and part.endswith("__")) and len(part) > 4:
            yield part[2:-2], True, False, False
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            yield part[1:-1], False, False, True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            yield part[1:-1], False, True, False
        else:
            yield part, False, False, False


# ---------------------------------------------------------------- Word

def markdown_to_docx(md: str, filename: str, title: str = None) -> str:
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    def add_figure(path, caption=""):
        doc.add_picture(path, width=Inches(5.9))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        if caption:
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = cap.add_run(caption)
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    def _shade_cell(cell, hex_color):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hex_color)
        cell._tc.get_or_add_tcPr().append(shd)

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    def add_inline(par, text):
        for span, bold, italic, code in _inline_parts(text):
            run = par.add_run(span)
            run.bold = bold or None
            run.italic = italic or None
            if code:
                run.font.name = "Consolas"
                run.font.color.rgb = RGBColor(0xC7, 0x25, 0x4E)

    if title:
        doc.add_heading(title, 0)

    for block in parse_markdown(md):
        kind = block[0]
        if kind == "h":
            _, level, text = block
            h = doc.add_heading(level=min(level, 4))
            add_inline(h, text)
        elif kind == "p":
            add_inline(doc.add_paragraph(), block[1])
        elif kind in ("bullet", "num"):
            _, level, marker, text = block
            if kind == "bullet":
                style = "List Bullet" if level == 0 else f"List Bullet {level + 1}"
                add_inline(doc.add_paragraph(style=style), text)
            else:
                # Keep the author's own numbers so separate lists don't continue each other's count
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.3 * (level + 1))
                p.paragraph_format.first_line_indent = Inches(-0.25)
                p.add_run(marker.rstrip(".)") + ". ")
                add_inline(p, text)
        elif kind == "table":
            rows = block[1]
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, cell_text in enumerate(row):
                    cell = table.cell(r, c)
                    cell.text = ""
                    add_inline(cell.paragraphs[0], cell_text)
                    if r == 0:
                        _shade_cell(cell, "2B59C3")  # accent header fill
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
                            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    elif r % 2 == 0:
                        _shade_cell(cell, "F2F6FC")  # zebra stripe
            doc.add_paragraph()
        elif kind == "image":
            _, src, alt = block
            path = _resolve_image(src)
            if path:
                add_figure(path, alt)
            else:
                add_inline(doc.add_paragraph(), f"*[picture unavailable: {alt or src}]*")
        elif kind == "chart":
            path = _render_chart(block[1])
            if path:
                add_figure(path, block[1].get("title", ""))
            else:
                add_inline(doc.add_paragraph(), "*[chart could not be drawn]*")
        elif kind == "code":
            p = doc.add_paragraph()
            run = p.add_run(block[1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
        elif kind == "hr":
            p = doc.add_paragraph()
            border = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "999999")):
                bottom.set(qn(k), v)
            border.append(bottom)
            p._p.get_or_add_pPr().append(border)

    doc.save(filename)
    print(f"Saved {filename}")
    return filename


# ---------------------------------------------------------------- PDF

def _rl_inline(text: str) -> str:
    out = []
    for span, bold, italic, code in _inline_parts(text):
        span = escape(span)
        if bold:
            span = f"<b>{span}</b>"
        if italic:
            span = f"<i>{span}</i>"
        if code:
            span = f'<font face="Courier">{span}</font>'
        out.append(span)
    return "".join(out)


def markdown_to_pdf(md: str, filename: str, title: str = None) -> str:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, Image as RLImage, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

    from datetime import date

    ACCENT = colors.HexColor("#2B59C3")       # section headings + header fill
    ACCENT_DK = colors.HexColor("#1B3A7A")     # document title
    GREY = colors.HexColor("#666666")

    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=11, leading=15, spaceAfter=6)
    caption_style = ParagraphStyle("Caption", parent=body, fontSize=9, textColor=GREY,
                                   alignment=1, spaceBefore=2, spaceAfter=10)
    heading = {
        1: ParagraphStyle("H1", parent=styles["Heading1"], fontSize=18, textColor=ACCENT_DK, spaceBefore=14, spaceAfter=6),
        2: ParagraphStyle("H2", parent=styles["Heading2"], fontSize=14, textColor=ACCENT, spaceBefore=10, spaceAfter=4),
        3: ParagraphStyle("H3", parent=styles["Heading3"], fontSize=12, textColor=ACCENT, spaceBefore=8, spaceAfter=3),
    }
    head_cell = ParagraphStyle("THead", parent=body, textColor=colors.white, fontName="Helvetica-Bold", spaceAfter=0)
    body_cell = ParagraphStyle("TCell", parent=body, spaceAfter=0)
    usable_w = A4[0] - 4 * cm  # page width minus the 2cm margins on each side
    story = []

    def pdf_figure(path, caption=""):
        from PIL import Image as PILImage
        iw, ih = PILImage.open(path).size
        w = min(usable_w, iw * 72.0 / 96.0)  # don't upscale past the image's natural size
        img = RLImage(path, width=w, height=w * ih / iw)
        img.hAlign = "CENTER"
        out = [img]
        if caption:
            out.append(Paragraph(_rl_inline(caption), caption_style))
        else:
            out.append(Spacer(1, 8))
        return out

    if title:
        title_style = ParagraphStyle("DocTitle", parent=styles["Title"], fontSize=26,
                                     textColor=ACCENT_DK, alignment=0, spaceAfter=4)
        date_style = ParagraphStyle("DocDate", parent=body, fontSize=10, textColor=GREY, spaceAfter=18)
        story.append(Paragraph(escape(title), title_style))
        story.append(HRFlowable(width="100%", thickness=2.5, color=ACCENT, spaceBefore=0, spaceAfter=4))
        story.append(Paragraph(date.today().strftime("%B %d, %Y"), date_style))

    for block in parse_markdown(md):
        kind = block[0]
        if kind == "h":
            _, level, text = block
            story.append(Paragraph(_rl_inline(text), heading.get(level, styles["Heading4"])))
        elif kind == "p":
            story.append(Paragraph(_rl_inline(block[1]), body))
        elif kind in ("bullet", "num"):
            _, level, marker, text = block
            style = ParagraphStyle(
                f"List{level}", parent=body, leftIndent=18 * (level + 1), bulletIndent=18 * level + 4, spaceAfter=3
            )
            bullet = "•" if kind == "bullet" else marker.rstrip(".)") + "."
            story.append(Paragraph(_rl_inline(text), style, bulletText=bullet))
        elif kind == "table":
            raw = block[1]
            rows = [[Paragraph(_rl_inline(c), head_cell if r == 0 else body_cell) for c in row]
                    for r, row in enumerate(raw)]
            ts = [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E8")),
                ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
            for r in range(2, len(rows), 2):  # zebra stripe every other body row
                ts.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#F2F6FC")))
            table = Table(rows, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle(ts))
            story += [table, Spacer(1, 10)]
        elif kind == "image":
            _, src, alt = block
            path = _resolve_image(src)
            if path:
                story += pdf_figure(path, alt)
            else:
                story.append(Paragraph(f"<i>[picture unavailable: {escape(alt or src)}]</i>", body))
        elif kind == "chart":
            path = _render_chart(block[1])
            if path:
                story += pdf_figure(path, block[1].get("title", ""))
            else:
                story.append(Paragraph("<i>[chart could not be drawn]</i>", body))
        elif kind == "code":
            story.append(Preformatted(block[1], styles["Code"]))
        elif kind == "hr":
            story.append(HRFlowable(width="100%", color=colors.lightgrey, spaceBefore=6, spaceAfter=6))

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#DDDDDD"))
        canvas.line(2 * cm, 1.4 * cm, A4[0] - 2 * cm, 1.4 * cm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GREY)
        if title:
            canvas.drawString(2 * cm, 1.05 * cm, title[:80])
        canvas.drawRightString(A4[0] - 2 * cm, 1.05 * cm, f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(filename, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm, title=title or "").build(
        story, onFirstPage=_footer, onLaterPages=_footer)
    print(f"Saved {filename}")
    return filename


# ---------------------------------------------------------------- CV / RÉSUMÉ
# A résumé is NOT a report: single column, text-only (no photos, no charts), tight margins so it fits 1-2 pages,
# standard section headings — all so Applicant Tracking Systems (ATS) parse it cleanly. markdown_to_cv renders
# the SAME markdown to both .docx (best for ATS parsing) and .pdf (best for a human), from ONE call.

def _cv_split(blocks, name, contact):
    """Pull the name (first '# ' heading) and the contact line (the `contact` arg, or the first paragraph
    before any '## ' section) out of the blocks; return (name, clean_contact_line, remaining_body_blocks)."""
    body = list(blocks)
    if not name:
        for i, b in enumerate(body):
            if b[0] == "h" and b[1] == 1:
                name = b[2]
                body.pop(i)
                break
    if not contact:
        for i, b in enumerate(body):
            if b[0] == "h":          # hit a section before any contact paragraph
                break
            if b[0] == "p":
                contact = b[1]
                body.pop(i)
                break
    contact_plain = "".join(s for s, _, _, _ in _inline_parts(contact)) if contact else ""
    return name, contact_plain, body


def _cv_docx(md, filename, contact=None, name=None):
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ACCENT = RGBColor(0x1B, 0x3A, 0x7A)
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = sec.bottom_margin = Inches(0.5)
        sec.left_margin = sec.right_margin = Inches(0.6)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    def add_inline(par, text):
        for span, bold, italic, code in _inline_parts(text):
            run = par.add_run(span)
            run.bold = bold or None
            run.italic = italic or None

    def rule(par):
        pPr = par._p.get_or_add_pPr()
        bdr, bottom = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
        for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "2"), ("w:color", "1B3A7A")):
            bottom.set(qn(k), v)
        bdr.append(bottom)
        pPr.append(bdr)

    name, contact_line, body = _cv_split(parse_markdown(md), name, contact)

    h = doc.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h.paragraph_format.space_after = Pt(0)
    r = h.add_run(name or "")
    r.bold = True
    r.font.size = Pt(20)
    r.font.color.rgb = ACCENT
    if contact_line:
        c = doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.space_after = Pt(6)
        cr = c.add_run(contact_line)
        cr.font.size = Pt(9.5)
        cr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    for block in body:
        kind = block[0]
        if kind == "h":
            _, level, text = block
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(text.upper() if level <= 2 else text)
            run.bold = True
            run.font.color.rgb = ACCENT
            run.font.size = Pt(12 if level <= 2 else 11)
            if level <= 2:
                rule(p)
        elif kind == "p":
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
            add_inline(p, block[1])
        elif kind in ("bullet", "num"):
            _, lvl, marker, text = block
            p = doc.add_paragraph(style="List Bullet" if kind == "bullet" else "List Number")
            p.paragraph_format.space_after = Pt(2)
            if lvl:
                p.paragraph_format.left_indent = Inches(0.3 * (lvl + 1))
            add_inline(p, text)
        elif kind == "table":
            rows = block[1]
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci, ct in enumerate(row):
                    cell = table.cell(ri, ci)
                    cell.text = ""
                    add_inline(cell.paragraphs[0], ct)
                    if ri == 0:
                        for rn in cell.paragraphs[0].runs:
                            rn.bold = True
        elif kind == "hr":
            rule(doc.add_paragraph())
        # images/charts/code are intentionally skipped: a résumé stays text-only for ATS
    doc.save(filename)
    print(f"Saved {filename}")
    return filename


def _cv_pdf(md, filename, contact=None, name=None):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ACCENT = colors.HexColor("#1B3A7A")
    styles = getSampleStyleSheet()
    body = ParagraphStyle("CVBody", parent=styles["BodyText"], fontSize=10, leading=13, spaceAfter=3)
    name_style = ParagraphStyle("CVName", parent=styles["Title"], fontSize=22, textColor=ACCENT,
                                alignment=TA_CENTER, spaceAfter=1)
    contact_style = ParagraphStyle("CVContact", parent=body, fontSize=9, textColor=colors.HexColor("#555555"),
                                   alignment=TA_CENTER, spaceAfter=8)
    sec_style = ParagraphStyle("CVSection", parent=styles["Heading2"], fontSize=12, textColor=ACCENT,
                               spaceBefore=8, spaceAfter=2)
    sub_style = ParagraphStyle("CVSub", parent=styles["Heading3"], fontSize=10.5, textColor=colors.black,
                               spaceBefore=4, spaceAfter=1)

    name, contact_line, body_blocks = _cv_split(parse_markdown(md), name, contact)
    story = []
    if name:
        story.append(Paragraph(escape(name), name_style))
    if contact_line:
        story.append(Paragraph(escape(contact_line), contact_style))

    for block in body_blocks:
        kind = block[0]
        if kind == "h":
            _, level, text = block
            if level <= 2:
                story.append(Paragraph(_rl_inline(text.upper()), sec_style))
                story.append(HRFlowable(width="100%", thickness=1, color=ACCENT, spaceBefore=0, spaceAfter=4))
            else:
                story.append(Paragraph(_rl_inline(text), sub_style))
        elif kind == "p":
            story.append(Paragraph(_rl_inline(block[1]), body))
        elif kind in ("bullet", "num"):
            _, level, marker, text = block
            st = ParagraphStyle(f"CVList{level}", parent=body, leftIndent=12 * (level + 1),
                                bulletIndent=12 * level + 2, spaceAfter=1)
            bullet = "•" if kind == "bullet" else marker.rstrip(".)") + "."
            story.append(Paragraph(_rl_inline(text), st, bulletText=bullet))
        elif kind == "table":
            rows = [[Paragraph(_rl_inline(c), body) for c in row] for row in block[1]]
            table = Table(rows, hAlign="LEFT")
            table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E8")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            story += [table, Spacer(1, 6)]
        elif kind == "hr":
            story.append(HRFlowable(width="100%", color=colors.lightgrey, spaceBefore=4, spaceAfter=4))

    SimpleDocTemplate(filename, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                      topMargin=1.3 * cm, bottomMargin=1.3 * cm, title=name or "CV").build(story)
    print(f"Saved {filename}")
    return filename


def markdown_to_cv(md: str, out_basename: str, contact: str = None, name: str = None) -> list:
    """Render a résumé written in Markdown to BOTH .docx and .pdf (ATS-friendly). Returns [docx_path, pdf_path].

    - The first `# ...` heading is taken as the person's NAME (big, centred).
    - The `contact` argument, or the first paragraph right after the name, becomes the contact line
      (e.g. "City, Country • +1 555 123 4567 • you@email.com • linkedin.com/in/you").
    - `## ...` headings become ruled SECTION headers (Summary, Experience, Skills, Projects, Education…).
    - Keep it single column and text-only — no pictures, charts or multi-column tables — so ATS parse it.
    """
    base = re.sub(r"\.(docx|pdf)$", "", str(out_basename), flags=re.I)
    return [_cv_docx(md, base + ".docx", contact, name), _cv_pdf(md, base + ".pdf", contact, name)]
