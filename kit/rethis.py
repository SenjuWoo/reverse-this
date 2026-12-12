#!/usr/bin/env python3
"""rethis: one agent-facing entry point for the Reverse THIS! kit.

    rethis plan "<what you want to reverse>"   route a request to the analyzers that fit
    rethis triage <file-or-folder> [--run]      identify a target (same as re-triage)
    rethis tools [query] [--installed]          search the catalog, with installed state and shim
    rethis run <shim> [args...]                 run one sandbox/bin shim with a bounded wait
    rethis doctor                               Install-Modkit.ps1 -Doctor -Json
    rethis capabilities [command]               every command, generated from this parser

Every command prints one JSON document on stdout. Exit codes: 0 ok, 1 failed, 2 usage,
3 kit or tool not found. Standard library only; the target is never executed by plan,
tools or triage.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_MISSING = 0, 1, 2, 3


def _triage():
    """The kit's triage module: beside this file in a checkout, or its installed copy."""
    for cand in (HERE.parent / "triage.py", HERE.parent.parent / "triage" / "triage.py"):
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("re_triage", cand)
            mod = importlib.util.module_from_spec(spec)
            sys.modules["re_triage"] = mod
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError("triage.py was not found beside rethis.py; reinstall the kit (install.cmd)")


def _source_root(kit: Path | None) -> Path | None:
    """The folder holding catalog/ and Install-Modkit.ps1: the kit, else the checkout this file is in."""
    for root in (kit, HERE.parent.parent, *HERE.parents):
        if root and (root / "catalog" / "tools.json").is_file():
            return root
    return None


def _catalog(kit: Path | None) -> list[dict]:
    root = _source_root(kit)
    if not root:
        return []
    return json.loads((root / "catalog" / "tools.json").read_text(encoding="utf-8")).get("tools", [])


def _installed(kit: Path | None) -> dict:
    if not kit:
        return {}
    try:
        return json.loads((kit / "sandbox" / "installed.json").read_text(encoding="utf-8-sig")).get("tools") or {}
    except (OSError, ValueError):
        return {}


def _tool_rows(kit: Path | None, tri) -> list[dict]:
    inst = _installed(kit)
    rows = []
    for t in _catalog(kit):
        shims = [s["name"] for s in t.get("shims") or []]
        rows.append({"id": t["id"], "name": t.get("name", t["id"]), "job": t.get("job", ""),
                     "installed": t["id"] in inst, "shims": shims,
                     "shim_path": next((str(p) for p in (tri.shim_path(kit, s) for s in shims) if p), None)})
    return rows


_STOP = frozenset("the and for with from into that this then than make want need please some any can how what "
                  "use using get have has just like also out off one two new all are was not but you your my file".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1 and w not in _STOP}


def _score(request: str, text: str) -> int:
    doc, total = _words(text), 0
    for w in _words(request):
        if w in doc:
            total += 2
        elif len(w) >= 4 and any(len(d) >= 4 and d[:5] == w[:5] for d in doc):
            total += 1
    return total


def emit(doc: dict, code: int = EXIT_OK) -> int:
    sys.stdout.write(json.dumps(doc, indent=1, ensure_ascii=False, default=str) + "\n")
    return code


# ------------------------------------------------------------------ commands

def cmd_plan(a, kit, tri) -> int:
    request = " ".join(a.request)
    rows = _tool_rows(kit, tri)
    ranked = sorted(((_score(request, f"{r['id']} {r['name']} {r['job']}"), i, r) for i, r in enumerate(rows)),
                    key=lambda t: (-t[0], not t[2]["installed"], t[1]))
    hits = [dict(r, score=s) for s, _, r in ranked if s > 0][:6]
    for h in hits:
        h["next"] = (f"rethis run {h['shims'][0]} --help" if h["installed"] and h["shims"]
                     else f"Install-Modkit.ps1 -Only {h['id']}")
    path = next((w for w in a.request if os.path.exists(w)), None)
    return emit({"ok": True, "request": request, "kit": str(kit) if kit else None, "matches": hits,
                 "start": f"rethis triage \"{path}\"" if path else "rethis triage <file-or-folder>: the bytes decide the route",
                 "note": "keyword routing over the catalog; for an unknown target, triage first (it reads the format)"})


def cmd_tools(a, kit, tri) -> int:
    rows = _tool_rows(kit, tri)
    if a.installed:
        rows = [r for r in rows if r["installed"]]
    if a.query:
        q = " ".join(a.query)
        rows = [r for _, r in sorted(((_score(q, f"{r['id']} {r['name']} {r['job']}"), r) for r in rows),
                                     key=lambda t: -t[0]) if _ > 0]
    if not a.full:
        rows = [{"id": r["id"], "job": r["job"], "installed": r["installed"], "shim": (r["shims"] or [None])[0]}
                for r in rows]
    return emit({"ok": True, "kit": str(kit) if kit else None, "count": len(rows), "tools": rows})


def cmd_triage(a, kit, tri) -> int:
    argv = [a.target, *(["--run"] if a.run else []), *(["--out", a.out] if a.out else []),
            "--timeout", str(a.timeout), *(["--kit", str(kit)] if kit else [])]
    return int(tri.main(argv) or 0)


def cmd_run(a, kit, tri) -> int:
    shim = tri.shim_path(kit, a.shim)
    if shim is None:
        known = sorted(p.stem for p in (kit / "sandbox" / "bin").glob("*.cmd")) if kit else []
        close = [k for k in known if a.shim.lower()[:4] in k.lower()][:8]
        return emit({"ok": False, "error": f"no shim named {a.shim!r} in the kit",
                     "did_you_mean": close, "example": "rethis run rz-bin -I target.exe",
                     "next": "rethis tools --installed lists every shim"}, EXIT_MISSING)
    r = tri.launch(shim, list(a.args), a.timeout)
    out = r["stdout"].decode("utf-8", "replace")
    err = r["stderr"].decode("utf-8", "replace")
    doc = {"ok": r["exit"] == 0, "shim": str(shim), "exit": r["exit"], "seconds": r["seconds"], "error": r["error"]}
    try:
        doc["data"] = json.loads(out) if out.strip() else None
    except ValueError:
        doc["stdout"] = out[-a.max_chars:]
        if len(out) > a.max_chars:
            doc["stdout_truncated"] = len(out)
    if err.strip():
        doc["stderr"] = err[-4000:]
    return emit(doc, EXIT_OK if doc["ok"] else EXIT_FAIL)


def cmd_doctor(a, kit, tri) -> int:
    root = _source_root(kit)
    script = root / "Install-Modkit.ps1" if root else None
    shell = shutil.which("powershell") or shutil.which("pwsh")
    base = {"kit": str(kit) if kit else None, "kit_version": tri.kit_version(kit),
            "rethis": str(HERE)}
    if not (script and script.is_file()):
        return emit({"ok": False, **base, "error": "Install-Modkit.ps1 not found",
                     "fix": "run install.cmd in the Reverse THIS! checkout"}, EXIT_MISSING)
    if not shell:
        return emit({"ok": False, **base, "error": "PowerShell is not on PATH; the doctor is a PowerShell check",
                     "fix": "run on Windows, or install PowerShell 7 (pwsh)"}, EXIT_MISSING)
    p = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Doctor", "-Json"],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    text = p.stdout.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text[text.index("{"):]) if "{" in text else None
    except ValueError:
        data = None
    doc = {"ok": p.returncode == 0, **base, "exit": p.returncode, "doctor": data}
    if data is None:
        doc["output"] = text[-4000:]
    return emit(doc, EXIT_OK if p.returncode == 0 else EXIT_FAIL)


def cmd_capabilities(a, kit, tri) -> int:
    cmds = []
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            helps = {c.dest: c.help or "" for c in action._choices_actions}
            for name, sp in action.choices.items():
                cmds.append({"command": name, "help": helps.get(name, ""), "arguments": [
                    {"name": "/".join(x.option_strings) or x.dest, "help": x.help or ""}
                    for x in sp._actions if not isinstance(x, argparse._HelpAction)]})
    if a.name:
        match = [c for c in cmds if c["command"] == a.name]
        if not match:
            return emit({"ok": False, "error": f"unknown command {a.name!r}", "next": "rethis capabilities"}, EXIT_USAGE)
        return emit({"ok": True, **match[0]})
    return emit({"ok": True, "version": _version(), "commands": {c["command"]: c["help"] for c in cmds},
                 "exit_codes": {"0": "ok", "1": "failed", "2": "usage", "3": "kit or tool not found"},
                 "mcp": "python forge_mcp.py in the checkout (opt-in stdio server)",
                 "next": "rethis plan \"<request>\" or rethis triage <file-or-folder>"})


def _version() -> str:
    for root in (HERE.parent.parent, *HERE.parents):
        v = root / "VERSION"
        if v.is_file():
            return v.read_text(encoding="utf-8").strip()
    return "unknown"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(f"{self.prog}: {message}")


class _Usage(Exception):
    pass


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="rethis", description="Reverse THIS! agent entry point (JSON on stdout)")
    p.add_argument("--version", action="store_true", help="print the kit version")
    p.add_argument("--kit", help="kit root (default: this kit, then the owner pointer)")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("plan", help="route a plain-language request to the analyzers that fit")
    s.add_argument("request", nargs="+")
    s = sub.add_parser("triage", help="identify a file or folder from its bytes and list what to run (re-triage)")
    s.add_argument("target")
    s.add_argument("--run", action="store_true", help="also run the quick read-only analyzers")
    s.add_argument("--out", help="output folder for --run")
    s.add_argument("--timeout", type=float, default=120, help="seconds per analyzer (default 120)")
    s = sub.add_parser("tools", help="search the catalog: id, job, installed, shim")
    s.add_argument("query", nargs="*")
    s.add_argument("--installed", action="store_true", help="only installed tools")
    s.add_argument("--full", action="store_true", help="every field, shim paths included")
    s = sub.add_parser("run", help="run one sandbox/bin shim with a bounded wait; output parsed as JSON when it is")
    s.add_argument("shim")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.add_argument("--timeout", type=float, default=600, help="seconds before the tool's process tree is ended")
    s.add_argument("--max-chars", type=int, default=40000, help="keep the last N characters of text output")
    sub.add_parser("doctor", help="kit health: Install-Modkit.ps1 -Doctor -Json, offline, no writes")
    s = sub.add_parser("capabilities", help="every command and its arguments (generated from this parser)")
    s.add_argument("name", nargs="?")
    for sp in sub.choices.values():
        if "--json" not in sp._option_string_actions:
            sp.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    return p


COMMANDS = {"plan": cmd_plan, "triage": cmd_triage, "tools": cmd_tools, "run": cmd_run,
            "doctor": cmd_doctor, "capabilities": cmd_capabilities}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if argv[:1] in (["--version"], ["version"]):
        return emit({"ok": True, "version": _version()})
    try:
        a = build_parser().parse_args(argv)
        if a.version:
            return emit({"ok": True, "version": _version()})
        if not a.cmd:
            raise _Usage("a command is required")
    except _Usage as e:
        return emit({"ok": False, "error": str(e), "example": "rethis plan \"find the damage function in game.exe\"",
                     "next": "rethis capabilities"}, EXIT_USAGE)
    except SystemExit as e:  # --help
        return int(e.code or 0)
    try:
        tri = _triage()
        kit = tri.find_kit(a.kit, HERE)
        return COMMANDS[a.cmd](a, kit, tri)
    except Exception as e:  # noqa: BLE001 - one JSON object, whatever went wrong
        return emit({"ok": False, "error": f"{type(e).__name__}: {e}", "command": a.cmd}, EXIT_FAIL)


if __name__ == "__main__":
    sys.exit(main())
