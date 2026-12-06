"""Markdown -> real Word / PDF formatting. Importable from code Mandy generates (dir is on sys.path)."""

import re
from xml.sax.saxutils import escape

INLINE = re.compile(r"(\*\*.+?\*\*|__.+?__|`[^`]+`|(?<![\w*])\*(?!\s)[^*]+?(?<!\s)\*(?![\w*]))")
LIST_ITEM = re.compile(r"^(\s*)([-*+•]|\d+[.)])\s+(.*)$")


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
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            blocks.append(("code", "\n".join(code)))
        elif not stripped:
            flush()
        elif re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            flush()
            blocks.append(("hr",))
        elif m := re.match(r"^(#{1,6})\s+(.*?)\s*#*$", stripped):
            flush()
            blocks.append(("h", len(m.group(1)), m.group(2)))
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
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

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
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            doc.add_paragraph()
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
    from reportlab.platypus import HRFlowable, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=11, leading=15, spaceAfter=6)
    heading = {1: styles["Heading1"], 2: styles["Heading2"], 3: styles["Heading3"]}
    story = []

    if title:
        story.append(Paragraph(escape(title), styles["Title"]))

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
            rows = [[Paragraph(_rl_inline(c), body) for c in row] for row in block[1]]
            table = Table(rows, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story += [table, Spacer(1, 8)]
        elif kind == "code":
            story.append(Preformatted(block[1], styles["Code"]))
        elif kind == "hr":
            story.append(HRFlowable(width="100%", color=colors.lightgrey, spaceBefore=6, spaceAfter=6))

    SimpleDocTemplate(filename, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm, title=title or "").build(story)
    print(f"Saved {filename}")
    return filename
