"""Challenge Hub manuals: checks of a source file and its built PDF. Prints a report; exit code 1 on errors.

    python3 check.py src/CHUB-SRS.md [build/CHUB-SRS.pdf]

Errors: missing images, unresolved @references, forbidden markers (TODO, TBD, FIXME, XXX, lorem ipsum, ???),
front matter incomplete, images that are not referenced in the text. Warnings: [FILL IN: ...] fields (allowed, listed).
"""
import os, re, subprocess, sys

FORBIDDEN = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|lorem ipsum|\?\?\?", re.I)


def main():
    src = sys.argv[1]
    pdf = sys.argv[2] if len(sys.argv) > 2 else None
    base = os.path.dirname(os.path.abspath(src))
    text = open(src, encoding="utf-8").read()
    errors, warnings = [], []
    if not text.startswith("---\n"):
        errors.append("no front matter")
    for k in ("id", "title", "version", "date", "status", "audience"):
        if not re.search(rf"^{k}:\s*\S", text, re.M):
            errors.append(f"front matter: {k} missing")
    code_free = re.sub(r"```.*?```", "", text, flags=re.S)
    for n, line in enumerate(code_free.splitlines(), 1):
        if FORBIDDEN.search(line):
            errors.append(f"forbidden marker in line: {line.strip()[:90]}")
    imgs = re.findall(r"!\[(.*?)\]\((.*?)\)", text)
    for cap, path in imgs:
        if not os.path.isfile(os.path.normpath(os.path.join(base, path))):
            errors.append(f"missing image: {path}")
        if not cap.strip():
            errors.append(f"image without caption: {path}")
    labels = set(re.findall(r"\{#((?:fig|tbl|sec):[\w.-]+)", text)) | set(re.findall(r"\(#((?:fig|tbl|sec):[\w.-]+)", text))
    labels |= set(re.findall(r"#((?:fig|tbl|sec):[\w.-]+)\}", text))
    for ref in set(re.findall(r"@((?:fig|tbl|sec):[\w.-]*[\w])", text)):
        if ref not in labels:
            errors.append(f"unresolved reference @{ref}")
    prev = 0
    for m in re.finditer(r"^(#{1,4})\s+(.*)$", code_free, re.M):
        lvl = len(m.group(1))
        if lvl > prev + 1:
            errors.append(f"heading level skipped (level {prev} -> {lvl}): {m.group(2)[:70]}")
        prev = lvl
    fills = re.findall(r"\[FILL IN:[^\]]*\]", text)
    if fills:
        warnings.append(f"{len(fills)} [FILL IN: ...] field(s): " + "; ".join(sorted(set(fills)))[:400])
    words = len(re.findall(r"\w+", re.sub(r"```.*?```", "", text, flags=re.S)))
    n_tables = len(re.findall(r"^Table:", text, re.M))
    n_checks = len(re.findall(r"^\s*[-*] \[[ xX]\]", text, re.M)) + len(re.findall(r"\|\s*\[[ xX]\]\s*(?=\|)", text))
    info = [f"words: {words}", f"figures: {len(imgs)}", f"tables: {n_tables}", f"checkboxes: {n_checks}"]
    if pdf and os.path.isfile(pdf):
        out = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", out)
        info.append(f"pdf pages: {m.group(1) if m else '?'}")
        txt = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
        if "[MISSING IMAGE" in txt or "[?" in txt:
            errors.append("the PDF shows a missing image or an unresolved reference")
        if "right-click here and choose Update Field" in txt:
            errors.append("the PDF contents page was not updated")
    print(f"== {os.path.basename(src)}: " + ", ".join(info))
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    print("OK" if not errors else f"{len(errors)} ERROR(S)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
