"""Challenge Hub manuals: .docx -> .pdf with LibreOffice (in the docs container), tables of contents and page fields
updated, PDF bookmarks from the headings. Also writes <name>.toc.json (level, text, page) for mdocx.py --toc.

    python3 to_pdf.py build/CHUB-SRS.docx [more.docx ...]
"""
import json, os, re, subprocess, sys, time

import uno
from com.sun.star.beans import PropertyValue


def prop(name, value):
    p = PropertyValue(); p.Name = name; p.Value = value
    return p


def connect(port):
    proc = subprocess.Popen(["soffice", "--headless", "--invisible", "--nologo", "--norestore", "--nodefault",
                             f"--accept=socket,host=127.0.0.1,port={port};urp;"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(90):
        try:
            ctx = resolver.resolve(f"uno:socket,host=127.0.0.1,port={port};urp;StarOffice.ComponentContext")
            return proc, ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        except Exception:
            time.sleep(1)
    proc.kill()
    raise SystemExit("LibreOffice did not start")


def toc_entries(doc):
    idx = doc.getDocumentIndexes()
    out = []
    for i in range(idx.getCount()):
        t = idx.getByIndex(i)
        if "ContentIndex" not in t.getImplementationName() and "ContentIndex" not in str(t.getSupportedServiceNames()):
            continue
        for line in t.getAnchor().getString().split("\n"):
            line = line.strip()
            if not line or "\t" not in line:
                continue
            text, page = line.rsplit("\t", 1)
            m = re.match(r"^(\d+(?:\.\d+)*)\s", text)
            level = (m.group(1).count(".") + 1) if m else 1
            out.append([level, text.strip(), page.strip()])
    return out


def main():
    files = sys.argv[1:]
    proc, desktop = connect(2002 + os.getpid() % 500)
    try:
        for f in files:
            url = uno.systemPathToFileUrl(os.path.abspath(f))
            doc = desktop.loadComponentFromURL(url, "_blank", 0, (prop("Hidden", True),))
            idx = doc.getDocumentIndexes()
            for _ in range(2):                         # twice: the contents pages themselves move the page numbers
                for i in range(idx.getCount()):
                    idx.getByIndex(i).update()
                doc.getTextFields().refresh()
            toc = toc_entries(doc)
            pdf = os.path.splitext(f)[0] + ".pdf"
            fd = uno.Any("[]com.sun.star.beans.PropertyValue", tuple([prop("ExportBookmarks", True), prop("UseTaggedPDF", True),
                                                                     prop("ExportFormFields", False), prop("Quality", 92)]))
            doc.storeToURL(uno.systemPathToFileUrl(os.path.abspath(pdf)), (prop("FilterName", "writer_pdf_Export"), prop("FilterData", fd)))
            doc.close(True)
            with open(os.path.splitext(f)[0] + ".toc.json", "w", encoding="utf-8") as fh:
                json.dump(toc, fh, indent=0)
            print(f"wrote {pdf} ({len(toc)} contents entries)")
    finally:
        try:
            desktop.terminate()
        except Exception:
            pass
        proc.wait(timeout=30)


if __name__ == "__main__":
    main()
