#!/usr/bin/env python3
"""Claude Code hook entry for logicstack.

post-edit : after Write/Edit of a document that has a skeleton beside it (<name>.logic.json), run the S and D
            rules. On failure exit 2, so the failures go back to the agent and it fixes them before moving on.
stop      : before the agent ends its turn, every document with a skeleton must carry a valid stamp.
            Exit 2 blocks the stop once. When the harness reports a stop hook is already active the hook
            lets the turn end, so a failing gate can never trap a session.

A document with no skeleton is not checked here. Requiring a skeleton is the job of the skills and of the
repository gate (pre-commit or CI running `lt_check verify`). See docs/PROCESS.md.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = [sys.executable, str(HERE.parent / "tools" / "lt_check.py")]
SKIP = {".git", "node_modules", ".venv", "venv", "dist", "build"}
SUFFIX = ".logic.json"


def run(*args):
    r = subprocess.run(CHECK + list(args), capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stderr or r.stdout).strip()


def doc_of(skeleton: Path) -> Path:
    return skeleton.with_name(skeleton.name[: -len(SUFFIX)] + ".md")


def main():
    try:
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    if mode == "post-edit":
        path = Path(str((data.get("tool_input") or {}).get("file_path", "")))
        doc = doc_of(path) if path.name.endswith(SUFFIX) else path
        if doc.suffix != ".md" or not doc.is_file() or not doc.with_suffix(SUFFIX).is_file():
            return 0
        code, out = run("doc", str(doc))
        if code == 1:
            print(f"logicstack: {doc.name} does not pass the gate. Fix these before you continue.\n{out}", file=sys.stderr)
            return 2
        return 0
    if mode == "stop":
        root = Path(data.get("cwd") or ".")
        bad = []
        for sk in root.rglob("*" + SUFFIX):
            if SKIP & set(sk.relative_to(root).parts):
                continue
            doc = doc_of(sk)
            if doc.is_file() and run("verify", str(doc))[0] != 0:
                bad.append(str(doc.relative_to(root)))
        if bad:
            print("logicstack: these deliverables have no valid stamp: " + ", ".join(bad)
                  + "\nPass `lt_check stamp <doc> --findings <review>`, or tell the user which gate did not pass and why."
                  + " Do not report them as done.", file=sys.stderr)
            return 0 if data.get("stop_hook_active") else 2
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
