#!/usr/bin/env python3
"""Wire logicstack skills and hooks into Claude Code, Cursor, and Grok on this machine.

Does not copy skills out of the repo (skills need tools/ and specs/ two folders above).
Writes or updates user-level config so each harness can discover the plugin folder.

  python tools/install_harness.py
  python tools/install_harness.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
HOOKS_RUN = ROOT / "hooks" / "run.sh"
CURSOR_HOOKS_SRC = ROOT / "hooks" / "cursor-hooks.json"


def home() -> Path:
    return Path.home()


def report(ok: bool, msg: str) -> None:
    print(("OK  " if ok else "NEED") + " " + msg)


def link_skill_dir(target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.exists():
        if target.is_symlink() and target.resolve() == SKILLS.resolve():
            return
        if target.is_dir() and not target.is_symlink():
            # Leave an existing real directory alone; point a nested marker instead.
            marker = target / ".logicstack-skills-path"
            marker.write_text(str(SKILLS) + "\n", encoding="utf-8")
            return
        target.unlink()
    try:
        target.symlink_to(SKILLS, target_is_directory=True)
    except OSError:
        # Windows without symlink privilege: write a path pointer the harness docs explain.
        target.mkdir(parents=True, exist_ok=True)
        (target / "README.logicstack.txt").write_text(
            f"Point your harness skills path at:\n{SKILLS}\n", encoding="utf-8")


def write_cursor_hooks() -> Path:
    dest = home() / ".cursor" / "hooks.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    run = str(HOOKS_RUN).replace("\\", "/")
    payload = {
        "version": 1,
        "hooks": {
            "sessionStart": [{"command": f'sh "{run}" session-start'}],
            "preToolUse": [{
                "matcher": "Write|Edit|MultiEdit|StrReplace|WriteFile|search_replace",
                "command": f'sh "{run}" pre-write',
            }],
            "postToolUse": [{
                "matcher": "Write|Edit|MultiEdit|StrReplace|WriteFile|search_replace",
                "command": f'sh "{run}" post-edit',
            }],
            "beforeSubmitPrompt": [{"command": f'sh "{run}" prompt-confirm'}],
            "stop": [{"command": f'sh "{run}" stop'}],
        },
    }
    existing: dict = {}
    if dest.exists():
        try:
            existing = json.loads(dest.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            # Never rewrite a file we cannot read: it may hold the machine's own guards.
            raise SystemExit(f"{dest} is not valid JSON ({e}); fix it by hand, then run again. Nothing was changed.")
        if not isinstance(existing, dict) or not isinstance(existing.get("hooks", {}), dict):
            raise SystemExit(f"{dest} is not a hooks file this tool understands. Nothing was changed.")
        backup = dest.with_suffix(".json.bak-logicstack")
        if not backup.exists():
            backup.write_text(dest.read_text(encoding="utf-8"), encoding="utf-8")
    hooks = existing.setdefault("hooks", {})
    for key, entries in payload["hooks"].items():
        # Add beside what is there. Replacing an event's list would switch off the machine's other hooks.
        current = hooks.setdefault(key, [])
        for entry in entries:
            if entry not in current:
                current.append(entry)
    existing["version"] = existing.get("version", 1)
    dest.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return dest


def write_grok_config() -> Path:
    cfg = home() / ".grok" / "config.toml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    skills_line = f'paths = ["{str(SKILLS).replace(chr(92), "/")}"]'
    block = f"\n# logicstack (install_harness.py)\n[skills]\n{skills_line}\n"
    if cfg.exists():
        text = cfg.read_text(encoding="utf-8")
        if "logicstack" in text and str(SKILLS).replace("\\", "/") in text.replace("\\", "/"):
            return cfg
        if "[skills]" in text:
            # Append path note; do not rewrite a complex toml by hand.
            cfg.write_text(text.rstrip() + f"\n# logicstack skills path (merge into [skills] paths if needed): {SKILLS}\n",
                           encoding="utf-8")
            return cfg
        cfg.write_text(text.rstrip() + block, encoding="utf-8")
    else:
        cfg.write_text("# Created by logicstack tools/install_harness.py\n" + block, encoding="utf-8")
    return cfg


def check() -> int:
    bad = 0
    for label, path in (("skills", SKILLS), ("hooks/run.sh", HOOKS_RUN), ("cursor-hooks", CURSOR_HOOKS_SRC)):
        ok = path.exists()
        report(ok, f"{label}: {path}")
        bad += 0 if ok else 1
    cursor_hooks = home() / ".cursor" / "hooks.json"
    run = str(HOOKS_RUN).replace("\\", "/")
    try:
        wired = run in cursor_hooks.read_text(encoding="utf-8")
    except OSError:
        wired = False
    report(wired, f"Cursor hooks point at {run}: {cursor_hooks}")
    bad += 0 if wired else 1
    grok_cfg = home() / ".grok" / "config.toml"
    report(grok_cfg.exists(), f"Grok config: {grok_cfg}")
    claude = home() / ".claude" / "settings.json"
    if claude.exists():
        try:
            settings = json.loads(claude.read_text(encoding="utf-8"))
            enabled = (settings.get("enabledPlugins") or {}).get("logicstack@logicstack")
            report(bool(enabled), "Claude enabledPlugins logicstack@logicstack")
        except json.JSONDecodeError:
            report(False, "Claude settings.json unreadable")
            bad += 1
    else:
        report(False, f"Claude settings missing: {claude}")
    return bad


def install() -> int:
    link_skill_dir(home() / ".cursor" / "skills" / "logicstack-skills")
    link_skill_dir(home() / ".grok" / "skills" / "logicstack-skills")
    cursor = write_cursor_hooks()
    grok = write_grok_config()
    print(f"Cursor hooks written: {cursor}")
    print(f"Grok config touched: {grok}")
    print("Grok hooks: Grok runs the hooks of the Claude Code plugin logicstack@logicstack (check: grok inspect, under Hooks).")
    print("  This tool writes no Grok hook file of its own, so the hooks do not fire twice.")
    print(f"Skills root (keep in place): {SKILLS}")
    print("Claude Code: keep the marketplace path pointed at this repo and reload the plugin.")
    return check()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="install_harness")
    ap.add_argument("--check", action="store_true", help="report wiring without changing files")
    args = ap.parse_args(argv)
    return check() if args.check else install()


if __name__ == "__main__":
    sys.exit(main())
