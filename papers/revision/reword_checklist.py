"""List every sentence of the paper that is not in the team's version 0626bace, for rewording by the authors.

    python papers/revision/reword_checklist.py
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "0626bace"  # the last version of the paper that was not edited with an AI assistant on this branch
FILES = ["papers/stbv_paper_vtc2027.tex", "papers/revision/field_study.tex"]
PLACES = r"\\(?:sub)?section\*?\{([^}]*)\}|\\begin\{(abstract)\}"


def sentences(text):
    """(section, sentence), without tables, figures, formulas and references."""
    text = text.split(r"\begin{thebibliography}")[0].split(r"\maketitle")[-1]
    text = re.sub(r"(?m)(?<!\\)%.*$", "", text)
    for name in ("tikzpicture", "tabular", "align", "equation", "algorithmic"):
        text = re.sub(r"\\begin\{%s\}.*?\\end\{%s\}" % (name, name), "\n\n", text, flags=re.S)
    place, result = "Start", []
    for part in re.split(r"(?=\\(?:sub)?section\*?\{|\\begin\{abstract\})|\n\s*\n|\\item|(?=\\caption)", text):
        found = re.match(PLACES, part)
        if found:
            place, part = found[1] or "Abstract", part[found.end():]
        part = re.sub(r"\\(?:label|input|vspace|includegraphics|setlength|renewcommand|resizebox)(?:\[[^]]*\])?(?:\{[^}]*\})+", "", part)
        part = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^]]*\])*(?:\{[^}]*\})*|\\(?:centering|scriptsize|looseness=-1|noindent)", "", part)
        for s in re.split(r"(?<=[.?!}])\s+(?=[A-Z\\$])", " ".join(part.split())):
            if len(re.findall(r"[A-Za-z]{2,}", s)) > 4:
                result.append((place, s.strip()))
    return result


def key(sentence):
    return re.sub(r"\\[a-z]+|[^a-z0-9]", "", sentence.lower())


def main():
    old = ""
    for name in FILES:
        shown = subprocess.run(["git", "show", f"{BASE}:{name}"], capture_output=True, cwd=ROOT)
        old += shown.stdout.decode("utf-8") + "\n\n"
    known, lines, place, count = key(old), [], None, 0
    for name in FILES:
        for where, sentence in sentences((ROOT / name).read_text(encoding="utf-8")):
            if key(sentence) in known:
                continue
            if where != place:
                lines += ["", f"## {where}", ""]
                place = where
            count += 1
            lines.append(f"- [ ] `{sentence}`")
    head = f"""# Sentences to reword

{count} sentences of the paper are not in the team's version `{BASE}` of 29 December 2026. An AI assistant drafted or edited them.

The [conference rules](https://events.vtsociety.org/vtc2027-spring/call-for-workshops-2/) let AI tools improve text that authors wrote. They do not let them write it, and their use must be disclosed in the acknowledgment.

For each sentence: check that it is true, write it in your own words, keep the numbers, and tick it. Short changes inside an older sentence also put it on this list.

Older text is not listed. If AI tools helped to write it too, the same rule applies, and only the authors know that.

Made by `python papers/revision/reword_checklist.py`. Running it again removes the ticks and drops nothing that was only reworded.
"""
    (ROOT / "papers/revision/REWORD_CHECKLIST.md").write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    print(count, "sentences")


if __name__ == "__main__":
    main()
