"""Export docs/DASHBOARD_USER_GUIDE.md to a Word document.

Usage:
    pip install python-docx
    python docs/build_docx.py

Writes docs/DASHBOARD_USER_GUIDE.docx next to the Markdown source. The
converter understands the subset of Markdown used by the guide: headings
(# .. ####), paragraphs, bullet and numbered lists (one nesting level),
pipe tables, fenced code blocks, **bold** and `inline code`.
"""
import re
import sys
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, RGBColor
except ImportError:  # pragma: no cover
    sys.exit("python-docx is required to build the Word guide: pip install python-docx")

SOURCE = Path(__file__).resolve().parent / "DASHBOARD_USER_GUIDE.md"
TARGET = SOURCE.with_suffix(".docx")

INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")
HEADING = re.compile(r"^(#{1,4})\s+(.*)$")
BULLET = re.compile(r"^(\s*)-\s+(.*)$")
NUMBERED = re.compile(r"^\s*(\d+)\.\s+(.*)$")
TABLE_SEPARATOR = re.compile(r"^\s*\|?[\s\-:|]+\|?\s*$")


def add_inline(paragraph, text):
    """Add text to a paragraph, honouring **bold** and `code` spans."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x9F, 0x12, 0x39)
        else:
            paragraph.add_run(part)


def split_row(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def plain(text):
    return re.sub(r"[`*]", "", text)


def add_code_block(document, lines):
    paragraph = document.add_paragraph()
    run = paragraph.add_run("\n".join(lines))
    run.font.name = "Consolas"
    run.font.size = Pt(9)
    paragraph.paragraph_format.left_indent = Pt(14)
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(8)


def add_table(document, header, rows):
    table = document.add_table(rows=1, cols=len(header))
    table.style = "Light Grid Accent 1"
    for index, cell in enumerate(header):
        paragraph = table.rows[0].cells[index].paragraphs[0]
        add_inline(paragraph, cell)
        for run in paragraph.runs:
            run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index in range(len(header)):
            add_inline(cells[index].paragraphs[0], row[index] if index < len(row) else "")
    document.add_paragraph()


def build():
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    document = Document()
    document.core_properties.title = "RFID Parcel Tracking — Dashboard & User Guide"
    document.core_properties.subject = "User guide for the RFID Parcel Tracking dashboard"

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        # Fenced code block -------------------------------------------------
        if stripped.startswith("```"):
            index += 1
            code = []
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            index += 1
            add_code_block(document, code)
            continue

        if not stripped or stripped == "---":
            index += 1
            continue

        # Table -------------------------------------------------------------
        if stripped.startswith("|") and index + 1 < len(lines) \
                and TABLE_SEPARATOR.match(lines[index + 1]) and "-" in lines[index + 1]:
            header = split_row(stripped)
            index += 2
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(split_row(lines[index]))
                index += 1
            add_table(document, header, rows)
            continue

        # Heading -----------------------------------------------------------
        heading = HEADING.match(stripped)
        if heading:
            level = len(heading.group(1))
            text = plain(heading.group(2))
            document.add_heading(text, level=0 if level == 1 else level - 1)
            index += 1
            continue

        # Bullet list -------------------------------------------------------
        bullet = BULLET.match(line)
        if bullet:
            style = "List Bullet 2" if bullet.group(1) else "List Bullet"
            add_inline(document.add_paragraph(style=style), bullet.group(2))
            index += 1
            continue

        # Numbered list -----------------------------------------------------
        numbered = NUMBERED.match(line)
        if numbered:
            add_inline(document.add_paragraph(style="List Number"), numbered.group(2))
            index += 1
            continue

        # Paragraph (merge consecutive text lines) ---------------------------
        paragraph_lines = [stripped]
        index += 1
        while index < len(lines):
            nxt = lines[index].strip()
            if (not nxt or nxt.startswith(("```", "|", "#", "-", ">"))
                    or NUMBERED.match(lines[index])):
                break
            paragraph_lines.append(nxt)
            index += 1
        add_inline(document.add_paragraph(), " ".join(paragraph_lines))

    document.save(TARGET)
    return document


if __name__ == "__main__":
    doc = build()
    print(f"Word guide written to {TARGET}")
    print(f"  paragraphs: {len(doc.paragraphs)}   tables: {len(doc.tables)}")
