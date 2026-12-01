"""Build an ATS-friendly CV (.docx + .md) from a JSON content file, then export the PDF with Word.

    python tools/build_cv.py cv/cv_pt.json            # -> cv/output/<file_name>.docx, .md and .pdf
    python tools/build_cv.py cv/cv_en.json --no-pdf

Layout: A4, one column, standard headings, no tables or text boxes, so ATS parsers read it top to bottom.
Content rules live in prompts/02_CV.md. The JSON shape is in cv/cv.example.json.
The PDF is made by Microsoft Word (tools/to_pdf.ps1) so it matches the .docx exactly; without Word, open the .docx
and use File > Save as PDF. Target: 2 pages at most (the script prints the page count).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

KIT = Path(__file__).resolve().parent.parent
FONT = "Calibri"
NAVY = RGBColor(0x1F, 0x38, 0x64)
GREY = RGBColor(0x55, 0x55, 0x55)


def set_font(run, size=None, bold=None, italic=None, color=None):
    run.font.name = FONT
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color


def para(doc, text="", size=10.5, bold=None, italic=None, color=None, align=None, before=0, after=0, style=None, keep_next=False):
    p = doc.add_paragraph(style=style)
    fmt = p.paragraph_format
    fmt.space_before, fmt.space_after, fmt.line_spacing = Pt(before), Pt(after), 1.08
    fmt.keep_with_next = keep_next
    fmt.keep_together = True  # never split one bullet across two pages
    if align is not None:
        p.alignment = align
    if text:
        set_font(p.add_run(text), size=size, bold=bold, italic=italic, color=color)
    return p


def bottom_border(p):
    ppr = p._element.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "1F3864")):
        bottom.set(qn(k), v)
    pbdr.append(bottom)
    ppr.append(pbdr)


def heading(doc, text):
    p = para(doc, text, size=12.5, bold=True, color=NAVY, before=9, after=3, style="Heading 1", keep_next=True)
    bottom_border(p)


def bullet(doc, text):
    p = para(doc, text, style="List Bullet", after=1.5)
    p.paragraph_format.left_indent = Cm(0.55)
    p.paragraph_format.first_line_indent = Cm(-0.4)


def labelled(doc, label, text, after=2):
    p = para(doc, after=after)
    set_font(p.add_run(label + ": "), size=10.5, bold=True)
    set_font(p.add_run(text), size=10.5)


def build_docx(c, path):
    h = c["headings"]
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(1.6)
    sec.left_margin = sec.right_margin = Cm(1.9)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    # Heading 1 must not inherit Word's theme font/colour
    para(doc, c["name"], size=20, bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, after=1)
    para(doc, c["title"], size=11.5, color=GREY, align=WD_ALIGN_PARAGRAPH.CENTER, after=1)
    para(doc, c["contact"], size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
    heading(doc, h["summary"])
    para(doc, c["summary"], after=2)
    heading(doc, h["experience"])
    for j in c["jobs"]:
        para(doc, j["title"], size=11, bold=True, before=5, keep_next=True)
        para(doc, j["line"], color=GREY, after=1.5, keep_next=True)
        if j.get("context"):
            para(doc, j["context"], italic=True, after=1.5, keep_next=True)
        for b in j["bullets"]:
            bullet(doc, b)
    if c.get("projects"):
        heading(doc, h["projects"])
        for name, text in c["projects"]:
            labelled(doc, name, text)
    heading(doc, h["education"])
    for degree, line in c["education"]:
        p = para(doc, after=1.5)
        set_font(p.add_run(degree), size=10.5, bold=True)
        set_font(p.add_run(" | " + line), size=10.5)
    heading(doc, h["languages"])
    para(doc, c["languages"], after=2)
    heading(doc, h["skills"])
    for label, text in c["skills"]:
        labelled(doc, label, text)
    cp = doc.core_properties
    cp.author, cp.title, cp.keywords = c["author"], c["doc_title"], c.get("doc_keywords", "")
    doc.save(path)


def build_md(c, path):
    h = c["headings"]
    out = [f"# {c['name']}", "", c["title"], "", c["contact"], "", f"## {h['summary']}", "", c["summary"], "", f"## {h['experience']}", ""]
    for j in c["jobs"]:
        out += [f"### {j['title']}", "", j["line"], ""] + ([j["context"], ""] if j.get("context") else [])
        out += [f"- {b}" for b in j["bullets"]] + [""]
    if c.get("projects"):
        out += [f"## {h['projects']}", ""] + [f"{n}: {t}\n" for n, t in c["projects"]]
    out += [f"## {h['education']}", ""] + [f"{d} | {l}\n" for d, l in c["education"]]
    out += [f"## {h['languages']}", "", c["languages"], "", f"## {h['skills']}", ""] + [f"{l}: {t}\n" for l, t in c["skills"]]
    Path(path).write_text("\n".join(out), encoding="utf-8")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    c = json.loads(src.read_text(encoding="utf-8"))
    out = KIT / "cv" / "output"
    out.mkdir(parents=True, exist_ok=True)
    docx = out / (c["file_name"] + ".docx")
    build_docx(c, docx)
    build_md(c, out / (c["file_name"] + ".md"))
    words = len(" ".join([c["summary"]] + [b for j in c["jobs"] for b in j["bullets"]]).split())
    print("built", docx, "| body words:", words)
    if "--no-pdf" not in sys.argv:
        pdf = out / (c["file_name"] + ".pdf")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(KIT / "tools" / "to_pdf.ps1"),
                            "-Docx", str(docx), "-Pdf", str(pdf)], capture_output=True, text=True)
        print((r.stdout or "").strip() or ("PDF export failed (is Microsoft Word installed?): " + (r.stderr or "")[-300:]))
        if pdf.exists():
            print("pdf:", pdf)


if __name__ == "__main__":
    main()
