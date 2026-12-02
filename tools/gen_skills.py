#!/usr/bin/env python3
"""Generate one skill per task spec, so the skill text and the engine cannot drift apart.

  python tools/gen_skills.py            write skills/<skill>/SKILL.md for every specs/<task>/
  python tools/gen_skills.py --check    exit 1 if a generated skill differs from what is on disk

The source of a task skill is specs/<task>/spec.json (data the engine also reads) and specs/<task>/guide.md (prose).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(spec: dict, guide: str) -> str:
    task = spec["task"]
    front = ["---", f"name: {spec['skill']}", "description: " + json.dumps(spec["description"], ensure_ascii=False)]
    if not spec.get("auto", True):
        front.append("disable-model-invocation: true")
    front.append("---")
    rows = "\n".join(f"| `{i['id']}` | {i['ask']} | {i['why']} |" for i in spec["inputs"])
    # An input only the person answers (by: card) is never filled from the conversation or a document: the engine refuses it.
    cards = [f"`{i['id']}`" for i in spec["inputs"] if i.get("by") == "card"]
    only = (f" Only the person answers {' and '.join(cards)}, on a card: never fill {'them' if len(cards) > 1 else 'it'} from the "
            "conversation or a document." if cards else "")
    # A spec with no fixed form leaves the choice to the question; the skeleton accepts only these two values.
    form = (f"the `{spec['form']}` form" if spec["form"] else
            "the `explain` form for a which question or any comparison of options, otherwise the `parallel` form")
    return "\n".join(front) + f"""
<!-- Generated from specs/{task}/ by tools/gen_skills.py. Edit the spec or guide.md there, then regenerate. -->

# {spec['title']}

`<plugin>` is the folder two levels above this file. `ENGINE` below means `python <plugin>/tools/logicstack.py`.

## Start

1. Before you write anything, open a job: `ENGINE start {task} <path/to/document.md>`. The document must have no text yet.
2. Confirm the purpose with the person through a card; nothing is written before that. Draft its four parts (why, for what, what to achieve, the end state) from the conversation, register them with `ENGINE purpose <doc>`, and ask the card that `ENGINE next <doc>` prints. The gates check whether the document serves that purpose; passing them is not the goal.
3. Do what `ENGINE next <doc>` says, then run `ENGINE check <doc>`. Repeat until the stamp. The engine refuses a step whose earlier step has not passed.
4. Report against the purpose: what the document now makes possible, and what still has to happen for the end state to be reached. Then the stamp line as the engine printed it, with the assumed inputs and anything unverified.

## What the engine asks for after the purpose

Takeaway: fill these from the conversation and the documents, and ask the person only for what is left.{only}

| id | question | why it is needed |
|---|---|---|
{rows}

This task answers a `{'` or `'.join(spec['question_types'])}` question, expects the response `{'` or `'.join(spec['responses'])}`, and uses {form}.

{guide.strip()}
"""


def main() -> int:
    check = "--check" in sys.argv[1:]
    stale = []
    for f in sorted((ROOT / "specs").glob("*/spec.json")):
        spec = json.loads(f.read_text(encoding="utf-8"))
        text = render(spec, (f.parent / "guide.md").read_text(encoding="utf-8"))
        out = ROOT / "skills" / spec["skill"] / "SKILL.md"
        if check:
            if not out.is_file() or out.read_text(encoding="utf-8") != text:
                stale.append(out.relative_to(ROOT).as_posix())
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {out.relative_to(ROOT).as_posix()}")
    if check:
        print(f"specs={len(list((ROOT / 'specs').glob('*/spec.json')))} stale={len(stale)}")
        for s in stale:
            print(f" - {s} differs from its spec. Run: python tools/gen_skills.py")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
