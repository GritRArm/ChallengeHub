#!/bin/bash
# inside the docs container, in /m (= docs/manuals): build the named documents (default: every src/*.md)
# Exit code 1 (build.sh fails) when the checker reports ERROR(s), when the Word file or the PDF cannot be made,
# or when the Word schema check does not pass. PROBLEM lines of the Word builder (for example a code line longer
# than 100 characters) are printed but do not fail the build.
cd /m
names=("$@"); [ ${#names[@]} -eq 0 ] && names=($(ls src/*.md | xargs -n1 basename | sed 's/\.md$//'))
rc=0
for n in "${names[@]}"; do
  echo "######## $n"
  # a LibreOffice lock left by a killed run makes the headless load ask "file in use?" and fail (seen 2026-12-02)
  rm -f "build/.~lock.$n.docx#" "build/.~lock.$n.pdf#"
  if [ ! -f src/$n.md ]; then echo "ERROR: src/$n.md does not exist"; rc=1; continue; fi
  python3 tools/mdocx.py src/$n.md build/$n.docx >/dev/null || true             # pass 1 (problems are reported by pass 2 and check.py)
  python3 tools/to_pdf.py build/$n.docx >/dev/null 2>&1                          # PDF + contents entries
  python3 tools/mdocx.py src/$n.md build/$n.docx --toc build/$n.toc.json > build/$n.mdocx.log 2>&1   # pass 2: Word file with the contents
  grep -q "^wrote " build/$n.mdocx.log || { echo "ERROR: the Word file was not made"; rc=1; }
  grep -v "^wrote " build/$n.mdocx.log | head -20; grep "^wrote " build/$n.mdocx.log; rm -f build/$n.mdocx.log
  rm -f build/$n.pdf; python3 tools/to_pdf.py build/$n.docx 2>&1 | tail -1                           # final PDF
  [ -s build/$n.pdf ] || { echo "ERROR: build/$n.pdf was not made"; rc=1; }
  rm -rf build/pages/$n && mkdir -p build/pages/$n && pdftoppm -r 60 -png build/$n.pdf build/pages/$n/p
  python3 tools/check.py src/$n.md build/$n.pdf || rc=1
  if [ -f /sk/scripts/office/validate.py ]; then
    python3 /sk/scripts/office/validate.py build/$n.docx > build/$n.schema.log 2>&1 || rc=1
    grep -v "^Paragraphs" build/$n.schema.log | sed 's/^/docx schema: /' | head -6
    grep -q "All validations PASSED" build/$n.schema.log || { echo "ERROR: the Word schema check did not pass"; rc=1; }
    rm -f build/$n.schema.log
  fi
done
exit $rc
