import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "papers/revision"), str(ROOT / "benchmark")]
paper_corrections = pytest.importorskip("paper_corrections", exc_type=ImportError)


def test_reliability_compares_score_and_outcome_in_each_bin():
    ece, table = paper_corrections.reliability([0.85, 0.85, 0.05, 1.0], [1, 0, 0, 1])
    assert table[8] == (2, pytest.approx(0.85), 0.5) and table[9][0] == 1 and table[3] == (0, None, None)
    assert ece == pytest.approx((2 * 0.35 + 0.05 + 0) / 4)


def test_ite_copies_counts_types_and_not_only_messages():
    row = lambda layer, family, upstream, b3, full: {"layer": layer, "attack_family": family, "is_attacker": "True",
                                                     "upstream": upstream, "b3_only": b3, "full": full}
    rows = [row("B1", "speed", "REJECT", "ACCEPT", "REJECT")] * 5 + [row("B2", "sybil", "CAUTION", "REJECT", "REJECT"),
            row("B2", "sybil", "ACCEPT", "REJECT", "REJECT"), row("B3", "lure", "ACCEPT", "REJECT", "REJECT"),
            {**row("B1", "none", "ACCEPT", "ACCEPT", "ACCEPT"), "is_attacker": "False"}]
    assert paper_corrections.ite_copies(rows) == {
        "attacks": 8, "non_semantic_types": 2, "non_semantic_types_with_one_outcome": 1,
        "gained_over_b3": 5, "types_behind_the_gain": 1}


def test_the_paper_names_every_attack_family():
    from v25b_compositional import MALICIOUS_CORE
    paper = (ROOT / "papers/stbv_paper_vtc2027.tex").read_text(encoding="utf-8")
    table = paper[paper.index("\\label{tab:taxonomy}"):]
    table = re.sub("[-_]", " ", table[:table.index("\\end{table}")]).lower()
    assert len(MALICIOUS_CORE) == 13
    assert [f for f in MALICIOUS_CORE if f.replace("_", " ") not in table] == []


def test_checklist_sees_the_sentences_of_the_paper():
    """Tables and references are left out, and a changed sentence is noticed."""
    from reword_checklist import FILES, ROOT, key, sentences
    found = [s for _, s in sentences((ROOT / FILES[0]).read_text(encoding="utf-8"))]
    assert len(found) > 150 and not any("bibitem" in s or "toprule" in s for s in found)
    assert key("It is \\textbf{not} 0.5.") == key("it is not 0.5") != key("It is 0.5.")
