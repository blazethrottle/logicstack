#!/usr/bin/env python3
"""Each skill and agent file has frontmatter with a name and a description, the name matches its folder,
and every skill the router mentions exists. Run: python tests/test_skills.py"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONT = re.compile(r"---\n(.*?)\n---\n", re.S)
FIELD = re.compile(r"^([A-Za-z][\w-]*):\s*(.+)$", re.M)
REF = re.compile(r"`([a-z]+(?:-[a-z]+)+)`")

bad = []
names = set()
for f in sorted(ROOT.glob("skills/*/SKILL.md")) + sorted(ROOT.glob("agents/*.md")):
    rel = f.relative_to(ROOT).as_posix()
    m = FRONT.match(f.read_text(encoding="utf-8"))
    if not m:
        bad.append(f"{rel}: no frontmatter")
        continue
    fm = dict(FIELD.findall(m.group(1)))
    expect = f.parent.name if f.name == "SKILL.md" else f.stem
    if fm.get("name") != expect:
        bad.append(f"{rel}: name {fm.get('name')!r} != {expect!r}")
    if len(fm.get("description", "")) < 40:
        bad.append(f"{rel}: description missing or too short")
    names.add(expect)

router = (ROOT / "skills/logic-mode/SKILL.md").read_text(encoding="utf-8")
for ref in sorted(set(REF.findall(router))):
    if ref not in names:
        bad.append(f"router mentions `{ref}` but no such skill or agent exists")

print(f"files={len(names)} failures={len(bad)}")
for b in bad:
    print(" -", b)
sys.exit(1 if bad else 0)
