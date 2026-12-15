#!/usr/bin/env python3
"""rethis: one agent-facing entry point for the Reverse THIS! kit.

    rethis plan "<what you want to reverse>"   route a request to the analyzers that fit (REA first)
    rethis triage <file-or-folder> [--run]      identify a target (same as re-triage)
    rethis tools [query] [--installed]          search the catalog, with installed state and shim
    rethis run <shim> [args...]                 run one sandbox/bin shim with a bounded wait
    rethis doctor [--full]                      kit health summary (Install-Modkit.ps1 -Doctor -Json)
    rethis capabilities [command] [--full]      every command, generated from this parser

Every command prints one JSON document on stdout (indented at a terminal, compact in a pipe);
--json is accepted everywhere. Exit codes: 0 ok, 1 failed, 2 usage, 3 kit or tool not found.
Listings stay under 8 KB by default; --full returns everything. Standard library only; the
target is never executed by plan, tools or triage.
"""
from __future__ import annotations

import argparse
import hashlib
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
LISTING_LIMIT = 8000  # bytes of compact JSON a default listing may print
DOCTOR_FAILURES = 8   # failures shown by default; --full shows every one

# The routes in AGENTS.md "Which tool", in priority order. A request is scored against each
# intent's words first; the catalog's keyword match only fills the remaining slots. An entry
# "id:shim" names the shim to suggest when the tool's first shim is a GUI. A word in an intent's
# fifth set names a platform (.NET, C#, Unity, Unreal, Android) and weighs MARKER_WEIGHT, so
# "decompile a .NET exe" goes to ILSpy rather than to the generic native verbs.
MARKER_WEIGHT = 3
INTENTS = [
    ("unity", "Unity: IL2CPP or Mono assemblies, assets, then a loader",
     {"unity", "il2cpp", "mono", "globalmetadata", "metadata", "assetbundle", "bepinex", "melonloader"},
     ["cpp2il", "il2cppdumper", "assetripper", "ilspycmd", "unitypy", "bepinex5", "melonloader"],
     {"unity", "il2cpp", "globalmetadata", "assetbundle", "bepinex", "melonloader"}),
    ("unreal", "Unreal Engine: pak/utoc/ucas archives and uassets",
     {"unreal", "ue4", "ue5", "pak", "utoc", "ucas", "uasset", "iostore"},
     ["fmodel", "repak", "retoc", "uassetgui", "ue4ss"],
     {"unreal", "ue4", "ue5", "utoc", "ucas", "uasset", "iostore"}),
    ("dotnet", ".NET assemblies (managed code)",
     {"net", "dotnet", "csharp", "fsharp", "vbnet", "managed", "cil", "msil", "ilspy", "dnspy"},
     ["ilspycmd", "dnspyex", "rea"],
     {"net", "dotnet", "csharp", "fsharp", "vbnet", "managed", "cil", "msil", "ilspy", "dnspy"}),
    ("android", "Android and Java",
     {"android", "apk", "dex", "jar", "java", "kotlin", "smali", "aab"},
     ["jadx", "apktool", "vineflower"],
     {"android", "apk", "dex", "smali", "aab"}),
    ("live", "a running process: hooks, tracing, debugging",
     {"live", "running", "process", "hook", "hooking", "attach", "debug", "debugger", "breakpoint", "trace", "frida", "memory"},
     ["frida", "x64dbg", "systeminformer"], set()),
    ("web-api", "a website's HTTP API",
     {"website", "web", "http", "https", "api", "endpoint", "har", "rest", "graphql", "site"},
     ["reverse-api-engineer"], set()),
    ("pe-facts", "PE facts, packers, signatures and capabilities",
     {"signature", "aob", "pattern", "packer", "packed", "protector", "imports", "exports", "header", "capabilities", "strings", "pdb"},
     ["pe-recon", "aob-gen", "die", "capa", "floss"], set()),
    ("native", "native code: REA first, Ghidra headless, Craft Anything's quick inventory",
     {"native", "decompile", "decompiler", "disassemble", "disassembly", "function", "functions", "exe", "dll", "binary",
      "reverse", "analyze", "analyse", "damage", "health", "ammo", "offset", "address", "xref", "xrefs", "ghidra", "cpp",
      "routine", "procedure", "pseudocode"},
     ["rea", "ghidra:analyzeHeadless", "craft-anything:craft-anything-cli"], set()),
    ("clean-room", "clean-room study and an agent rebuild of an app, site or game",
     {"rebuild", "clone", "recreate", "remake", "cleanroom", "parity"},
     ["craft-anything:craft-anything-cli", "replica-skill"], set()),
]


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


def _installer_command(kit: Path | None, tool_id: str) -> str:
    root = _source_root(kit)
    script = (root / "Install-Modkit.ps1") if root else Path("Install-Modkit.ps1")
    return f'powershell -NoProfile -ExecutionPolicy Bypass -File "{script}" -Only {tool_id}'


def _tool_rows(kit: Path | None, tri) -> list[dict]:
    inst = _installed(kit)
    rows = []
    for t in _catalog(kit):
        shims = [s["name"] for s in t.get("shims") or []]
        row = inst.get(t["id"]) if isinstance(inst.get(t["id"]), dict) else None
        rows.append({"id": t["id"], "name": t.get("name", t["id"]), "job": t.get("job", ""),
                     "installed": t["id"] in inst, "shims": shims, "dir": (row or {}).get("dir"),
                     "shim_path": next((str(p) for p in (tri.shim_path(kit, s) for s in shims) if p), None)})
    return rows


_STOP = frozenset("the and for with from into that this then than make want need please some any can how what "
                  "use using get have has just like also out off one two new all are was not but you your my file".split())


_SPELLED = ((re.compile(r"(?<![a-z0-9])c#"), " csharp "), (re.compile(r"(?<![a-z0-9])f#"), " fsharp "),
            (re.compile(r"(?<![a-z0-9])vb\.net\b"), " vbnet "))


def _words(text: str) -> set[str]:
    text = text.lower()
    for pattern, word in _SPELLED:  # "C#" and "F#" lose the '#' to the tokenizer
        text = pattern.sub(word, text)
    return {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 1 and w not in _STOP}


def _score(request: str, text: str) -> int:
    doc, total = _words(text), 0
    for w in _words(request):
        if w in doc:
            total += 2
        elif len(w) >= 4 and any(len(d) >= 4 and d[:5] == w[:5] for d in doc):
            total += 1
    return total


def _intent_hits(request: str) -> list[tuple[int, int, tuple]]:
    words = _words(request)
    hits = []
    for order, intent in enumerate(INTENTS):
        keys, markers = intent[2], intent[4]
        score = 0
        for w in words:
            stem = w[:-1] if w.endswith("s") and w[:-1] in keys else w
            if stem in keys:
                score += MARKER_WEIGHT if stem in markers else 1
        if score:
            hits.append((score, order, intent))
    return sorted(hits, key=lambda h: (-h[0], h[1]))


def _next_step(kit: Path | None, row: dict, shim: str | None) -> str:
    if row["installed"] and row["shims"]:
        return f"rethis run {shim or row['shims'][0]} --help"
    if row["installed"]:
        # Loaders, SDKs and rule sets have no shim: the files are the tool.
        where = (kit / row["dir"]) if (kit and row.get("dir")) else (kit / "sandbox" / "tools" / row["id"] if kit else None)
        return f"drop-in: {where}" if where else f"drop-in: sandbox/tools/{row['id']}"
    return _installer_command(kit, row["id"])


def _version() -> str:
    for root in (HERE.parent.parent, *HERE.parents):
        v = root / "VERSION"
        if v.is_file():
            return v.read_text(encoding="utf-8").strip()
    return "unknown"


def emit(doc: dict, code: int = EXIT_OK) -> int:
    tty = sys.stdout.isatty()
    text = json.dumps(doc, indent=1 if tty else None, separators=None if tty else (",", ":"),
                      ensure_ascii=False, default=str)
    sys.stdout.write(text + "\n")
    sys.stdout.flush()
    return code


def _bounded(doc: dict, key: str, more: str) -> dict:
    """Keep a default listing under LISTING_LIMIT bytes: drop rows from the end and say so."""
    rows = doc[key]
    total = len(rows)
    while rows and len(json.dumps(doc, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")) > LISTING_LIMIT - 200:
        rows = rows[:-1]
        doc[key] = rows
    if len(rows) < total:
        doc["truncated"] = {"shown": len(rows), "total": total, "more": more}
    return doc


# ------------------------------------------------------------------ commands

def cmd_plan(a, kit, tri) -> int:
    request = " ".join(a.request)
    rows = {r["id"]: r for r in _tool_rows(kit, tri)}
    picked: list[dict] = []
    seen: set[str] = set()
    intents = _intent_hits(request)
    for _hit, _, (name, _desc, _, tools, _markers) in intents:
        for entry in tools:
            tool_id, _, shim = entry.partition(":")
            row = rows.get(tool_id)
            if not row or tool_id in seen:
                continue
            seen.add(tool_id)
            picked.append({"id": tool_id, "job": row["job"], "installed": row["installed"],
                           "shim": shim or (row["shims"] or [None])[0], "via": "route:" + name,
                           "next": _next_step(kit, row, shim or None)})
    ranked = sorted(((_score(request, f"{r['id']} {r['name']} {r['job']}"), i, r) for i, r in enumerate(rows.values())),
                    key=lambda t: (-t[0], not t[2]["installed"], t[1]))
    for score, _, row in ranked:
        if len(picked) >= 8 or score <= 0:
            break
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        picked.append({"id": row["id"], "job": row["job"], "installed": row["installed"],
                       "shim": (row["shims"] or [None])[0], "via": "catalog", "next": _next_step(kit, row, None)})
    picked = picked[:8]
    # A path given as its own argument, or as one word inside the request sentence.
    words = [*a.request, *(w.strip("\"'") for w in request.split())]
    path = next((w for w in words if len(w) > 2 and os.path.exists(w)), None)
    start = f'rethis triage "{path}"' if path else "rethis triage <file-or-folder>: the bytes decide the route"
    doc = {"ok": True, "request": request, "kit": str(kit) if kit else None,
           "routes": [{"route": name, "about": about} for _, _, (name, about, *_) in intents[:3]],
           "start": start, "matches": picked,
           "note": "routes follow AGENTS.md (REA first for native code); triage reads the bytes when the format is unknown"}
    return emit(_bounded(doc, "matches", "rethis tools <query> --full"))


def cmd_tools(a, kit, tri) -> int:
    rows = _tool_rows(kit, tri)
    if a.installed:
        rows = [r for r in rows if r["installed"]]
    query = " ".join(a.query)
    if query:
        rows = [r for s, r in sorted(((_score(query, f"{r['id']} {r['name']} {r['job']}"), r) for r in rows),
                                     key=lambda t: -t[0]) if s > 0]
    if not a.full:
        # Trim fields before rows: the whole catalog without the job text fits the ceiling.
        rows = [dict({"id": r["id"], "installed": r["installed"], "shim": (r["shims"] or [None])[0]},
                     **({"job": r["job"][:120]} if query else {})) for r in rows]
    doc = {"ok": True, "kit": str(kit) if kit else None, "count": len(rows), "tools": rows}
    if not query and not a.full:
        doc["hint"] = "rethis tools <words> adds each match's job; --full adds every field"
    return emit(doc if a.full else _bounded(doc, "tools", "rethis tools --full"))


def cmd_triage(a, kit, tri) -> int:
    argv = [a.target, *(["--run"] if a.run else []), *(["--out", a.out] if a.out else []),
            "--timeout", str(a.timeout), *(["--kit", str(kit)] if kit else [])]
    return int(tri.main(argv) or 0)


def cmd_run(a, kit, tri) -> int:
    shim = tri.shim_path(kit, a.shim)
    if shim is None:
        known = sorted(p.stem for p in (kit / "sandbox" / "bin").glob("*.cmd")) if kit else []
        close = [k for k in known if a.shim.lower()[:4] in k.lower()][:8]
        return emit({"ok": False, "error": f"no shim named {a.shim!r} in the kit", "did_you_mean": close,
                     "fix": "pick an installed shim, or install the tool that provides it",
                     "next": "rethis tools --installed"}, EXIT_MISSING)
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


def _powershell() -> tuple[str | None, dict]:
    """Windows PowerShell 5.1 first (what install.cmd uses), else pwsh. 5.1 started from a
    PowerShell 7 parent inherits 7's module folders and loses Get-FileHash, which made every
    payload look broken; without PSModulePath it rebuilds its own default."""
    env = dict(os.environ)
    shell = shutil.which("powershell")
    if shell:
        for key in [k for k in env if k.upper() == "PSMODULEPATH"]:
            del env[key]
        return shell, env
    return shutil.which("pwsh"), env


def _drift(kit: Path | None) -> list[dict]:
    """Installed copies of the kit's own scripts that differ from this kit, by SHA-256."""
    root = _source_root(kit)
    if not (kit and root):
        return []
    drift = []
    for t in _catalog(kit):
        if t.get("method") != "local-script" or not t.get("script"):
            continue
        for rel in [t["script"], *(t.get("extra_scripts") or [])]:
            source = root / rel
            installed = kit / "sandbox" / "tools" / t["id"] / Path(rel).name
            if source.is_file() and installed.is_file():
                if hashlib.sha256(source.read_bytes()).hexdigest() != hashlib.sha256(installed.read_bytes()).hexdigest():
                    drift.append({"id": t["id"], "installed": str(installed),
                                  "fix": _installer_command(kit, t["id"])})
    return drift


def _missing_paths() -> list[dict]:
    """Paths the owner pointer names that no longer exist."""
    base = os.environ.get("LOCALAPPDATA")
    pointer = Path(base, "ReverseThis", "kit.json") if base else None
    if not (pointer and pointer.is_file()):
        return []
    try:
        data = json.loads(pointer.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return [{"key": "kit.json", "path": str(pointer), "fix": "run install.cmd to rewrite the owner pointer"}]
    gone = []
    for key in ("kit_root", "installed_json", "bin", "java_home"):
        value = data.get(key) if isinstance(data, dict) else None
        if value and not Path(value).exists():
            gone.append({"key": key, "path": value, "fix": "run install.cmd (Maintain.ps1 -Apply repairs a moved kit)"})
    return gone


def cmd_doctor(a, kit, tri) -> int:
    root = _source_root(kit)
    script = root / "Install-Modkit.ps1" if root else None
    shell, env = _powershell()
    base = {"kit": str(kit) if kit else None, "kit_version": tri.kit_version(kit), "rethis": str(HERE)}
    if not (script and script.is_file()):
        return emit({"ok": False, **base, "error": "Install-Modkit.ps1 not found",
                     "fix": "run install.cmd in the Reverse THIS! checkout", "next": "rethis capabilities doctor"}, EXIT_MISSING)
    if not shell:
        return emit({"ok": False, **base, "error": "PowerShell is not on PATH; the doctor is a PowerShell check",
                     "fix": "run on Windows, or install PowerShell 7 (pwsh)", "next": "rethis tools --installed"}, EXIT_MISSING)
    p = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Doctor", "-Json"],
                       capture_output=True, stdin=subprocess.DEVNULL, timeout=900, env=env,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    text = p.stdout.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text[text.index("{"):]) if "{" in text else None
    except ValueError:
        data = None
    drift, gone = _drift(kit), _missing_paths()
    ok = p.returncode == 0 and not drift
    if a.full:
        doc = {"ok": ok, **base, "exit": p.returncode, "doctor": data, "drift": drift, "missing_paths": gone}
        if data is None:
            doc["output"] = text[-4000:]
        return emit(doc, EXIT_OK if ok else EXIT_FAIL)
    doc = {"ok": ok, **base, "exit": p.returncode}
    if data is None:
        doc["output"] = text[-2000:]
    else:
        failures = [{k: f.get(k) for k in ("check", "group", "cause", "fix")} for f in data.get("failures") or []]
        doc["counts"] = data.get("counts")
        doc["failures"] = failures[:DOCTOR_FAILURES]
        if len(failures) > DOCTOR_FAILURES:
            doc["failures_more"] = len(failures) - DOCTOR_FAILURES
        if data.get("not_installed"):
            doc["optional_not_installed"] = len(data["not_installed"])
    doc["drift"] = drift
    if gone:
        doc["warnings"] = [dict(g, warning="configured path no longer exists") for g in gone]
    doc["next"] = "rethis doctor --full" if not ok else "rethis plan \"<what you want to reverse>\""
    return emit(_bounded(doc, "failures", "rethis doctor --full") if "failures" in doc else doc,
                EXIT_OK if ok else EXIT_FAIL)


def cmd_capabilities(a, kit, tri) -> int:
    cmds = []
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            helps = {c.dest: c.help or "" for c in action._choices_actions}
            for name, sp in action.choices.items():
                cmds.append({"command": name, "help": helps.get(name, ""), "arguments": [
                    {"name": "/".join(x.option_strings) or x.dest, "help": x.help or ""}
                    for x in sp._actions
                    if not isinstance(x, argparse._HelpAction) and x.help != argparse.SUPPRESS]})
    if a.name:
        match = [c for c in cmds if c["command"] == a.name]
        if not match:
            return emit({"ok": False, "error": f"unknown command {a.name!r}", "fix": "use one of: " + ", ".join(c["command"] for c in cmds),
                         "next": "rethis capabilities"}, EXIT_USAGE)
        return emit({"ok": True, **match[0]})
    doc = {"ok": True, "version": _version(),
           "commands": cmds if a.full else {c["command"]: c["help"] for c in cmds},
           "exit_codes": {"0": "ok", "1": "failed", "2": "usage", "3": "kit or tool not found"},
           "mcp": "sandbox/bin/forge-mcp.cmd, or python kit/forge_mcp.py in a checkout (opt-in stdio server: plan, capabilities, doctor, run)",
           "next": "rethis plan \"<request>\" or rethis triage <file-or-folder>"}
    if not a.full:
        doc["more"] = "rethis capabilities <command> for its arguments; --full for all"
    return emit(doc)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(f"{self.prog}: {message}")


class _Usage(Exception):
    pass


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="rethis", description="Reverse THIS! agent entry point (JSON on stdout)")
    p.add_argument("--version", action="store_true", help="print the kit version")
    p.add_argument("--kit", help="kit root (default: this kit, then the owner pointer)")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("plan", help="route a plain-language request to the analyzers that fit (REA first for native code)")
    s.add_argument("request", nargs="+")
    s = sub.add_parser("triage", help="identify a file or folder from its bytes and list what to run (re-triage)")
    s.add_argument("target")
    s.add_argument("--run", action="store_true", help="also run the quick read-only analyzers")
    s.add_argument("--out", help="output folder for --run")
    s.add_argument("--timeout", type=float, default=120, help="seconds per analyzer (default 120)")
    s = sub.add_parser("tools", help="search the catalog: id, installed, shim (job with a query)")
    s.add_argument("query", nargs="*")
    s.add_argument("--installed", action="store_true", help="only installed tools")
    s.add_argument("--full", action="store_true", help="every field, shim paths included, no size limit")
    s = sub.add_parser("run", help="run one sandbox/bin shim with a bounded wait; output parsed as JSON when it is")
    s.add_argument("shim")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.add_argument("--timeout", type=float, default=600, help="seconds before the tool's process tree is ended")
    s.add_argument("--max-chars", type=int, default=40000, help="keep the last N characters of text output")
    s = sub.add_parser("doctor", help="kit health summary: counts, failures with cause and fix, script drift; offline, no writes")
    s.add_argument("--full", action="store_true", help="the whole Install-Modkit.ps1 -Doctor -Json document")
    s = sub.add_parser("capabilities", help="every command and its arguments (generated from this parser)")
    s.add_argument("name", nargs="?")
    s.add_argument("--full", action="store_true", help="every command with its arguments")
    for sp in sub.choices.values():
        if "--json" not in sp._option_string_actions:
            sp.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    return p


COMMANDS = {"plan": cmd_plan, "triage": cmd_triage, "tools": cmd_tools, "run": cmd_run,
            "doctor": cmd_doctor, "capabilities": cmd_capabilities}


def _usage_envelope(message: str, argv: list[str]) -> dict:
    cmd = next((w for w in argv if w in COMMANDS), None)
    if cmd:
        return {"ok": False, "error": message, "fix": f"check the arguments of `rethis {cmd}`",
                "next": f"rethis capabilities {cmd}"}
    return {"ok": False, "error": message,
            "fix": "name a command: " + ", ".join(COMMANDS),
            "next": "rethis plan \"<what you want to reverse>\""}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if [w for w in argv if w != "--json"][:1] in (["--version"], ["version"]):
        return emit({"ok": True, "version": _version()})
    try:
        a = build_parser().parse_args(argv)
        if a.version:
            return emit({"ok": True, "version": _version()})
        if not a.cmd:
            raise _Usage("rethis: a command is required")
    except _Usage as e:
        return emit(_usage_envelope(str(e), argv), EXIT_USAGE)
    except SystemExit as e:  # --help
        return int(e.code or 0)
    try:
        tri = _triage()
        kit = tri.find_kit(a.kit, HERE)
        return COMMANDS[a.cmd](a, kit, tri)
    except Exception as e:  # noqa: BLE001 - one JSON object, whatever went wrong
        return emit({"ok": False, "error": f"{type(e).__name__}: {e}", "command": a.cmd,
                     "next": f"rethis capabilities {a.cmd}"}, EXIT_FAIL)


if __name__ == "__main__":
    sys.exit(main())
