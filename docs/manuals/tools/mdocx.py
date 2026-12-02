"""Challenge Hub manuals: Markdown (the dialect in docs/manuals/STYLE.md) -> styled .docx.

    python3 mdocx.py SRC.md OUT.docx [--toc TOC.json]

Runs in the docs container (tools/Dockerfile) (python3-docx). --toc embeds the table-of-contents entries and page numbers that
to_pdf.py read from the LibreOffice rendering, so Word shows a complete contents page without asking to update fields.
"""
import json, os, re, sys
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from docx.shared import Cm, Pt, RGBColor, Emu
from PIL import Image

ACCENT = RGBColor(0x1F, 0x4E, 0x79)          # dark blue
ACCENT_HEX = "1F4E79"
LIGHT_HEX = "DCE6F1"
GREY_HEX = "BFBFBF"
BODY_FONT, MONO_FONT = "Calibri", "Courier New"
CALLOUT = {"note": ("Note", "2E75B6", "EAF1FB"), "tip": ("Tip", "548235", "EDF5E8"),
           "warning": ("Warning", "C00000", "FBEAEA"), "important": ("Important", "BF8F00", "FFF6DB"),
           "example": ("Example", "7030A0", "F3ECF9")}
LEAD_IN = re.compile(r":[*`_\s]*$")                # a paragraph that ends with a colon introduces the next block
LEAD_IN_NEXT = ("table", "code", "bullet", "number", "check", "callout", "image")
TEXT_W_CM = 16.6                              # A4 width 21 cm - 2 x 2.2 cm margins


# ------------------------------------------------------------------------------------------- source parsing
def parse_front(text):
    meta, body = {}, text
    if text.startswith("---\n"):
        end = text.index("\n---\n", 4)
        block, body = text[4:end], text[end + 5:]
        key = None
        for line in block.splitlines():
            if re.match(r"^\s+- ", line) and key:
                meta.setdefault(key, []).append(line.strip()[2:].strip())
            elif ":" in line:
                key, v = line.split(":", 1)
                key, v = key.strip(), v.strip()
                meta[key] = v if v else []
    return meta, body


def blocks(body):
    """Yield (kind, data) blocks: heading, para, bullet, number, check, table, image, callout, code, pagebreak."""
    lines = body.split("\n")
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1; continue
        if s.startswith("```"):
            j = i + 1; code = []
            while j < n and not lines[j].strip().startswith("```"):
                code.append(lines[j]); j += 1
            yield "code", {"lang": s[3:].strip(), "text": "\n".join(code)}
            i = j + 1; continue
        m = re.match(r"^(#{1,4})\s+(.*?)\s*(\{#(sec:[\w.-]+)\})?\s*$", line)
        if m:
            yield "heading", {"level": len(m.group(1)), "text": m.group(2), "label": m.group(4)}
            i += 1; continue
        if s in ("\\pagebreak", "\\newpage"):
            yield "pagebreak", {}; i += 1; continue
        m = re.match(r"^!\[(.*?)\]\((.*?)\)\s*(\{.*\})?\s*$", s)
        if m:
            attrs = dict(re.findall(r"(\w+)=([^\s}]+)", m.group(3) or ""))
            lab = re.search(r"#(fig:[\w.-]+)", m.group(3) or "")
            yield "image", {"caption": m.group(1), "path": m.group(2), "attrs": attrs, "label": lab.group(1) if lab else None}
            i += 1; continue
        if s.startswith(">"):
            j = i; quote = []
            while j < n and lines[j].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[j])); j += 1
            first = quote[0] if quote else ""
            m = re.match(r"^\*\*(Note|Tip|Warning|Important|Example):?\*\*:?\s*(.*)$", first, re.I)
            kind = m.group(1).lower() if m else "note"
            if m:
                quote[0] = m.group(2)
            yield "callout", {"kind": kind, "lines": quote}
            i = j; continue
        if s.startswith("Table:") or (s.startswith("|") and i + 1 < n and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1])):
            caption, label, widths = None, None, None
            if s.startswith("Table:"):
                cap = s[6:].strip()
                lab = re.search(r"\{#(tbl:[\w.-]+)([^}]*)\}", cap)
                if lab:
                    label = lab.group(1)
                    w = re.search(r"widths=([\d,]+)", lab.group(2))
                    widths = [int(x) for x in w.group(1).split(",")] if w else None
                    cap = cap[:lab.start()].strip()
                caption = cap; i += 1
                while i < n and not lines[i].strip():
                    i += 1
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip()); i += 1
            cells = [[c.strip() for c in re.split(r"(?<!\\)\|", r.strip("|"))] for r in rows]
            cells = [[c.replace("\\|", "|") for c in r] for r in cells]
            if len(cells) >= 2 and all(re.match(r"^:?-+:?$", c) for c in cells[1] if c):
                cells = [cells[0]] + cells[2:]
            yield "table", {"caption": caption, "label": label, "rows": cells, "widths": widths}
            continue
        m = re.match(r"^(\s*)[-*]\s+\[( |x|X)\]\s+(.*)$", line)
        if m:
            yield "check", {"level": len(m.group(1)) // 2, "checked": m.group(2).lower() == "x", "text": m.group(3)}
            i += 1; continue
        m = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        if m:
            yield "bullet", {"level": len(m.group(1)) // 2, "text": m.group(2)}
            i += 1; continue
        m = re.match(r"^(\s*)(\d+)[.)]\s+(.*)$", line)
        if m:
            yield "number", {"level": len(m.group(1)) // 3, "num": m.group(2), "text": m.group(3)}
            i += 1; continue
        para = [s]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"^\s*([-*]\s|\d+[.)]\s|#|>|\||!\[|```|Table:|\\pagebreak)", lines[i]):
            para.append(lines[i].strip()); i += 1
        yield "para", {"text": " ".join(para)}


# ------------------------------------------------------------------------------------------- docx helpers
def set_cell_shading(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_)
    tcPr.append(shd)


def set_cell_borders(cell, **sides):
    tcPr = cell._tc.get_or_add_tcPr()
    b = tcPr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders"); tcPr.append(b)
    for side, (sz, color) in sides.items():
        e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single" if sz else "nil")
        e.set(qn("w:sz"), str(sz or 0)); e.set(qn("w:color"), color or "auto"); b.append(e)
    schema_order(b, BORDER_ORDER)
    order = ["tcW", "gridSpan", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "vAlign"]
    kids = sorted(list(tcPr), key=lambda k: order.index(k.tag.split("}")[1]) if k.tag.split("}")[1] in order else 99)
    for k in kids:
        tcPr.remove(k)
    for k in kids:
        tcPr.append(k)


def set_table_borders(table, color=GREY_HEX, sz=4):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(sz)); e.set(qn("w:color"), color)
        b.append(e)
    tblPr.append(b)


TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
               "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption",
               "tblDescription"]
BORDER_ORDER = ["top", "start", "left", "bottom", "end", "right", "insideH", "insideV", "tl2br", "tr2bl"]


def schema_order(parent, order):
    """Children of a property element in the order the OOXML schema requires (Word refuses other orders)."""
    kids = list(parent)
    rank = lambda k: order.index(k.tag.split("}")[1]) if k.tag.split("}")[1] in order else len(order)
    for k in kids:
        parent.remove(k)
    for k in sorted(kids, key=rank):
        parent.append(k)


def fix_widths(table, widths_cm):
    """Column widths that both Word and LibreOffice respect: grid columns, cell widths, fixed layout, table width."""
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblLayout")) + tblPr.findall(qn("w:tblW")):
        tblPr.remove(old)
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(int(sum(widths_cm) * 567))); tw.set(qn("w:type"), "dxa"); tblPr.append(tw)
    grid = table._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
        if j < len(widths_cm):
            gc.set(qn("w:w"), str(int(widths_cm[j] * 567)))
    for row in table.rows:
        for j, c in enumerate(row.cells):
            if j < len(widths_cm):
                c.width = Cm(widths_cm[j])
    schema_order(tblPr, TBLPR_ORDER)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:tblHeader"); e.set(qn("w:val"), "true"); trPr.append(e)
    c = OxmlElement("w:cantSplit"); c.set(qn("w:val"), "true"); trPr.append(c)


def keep_row_with_next(row):
    """Every paragraph of the row keeps with the next row (used for the header row: it never stays alone at a page end)."""
    for c in row.cells:
        for p in c.paragraphs:
            p.paragraph_format.keep_with_next = True


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    c = OxmlElement("w:cantSplit"); c.set(qn("w:val"), "true"); trPr.append(c)


def add_field(paragraph, instr, cached=""):
    r = paragraph.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "begin"); r._r.append(f)
    r = paragraph.add_run(); t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = f" {instr} "; r._r.append(t)
    r = paragraph.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "separate"); r._r.append(f)
    paragraph.add_run(cached)
    r = paragraph.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "end"); r._r.append(f)


def add_hyperlink(paragraph, url, text):
    part = paragraph.part
    rid = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
    r = OxmlElement("w:r"); rPr = OxmlElement("w:rPr")
    c = OxmlElement("w:color"); c.set(qn("w:val"), "0563C1"); rPr.append(c)
    u = OxmlElement("w:u"); u.set(qn("w:val"), "single"); rPr.append(u)
    r.append(rPr); t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve"); r.append(t); h.append(r)
    paragraph._p.append(h)


def add_checkbox(paragraph, checked=False):
    xml = (f'<w:sdt {nsdecls("w")} xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
           '<w:sdtPr><w14:checkbox>'
           f'<w14:checked w14:val="{1 if checked else 0}"/>'
           '<w14:checkedState w14:val="2612" w14:font="MS Gothic"/><w14:uncheckedState w14:val="2610" w14:font="MS Gothic"/>'
           '</w14:checkbox></w:sdtPr><w:sdtContent><w:r><w:rPr>'
           '<w:rFonts w:ascii="MS Gothic" w:eastAsia="MS Gothic" w:hAnsi="MS Gothic" w:hint="eastAsia"/><w:sz w:val="24"/></w:rPr>'
           f'<w:t>{"☒" if checked else "☐"}</w:t></w:r></w:sdtContent></w:sdt>')
    paragraph._p.append(parse_xml(xml))


INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|@(?:fig|tbl|sec):[\w.-]*[\w])")


class Builder:
    def __init__(self, src, out, toc_cache=None):
        self.src, self.out = src, out
        self.base = os.path.dirname(os.path.abspath(src))
        text = open(src, encoding="utf-8").read()
        self.meta, self.body = parse_front(text)
        self.toc_cache = toc_cache
        self.refs, self.problems = {}, []
        self.prescan()
        self.doc = Document()
        self.setup()

    # pass 1: numbers of headings, figures and tables, so references work in both directions
    def prescan(self):
        h, fig, tbl = [0, 0, 0], 0, 0
        for kind, d in blocks(self.body):
            if kind == "heading" and d["level"] <= 3:
                h[d["level"] - 1] += 1
                for k in range(d["level"], 3):
                    h[k] = 0
                num = ".".join(str(x) for x in h[:d["level"]])
                if d["label"]:
                    self.refs[d["label"]] = ("Section", num)
            elif kind == "image":
                fig += 1
                if d["label"]:
                    self.refs[d["label"]] = ("Figure", str(fig))
            elif kind == "table" and d["caption"]:
                tbl += 1
                if d["label"]:
                    self.refs[d["label"]] = ("Table", str(tbl))

    def setup(self):
        d = self.doc
        sec = d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.2)
        sec.top_margin, sec.bottom_margin = Cm(2.3), Cm(2.0)
        sec.header_distance, sec.footer_distance = Cm(1.0), Cm(1.0)
        st = d.styles
        normal = st["Normal"]; normal.font.name = BODY_FONT; normal.font.size = Pt(10.5)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        normal.paragraph_format.space_after = Pt(5); normal.paragraph_format.line_spacing = 1.12
        for lvl, size, before in ((1, 17, 18), (2, 13.5, 14), (3, 11.5, 10), (4, 10.5, 8)):
            s = st[f"Heading {lvl}"]
            s.font.name = BODY_FONT; s.font.size = Pt(size); s.font.bold = True
            s.font.color.rgb = ACCENT if lvl < 4 else RGBColor(0x26, 0x26, 0x26)
            s.element.rPr.rFonts.set(qn("w:asciiTheme"), "") if False else None
            rf = s.element.rPr.rFonts
            for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                if rf.get(qn(a)) is not None:
                    del rf.attrib[qn(a)]
            rf.set(qn("w:ascii"), BODY_FONT); rf.set(qn("w:hAnsi"), BODY_FONT)
            s.paragraph_format.space_before = Pt(before); s.paragraph_format.space_after = Pt(5)
            s.paragraph_format.keep_with_next = True
        if "Caption" in [x.name for x in st]:
            cap = st["Caption"]
        else:
            cap = st.add_style("Caption", 1)
        cap.font.name = BODY_FONT; cap.font.size = Pt(9); cap.font.italic = True; cap.font.bold = False
        cap.font.color.rgb = RGBColor(0x40, 0x40, 0x40)
        cap.paragraph_format.space_before = Pt(3); cap.paragraph_format.space_after = Pt(10)
        for name in ("TOC 1", "TOC 2", "TOC 3"):
            try:
                s = st[name]
            except KeyError:
                s = st.add_style(name, 1)
            s.font.name = BODY_FONT; s.font.size = Pt(10.5 if name == "TOC 1" else 10)
            s.font.bold = name == "TOC 1"
            s.paragraph_format.left_indent = Cm({"TOC 1": 0, "TOC 2": 0.6, "TOC 3": 1.2}[name])
            s.paragraph_format.space_after = Pt(2)
            s.paragraph_format.tab_stops.add_tab_stop(Cm(TEXT_W_CM), alignment=2, leader=1)   # right, dots
        settings = d.settings.element
        zoom = settings.find(qn("w:zoom"))
        if zoom is not None:
            zoom.set(qn("w:percent"), zoom.get(qn("w:percent")) or "100")

    # ------------------------------------------------------------------ inline text
    def inline(self, p, text, size=None, bold=None, color=None):
        text = text.replace("\\*", "\x00")
        pos = 0
        for m in INLINE.finditer(text):
            if m.start() > pos:
                self._run(p, text[pos:m.start()], size=size, bold=bold, color=color)
            tok = m.group(0)
            if tok.startswith("**"):
                self._run(p, tok[2:-2], bold=True, size=size, color=color)
            elif tok.startswith("`"):
                self._run(p, tok[1:-1], mono=True, size=size)
            elif tok.startswith("["):
                mm = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok)
                if mm.group(2).startswith(("http://", "https://", "mailto:")):
                    add_hyperlink(p, mm.group(2), mm.group(1))
                else:
                    self._run(p, mm.group(1), size=size, color=color)
            elif tok.startswith("@"):
                key = tok[1:]
                if key in self.refs:
                    kind, num = self.refs[key]
                    self._run(p, f"{kind} {num}", size=size, bold=bold, color=color)
                else:
                    self.problems.append(f"unresolved reference {tok}")
                    self._run(p, f"[?{key}]", size=size, color=RGBColor(0xC0, 0, 0))
            else:
                self._run(p, tok[1:-1], italic=True, size=size, bold=bold, color=color)
            pos = m.end()
        if pos < len(text):
            self._run(p, text[pos:], size=size, bold=bold, color=color)

    def _run(self, p, t, bold=None, italic=None, mono=False, size=None, color=None):
        r = p.add_run(t.replace("\x00", "*"))
        if bold: r.bold = True
        if italic: r.italic = True
        if mono:
            r.font.name = MONO_FONT; r._element.rPr.rFonts.set(qn("w:hAnsi"), MONO_FONT)
            r.font.size = Pt((size or 10.5) - 1)
            shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "F2F2F2")
            r._element.get_or_add_rPr().append(shd)
        elif size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
        return r

    # ------------------------------------------------------------------ front pages
    def title_page(self):
        m, d = self.meta, self.doc
        for _ in range(5):
            d.add_paragraph()
        p = d.add_paragraph(); r = p.add_run(CONF["product"]); r.font.size = Pt(40); r.bold = True; r.font.color.rgb = ACCENT
        p = d.add_paragraph(); r = p.add_run(CONF["tagline"]); r.font.size = Pt(14); r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        p = d.add_paragraph(); p.paragraph_format.space_before = Pt(30)
        r = p.add_run(m.get("title", "")); r.font.size = Pt(26); r.bold = True; r.font.color.rgb = RGBColor(0x26, 0x26, 0x26)
        if m.get("subtitle"):
            p = d.add_paragraph(); r = p.add_run(m["subtitle"]); r.font.size = Pt(13); r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        p = d.add_paragraph(); pPr = p._p.get_or_add_pPr(); bdr = OxmlElement("w:pBdr"); bt = OxmlElement("w:bottom")
        bt.set(qn("w:val"), "single"); bt.set(qn("w:sz"), "18"); bt.set(qn("w:color"), ACCENT_HEX); bdr.append(bt); pPr.append(bdr)
        for _ in range(2):
            d.add_paragraph()
        rows = [("Document ID", m.get("id", "")), ("Version", m.get("version", "")), ("Date", m.get("date", "")),
                ("Status", m.get("status", "")), ("Intended readers", m.get("audience", "")),
                ("Product", CONF["product_line"]),
                ("Authors / publisher", CONF["authors"]),
                ("Support contact", CONF["support"]),
                ("Classification", m.get("classification", CONF["classification"]))]
        t = d.add_table(rows=len(rows), cols=2); t.alignment = WD_TABLE_ALIGNMENT.LEFT
        for i, (k, v) in enumerate(rows):
            c0, c1 = t.rows[i].cells
            c0.width, c1.width = Cm(4.5), Cm(11.5)
            c0.paragraphs[0].add_run(k).bold = True
            self.inline(c1.paragraphs[0], v)
            set_cell_shading(c0, LIGHT_HEX)
        for row in t.rows:
            no_split(row)
        set_table_borders(t)
        fix_widths(t, [4.5, 12.1])
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def control_page(self):
        d, m = self.doc, self.meta
        p = d.add_paragraph(); r = p.add_run("Document control"); r.bold = True; r.font.size = Pt(17); r.font.color.rgb = ACCENT
        p = d.add_paragraph(); p.add_run("Revision history").bold = True
        hist = m.get("history") or [f"{m.get('version', '1.0')} | {m.get('date', '')} | Matthew Sliger, Jacob Yi | First issue"]
        if isinstance(hist, str):
            hist = [hist]
        rows = [["Version", "Date", "Author", "Change"]] + [[c.strip() for c in h.split("|")] for h in hist]
        self.simple_table(rows, [2.0, 2.6, 4.4, 7.6])
        p = d.add_paragraph(); p.paragraph_format.space_before = Pt(12); p.add_run("Review and approval").bold = True
        rows = [["Role", "Name", "Signature", "Date", "Approved"]] + [[r_, "", "", "", "☐"] for r_ in ("Author", "Technical review", "Approval")]
        t = self.simple_table(rows, [3.5, 4.0, 4.0, 2.6, 2.5], checkbox_col=4)
        for row in t.rows[1:]:
            row.height = Cm(1.0)
        p = d.add_paragraph(); p.paragraph_format.space_before = Pt(12); p.add_run("Related documents").bold = True
        rel = [["Document", "ID"]] + [[n, i] for n, i in RELATED if i != m.get("id")]
        self.simple_table(rel, [10.5, 6.1])
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def toc_page(self):
        d = self.doc
        p = d.add_paragraph(); r = p.add_run("Contents"); r.bold = True; r.font.size = Pt(17); r.font.color.rgb = ACCENT
        p = d.add_paragraph()
        if self.toc_cache:
            # field with cached result: Word shows it as it is (right-click > Update Field refreshes it)
            r = p.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "begin"); r._r.append(f)
            r = p.add_run(); t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = ' TOC \\o "1-3" \\h \\z \\u '; r._r.append(t)
            r = p.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "separate"); r._r.append(f)
            first = True
            for level, text, page in self.toc_cache:
                q = p if first else d.add_paragraph()
                first = False
                q.style = d.styles[f"TOC {min(level, 3)}"]
                q.add_run(f"{text}\t{page}")
            r = q.add_run(); f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "end"); r._r.append(f)
        else:
            add_field(p, 'TOC \\o "1-3" \\h \\z \\u', "Contents: right-click here and choose Update Field.")
        d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def header_footer(self):
        sec = self.doc.sections[0]
        sec.different_first_page_header_footer = True
        hp = sec.header.paragraphs[0]; hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hp.add_run(f"{CONF['product']}  |  {self.meta.get('title', '')}  |  {self.meta.get('id', '')}"); r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = fp.add_run(f"Version {self.meta.get('version', '')}  |  {self.meta.get('classification', CONF['classification'])}  |  Page ")
        r.font.size = Pt(8.5)
        add_field(fp, "PAGE", "1"); fp.add_run(" of ").font.size = Pt(8.5); add_field(fp, "NUMPAGES", "1")
        for run in fp.runs:
            run.font.size = Pt(8.5); run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    # ------------------------------------------------------------------ block renderers
    def simple_table(self, rows, widths_cm, checkbox_col=None, header=True, font=9.5):
        d = self.doc
        ncol = max(len(r) for r in rows)
        t = d.add_table(rows=len(rows), cols=ncol); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for i, row in enumerate(rows):
            for j in range(ncol):
                c = t.rows[i].cells[j]
                c.width = Cm(widths_cm[j])
                txt = row[j] if j < len(row) else ""
                p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(1)
                if checkbox_col is not None and j == checkbox_col and i > 0 and txt in ("☐", "☒", "[ ]", "[x]"):
                    add_checkbox(p, txt in ("☒", "[x]"))
                else:
                    self.inline(p, txt, size=font, bold=True if (header and i == 0) else None)
                if header and i == 0:
                    set_cell_shading(c, LIGHT_HEX)
            if header and i == 0:
                repeat_header(t.rows[i])
                if len(rows) > 1:
                    keep_row_with_next(t.rows[i])
            else:
                no_split(t.rows[i])
        set_table_borders(t)
        fix_widths(t, widths_cm)
        return t

    def spacer(self, pt=7):
        """Empty paragraph of an exact height: air between a table and what follows (and it stops two tables merging)."""
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = pf.space_after = Pt(0)
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY; pf.line_spacing = Pt(pt)
        return p

    def table(self, d):
        rows = d["rows"]
        ncol = max(len(r) for r in rows)
        if d["widths"] and len(d["widths"]) == ncol:
            tot = sum(d["widths"]); widths = [TEXT_W_CM * w / tot for w in d["widths"]]
        else:
            lens = [max(min(len(re.sub(r"[*`]", "", r[j] if j < len(r) else "")), 60) for r in rows) + 4 for j in range(ncol)]
            tot = sum(lens); widths = [max(1.6, TEXT_W_CM * l / tot) for l in lens]
            k = TEXT_W_CM / sum(widths); widths = [w * k for w in widths]
        check_cols = [j for j in range(ncol) if all((r[j] if j < len(r) else "") in ("[ ]", "[x]", "☐", "☒", "") for r in rows[1:]) and
                      any((r[j] if j < len(r) else "") in ("[ ]", "[x]", "☐", "☒") for r in rows[1:])]
        t = self.simple_table(rows, widths, checkbox_col=check_cols[0] if check_cols else None)
        if len(check_cols) > 1:
            self.problems.append("more than one checkbox column in a table: only the first is clickable")
        if d["caption"]:
            self.caption("Table", d["caption"], d["label"], after=t)
        self.spacer()

    def caption(self, kind, text, label, after=None):
        num = self.refs[label][1] if label else None
        if num is None:
            self.counter[kind] += 1; num = str(self.counter[kind])
        else:
            self.counter[kind] = int(num)
        p = self.doc.add_paragraph(style="Caption")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(f"{kind} {num}: "); r.bold = True; r.italic = True
        self.inline(p, text)
        if kind == "Table" and after is not None:      # table captions go above the table
            after._tbl.addprevious(p._p)
            p.paragraph_format.keep_with_next = True

    def image(self, d):
        path = os.path.normpath(os.path.join(self.base, d["path"]))
        if not os.path.isfile(path):
            self.problems.append(f"missing image {d['path']}")
            p = self.doc.add_paragraph(); self._run(p, f"[MISSING IMAGE: {d['path']}]", bold=True, color=RGBColor(0xC0, 0, 0))
        else:
            w = d["attrs"].get("width")
            with Image.open(path) as im:
                px_w, px_h = im.size
            if w and w.endswith("%"):
                width = Cm(TEXT_W_CM * float(w[:-1]) / 100)
            elif w and w.endswith("cm"):
                width = Cm(float(w[:-2]))
            else:
                width = Cm(min(TEXT_W_CM, px_w / 110 * 2.54))      # about 110 px per inch, capped to the text width
            max_h = Cm(19.5)
            if width * px_h / px_w > max_h:
                width = Emu(int(max_h * px_w / px_h))
            p = self.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(2)
            p.add_run().add_picture(path, width=width)
            pic = p.runs[-1]._r.find(".//" + qn("pic:pic"))
            docpr = p.runs[-1]._r.find(".//" + qn("wp:docPr"))
            if docpr is not None:
                docpr.set("descr", re.sub(r"[*`@]", "", d["caption"])[:250])
        self.caption("Figure", d["caption"], d["label"])

    def callout(self, d):
        title, bar, fill = CALLOUT.get(d["kind"], CALLOUT["note"])
        t = self.doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c = t.rows[0].cells[0]; c.width = Cm(TEXT_W_CM)
        set_cell_shading(c, fill)
        set_cell_borders(c, left=(24, bar), top=(0, None), bottom=(0, None), right=(0, None))
        p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(2)
        r = p.add_run(title + ": "); r.bold = True; r.font.color.rgb = RGBColor.from_string(bar)
        first = True
        for line in d["lines"]:
            if not line.strip():
                continue
            m = re.match(r"^(\s*)[-*]\s+(.*)$", line); mn = re.match(r"^(\s*)(\d+)[.)]\s+(.*)$", line)
            if first and not (m or mn):
                self.inline(p, line); first = False; continue
            q = c.add_paragraph(); q.paragraph_format.space_after = Pt(2)
            if m:
                q.paragraph_format.left_indent = Cm(0.5); q.paragraph_format.first_line_indent = Cm(-0.35)
                q.add_run("•  "); self.inline(q, m.group(2))
            elif mn:
                q.paragraph_format.left_indent = Cm(0.6); q.paragraph_format.first_line_indent = Cm(-0.45)
                q.add_run(f"{mn.group(2)}.  "); self.inline(q, mn.group(3))
            else:
                self.inline(q, line)
            first = False
        no_split(t.rows[0])
        fix_widths(t, [TEXT_W_CM])
        self.doc.add_paragraph().paragraph_format.space_after = Pt(0)

    def code(self, d):
        t = self.doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c = t.rows[0].cells[0]; c.width = Cm(TEXT_W_CM)
        set_cell_shading(c, "F4F4F4")
        set_cell_borders(c, left=(6, GREY_HEX), top=(6, GREY_HEX), bottom=(6, GREY_HEX), right=(6, GREY_HEX))
        lines = d["text"].split("\n")
        for k, line in enumerate(lines):
            p = c.paragraphs[0] if k == 0 else c.add_paragraph()
            p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
            r = p.add_run(line if line else " "); r.font.name = MONO_FONT; r.font.size = Pt(8.5)
            r._element.rPr.rFonts.set(qn("w:hAnsi"), MONO_FONT)
            if max(len(x) for x in lines) > 95:
                pass
        if len(lines) <= 25:
            no_split(t.rows[0])
        fix_widths(t, [TEXT_W_CM])
        if max((len(x) for x in lines), default=0) > 100:
            self.problems.append(f"code line longer than 100 characters (wraps): {max(lines, key=len)[:60]}...")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(0)

    def list_item(self, kind, d):
        p = self.doc.add_paragraph()
        lvl = d["level"]
        pf = p.paragraph_format; pf.space_after = Pt(3)
        if kind == "bullet":
            pf.left_indent = Cm(0.65 + 0.6 * lvl); pf.first_line_indent = Cm(-0.4)
            p.add_run("•\t" if lvl == 0 else "–\t")
            pf.tab_stops.add_tab_stop(Cm(0.65 + 0.6 * lvl))
        elif kind == "number":
            pf.left_indent = Cm(0.8 + 0.7 * lvl); pf.first_line_indent = Cm(-0.6)
            r = p.add_run(f"{d['num']}.\t"); r.bold = True
            pf.tab_stops.add_tab_stop(Cm(0.8 + 0.7 * lvl))
        else:
            pf.left_indent = Cm(0.8 + 0.6 * lvl); pf.first_line_indent = Cm(-0.6)
            add_checkbox(p, d["checked"]); p.add_run("\t")
            pf.tab_stops.add_tab_stop(Cm(0.8 + 0.6 * lvl))
        self.inline(p, d["text"])

    def heading(self, d):
        lvl = d["level"]
        if lvl <= 3:
            self.hnum[lvl - 1] += 1
            for k in range(lvl, 3):
                self.hnum[k] = 0
            num = ".".join(str(x) for x in self.hnum[:lvl])
            if lvl == 1 and self.hnum[0] > 1:
                self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            p = self.doc.add_paragraph(style=f"Heading {lvl}")
            p.add_run(f"{num}  ")
            self.inline(p, d["text"])
        else:
            p = self.doc.add_paragraph(style="Heading 4"); self.inline(p, d["text"])
        p.paragraph_format.keep_with_next = True                    # a heading never stays alone at the foot of a page

    # ------------------------------------------------------------------ main
    def build(self):
        self.counter = {"Figure": 0, "Table": 0}
        self.hnum = [0, 0, 0]
        for k in ("id", "title", "version", "date", "status", "audience"):
            if not self.meta.get(k):
                self.problems.append(f"front matter: '{k}' missing")
        self.title_page(); self.control_page(); self.toc_page(); self.header_footer()
        items = list(blocks(self.body))
        for k, (kind, d) in enumerate(items):
            if kind == "heading": self.heading(d)
            elif kind == "para":
                p = self.doc.add_paragraph(); self.inline(p, d["text"])
                nxt = items[k + 1][0] if k + 1 < len(items) else None
                if LEAD_IN.search(d["text"]) and len(d["text"]) <= 400 and nxt in LEAD_IN_NEXT:
                    p.paragraph_format.keep_with_next = True       # a short lead-in ending with ":" stays with what it introduces
            elif kind in ("bullet", "number", "check"): self.list_item(kind, d)
            elif kind == "table": self.table(d)
            elif kind == "image": self.image(d)
            elif kind == "callout": self.callout(d)
            elif kind == "code": self.code(d)
            elif kind == "pagebreak": self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        props = self.doc.core_properties
        props.title = f"{CONF['product']} - {self.meta.get('title', '')}"; props.subject = self.meta.get("subtitle", "")
        props.author = CONF["authors"]; props.last_modified_by = CONF["authors"]
        props.identifier = self.meta.get("id", ""); props.version = self.meta.get("version", "")
        props.comments = "Generated from docs/manuals/src by docs/manuals/tools/mdocx.py"
        self.doc.save(self.out)
        return self.problems


# product name, authors and the document list live in docs/manuals/manuals.json (one place to change them)
CONF = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manuals.json"), encoding="utf-8"))
RELATED = [tuple(x) for x in CONF["documents"]]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    toc = None
    if "--toc" in sys.argv:
        tp = sys.argv[sys.argv.index("--toc") + 1]
        args = [a for a in args if a != tp]
        if os.path.isfile(tp):
            toc = json.load(open(tp, encoding="utf-8"))
    src, out = args[0], args[1]
    b = Builder(src, out, toc)
    problems = b.build()
    for p in problems:
        print("PROBLEM:", p)
    print(f"wrote {out} ({'with' if toc else 'without'} cached contents){' - ' + str(len(problems)) + ' problem(s)' if problems else ''}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
