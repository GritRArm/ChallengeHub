"""O-58: no text key lives in both en.json and en.teacher.json.

The web app merges both files into one table (en.json first, then the teacher file), so a key in both shows the TEACHER
wording everywhere. Found by the offline rehearsal: a pending student saw the admin hint "How the hub reaches Gogs" under
"Gogs profile address". A teacher-only variant gets its own key name.
"""
import json
from pathlib import Path

TEXTS = Path(__file__).resolve().parents[2] / "static" / "texts"


def test_O58_no_key_is_in_both_text_files():
    main = json.loads((TEXTS / "en.json").read_text(encoding="utf-8"))
    teacher = json.loads((TEXTS / "en.teacher.json").read_text(encoding="utf-8"))
    assert sorted(set(main) & set(teacher)) == []


def test_C30_every_repo_check_warning_and_every_challenge_state_has_words():
    """Found while writing CHUB-USR: the repo check showed raw codes ("contract_no_miner_class · miner.py") and the
    'scheduled' state had no name."""
    import json
    import re
    from pathlib import Path
    from hub import challenges
    root = Path(__file__).resolve().parents[2]
    texts = json.loads((root / "static/texts/en.json").read_text())
    codes = set(re.findall(r'Warning_\("([a-z_]+)"', (root / "hub/fetch.py").read_text()))
    assert codes and not [c for c in codes if f"check.warn.{c}" not in texts]
    states = {s for pair in challenges.TRANSITIONS for s in pair}
    assert not [s for s in states if f"state.{s}" not in texts and s != "archived"], states


def test_O51_every_error_code_the_server_raises_has_words():
    """Found while writing CHUB-SDD: six ApiError codes and one commit reason showed as raw codes."""
    import json
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    texts = {**json.loads((root / "static/texts/en.json").read_text()), **json.loads((root / "static/texts/en.teacher.json").read_text())}
    codes = set()
    for f in (root / "hub").rglob("*.py"):
        codes |= set(re.findall(r'ApiError\("([a-z_0-9]+)"', f.read_text()))
    assert len(codes) > 150
    assert not sorted(c for c in codes if f"errors.{c}" not in texts)
    problems = re.findall(r'Problem\("([a-z_0-9]+)"', (root / "hub/fetch.py").read_text())
    assert not sorted(c for c in set(problems) if not any(f"errors.{p}{c}" in texts for p in ("", "fetch_", "load_")))
