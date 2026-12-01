"""Read a filled 'Ficha de Candidatura Assistida' (.docx) and print its answers as JSON.

    python tools/read_ficha.py forms/Ficha_preenchida.docx [--out config/ficha.json]

Text answers come out as typed. Checkbox options come out in "checked" / "unchecked": an option counts as checked when
its box was replaced by a mark (☒ ☑ ✓ ✔ X x) or the option text is highlighted/bold-free marked with an X next to it.
Anything ambiguous is listed under "unclear" so the agent can ask the candidate instead of guessing.
"""
import json
import re
import sys

from docx import Document
from docx.oxml.ns import qn

BOX_OPEN = "☐"
MARKS = "☒☑✓✔✅xX"


def cell_lines(cell):
    return [p.text for p in cell.paragraphs]


def parse_options(lines):
    """Lines like '☐ A<TAB>☒ B' -> (checked, unchecked, unclear). Returns None when no box marks are present."""
    checked, unchecked, unclear, seen = [], [], [], False
    for line in lines:
        for part in [x.strip() for x in line.split("\t") if x.strip()]:
            m = re.match(r"^(\[?\s*([" + BOX_OPEN + MARKS + r"])\s*\]?)\s*(.+)$", part)
            if not m:
                if seen and part:
                    unclear.append(part)
                continue
            seen = True
            mark, text = m.group(2), m.group(3).strip()
            (unchecked if mark == BOX_OPEN else checked).append(text)
    return (checked, unchecked, unclear) if seen else None


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    doc = Document(sys.argv[1])
    body = doc.element.body
    out = {"sections": [], "consents": [], "other_text": []}
    sec = {"heading": "(intro)", "fields": []}
    out["sections"].append(sec)
    tables = {t._tbl: t for t in doc.tables}
    paras = {p._p: p for p in doc.paragraphs}
    pending_label = None
    for el in body.iterchildren():
        if el.tag == qn("w:p"):
            p = paras.get(el)
            if p is None:
                continue
            t = p.text.strip()
            if p.style.name.lower().startswith("heading"):
                sec = {"heading": t, "fields": []}
                out["sections"].append(sec)
            elif t[:1] in BOX_OPEN + MARKS and parse_options([t]):
                c, u, _ = parse_options([t])
                out["consents"].append({"text": (c or u)[0], "checked": bool(c)})
            elif re.search(r"data:|assinatura", t, re.I) or (t and sec["heading"] != "(intro)" and "Anos de experi" not in t):
                out["other_text"].append(t)
        elif el.tag == qn("w:tbl"):
            for row in tables[el].rows:
                cells = row.cells
                full = len({id(c._tc) for c in cells}) == 1
                if full:
                    lines = cell_lines(cells[0])
                    first = cells[0].paragraphs[0] if cells[0].paragraphs else None
                    is_label = bool(first and first.runs and first.runs[0].bold)
                    if is_label:
                        pending_label = lines[0].strip()
                    else:
                        sec["fields"].append({"label": pending_label or "?", "answer": "\n".join(l for l in lines if l.strip())})
                        pending_label = None
                    continue
                lab = cell_lines(cells[0])
                label, hint = lab[0].strip(), " ".join(x.strip() for x in lab[1:] if x.strip())
                ans = cell_lines(cells[1])
                f = {"label": label}
                if hint:
                    f["hint"] = hint
                opts = parse_options(ans)
                if opts:
                    f["checked"], f["unchecked"] = opts[0], opts[1]
                    if opts[2]:
                        f["unclear"] = opts[2]
                else:
                    txt = "\n".join(l for l in ans if l.strip()).strip()
                    f["answer"] = "" if re.fullmatch(r"(R\$|US\$)?", txt) else txt
                sec["fields"].append(f)
    js = json.dumps(out, ensure_ascii=False, indent=1)
    if "--out" in sys.argv:
        path = sys.argv[sys.argv.index("--out") + 1]
        open(path, "w", encoding="utf-8").write(js)
        print("written", path)
    print(js)


if __name__ == "__main__":
    main()
