#!/usr/bin/env python3
"""rethis: one agent-facing entry point for the Reverse THIS! kit.

    rethis plan "<what you want to reverse>"   route a request to the analyzers that fit (REA first)
    rethis triage <file-or-folder> [--run|--deep]  identify a target (same as re-triage); --deep runs every analyzer
    rethis tools [query] [--installed]          search the catalog, with installed state and shim
    rethis run <shim> [args...]                 run one sandbox/bin shim with a bounded wait; long output is kept in a file
    rethis unity-export <source> <new-folder>   Unity bundle or game to GLB/PNG/audio/JSON, headless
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
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve()
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_MISSING = 0, 1, 2, 3
LISTING_LIMIT = 8000  # bytes of compact JSON a default listing may print
PLAN_ROWS = 8         # tools a plan names
DOCTOR_FAILURES = 8   # failures shown by default; --full shows every one

# Commands for shims the triage table does not cover. "<file>" becomes the path the request names.
USAGE = {
    "aob-gen": ["{target}", "--rva", "<0xRVA>"],
    "texconv": ["-ft", "png", "-o", "<existing-out-dir>", "{target}"],
    "wadtools": ["extract", "-i", "{target}", "-o", "<out-dir>"],
    "ritobin-tools": ["convert", "{target}", "-t", "rito"],
    "lol2gltf": ["skn2gltf", "-m", "<model.skn>", "-s", "<model.skl>", "-g", "<out.glb>"],
    "rz-asm": ["-d", "<hex-bytes>", "-a", "x86", "-b", "64"],
    "reverse-api-engineer": ["agent", "-p", "<what data you need>", "-u", "<https://site>", "--headless", "--dry-run"],
    "rea:firmware": ["extract-firmware", "{target}", "<new-out-dir>", "--json"],
    "fmodel-mcp": ["--config", "<config.json>"],
    "me3": ["launch", "--auto-detect", "--profile", "<mod.me3>"],
}

# The routes in AGENTS.md "Which tool", in priority order. A request is scored against each
# intent's words first; the catalog's keyword match only fills the remaining slots. An entry is
# "id", "id:shim" (when the tool's first shim is a GUI) or "rea:rea:<format>" for the REA reader of
# one triage format. A word in an intent's fifth set names a platform or file format and weighs
# MARKER_WEIGHT, so "decompile a .NET exe" goes to ILSpy rather than to the generic native verbs.
MARKER_WEIGHT = 3


def _route(name: str, about: str, tools: list[str], markers: str, words: str = "") -> tuple:
    marked = set(markers.split())
    return name, about, marked | set(words.split()), tools, marked


INTENTS = [
    _route("unity", "Unity: IL2CPP or Mono assemblies, assets, then a loader",
           ["cpp2il", "il2cppdumper", "assetripper", "ilspycmd", "unitypy", "bepinex5", "melonloader"],
           "unity il2cpp globalmetadata assetbundle bepinex melonloader", "mono metadata"),
    _route("unity-assets", "Unity models, textures, audio and scenes as files",
           ["assetripper", "unitypy"], "unity assetbundle unityfs", "model models mesh meshes texture textures asset assets sprite sprites audio extract export"),
    _route("unreal", "Unreal Engine: pak/utoc/ucas archives and uassets",
           ["fmodel-mcp", "repak", "retoc", "fmodel", "uassetgui", "ue4ss"],
           "unreal ue4 ue5 utoc ucas uasset iostore", "pak"),
    _route("dotnet", ".NET assemblies (managed code)", ["ilspycmd", "dnspyex", "de4dotex", "rea:rea:pe-dotnet"],
           "net dotnet csharp fsharp vbnet managed cil msil ilspy dnspy de4dot confuserex", "obfuscated deobfuscate obfuscation"),
    _route("android", "Android and Java", ["jadx", "apktool", "vineflower"],
           "android apk dex smali aab", "jar java kotlin"),
    _route("audio", "game audio: Wwise, FMOD, Bink and raw streams to WAV", ["vgmstream", "quickbms"],
           "wem bnk wwise fsb fmod soundbank", "audio music sound sounds voice voices bank banks song"),
    _route("texture", "DDS textures: convert and inspect", ["directxtex:texconv"], "dds texconv", "texture textures mipmap mipmaps"),
    _route("electron", "Electron apps: the app.asar holds the JavaScript", ["asar", "wakaru"], "electron asar"),
    _route("javascript", "bundled or minified JavaScript back to modules", ["wakaru"], "javascript webpack minified unminify esbuild rollup", "bundle js deobfuscate"),
    _route("lua", "compiled Lua, LuaJIT 2.1 and Luau", ["unluac"], "lua luac luajit luau"),
    _route("flash", "Flash SWF and Scaleform game UI", ["ffdec:ffdec-cli"], "flash swf scaleform actionscript gfx"),
    _route("wasm", "WebAssembly modules", ["wasm-tools", "rea:rea:wasm"], "wasm webassembly wat"),
    _route("pyinstaller", "PyInstaller executables: unpack first, then read the .pyc files", ["pyinstxtractor-ng", "pycdc"], "pyinstaller"),
    _route("python", "compiled Python", ["pycdc", "rea:rea:python-bytecode", "pyinstxtractor-ng"], "pyc", "python"),
    _route("go", "Go binaries: names survive stripping", ["rea:rea:pe-go", "redress"], "golang gopclntab"),
    _route("gamemaker", "GameMaker data.win", ["utmt-cli", "undertalemodtool"], "gamemaker undertale deltarune gml"),
    _route("godot", "Godot packs and projects", ["gdre", "godot"], "godot gdscript gdc", "pck"),
    _route("switch", "Nintendo Switch containers and formats", ["nstool", "switch-toolbox"],
           "nintendo nsp xci nca romfs nro nso bntx", "switch pokemon"),
    _route("source", "Source and Source 2: VPK, BSP, MDL", ["source2viewer-cli", "bspsrc", "crowbar"],
           "vpk bsp vmf mdl smd source2 csgo cs2 dota2 gmod vmdl", "valve"),
    _route("redengine", "REDengine: Cyberpunk 2077 and The Witcher 3", ["wolvenkit-cli", "wolvenkit"], "cyberpunk witcher redengine wolvenkit"),
    _route("fromsoft", "FromSoftware params, maps and loader", ["smithbox", "me3"],
           "fromsoftware elden nightreign sekiro regulation souls smithbox modengine me3"),
    _route("re-engine", "RE Engine (Capcom) paks", ["ree-pak"], "reengine kpka", "capcom monster hunter resident evil dogma pak"),
    _route("frostbite", "Frostbite games", ["frosty-editor", "frosty-modmanager"], "frostbite frosty battlefield"),
    _route("league", "League of Legends WAD, BIN and models", ["wadtools", "ritobin-tools", "lol2gltf"], "league skn skl ritobin", "lol wad"),
    _route("neox", "NeoX NPK/EXPK archives", ["quickbms", "neoxtractor"], "neox npk expk nxpk"),
    _route("total-war", "Total War packs", ["rpfm"], "totalwar rpfm"),
    _route("helldivers", "Helldivers 2 mods", ["hd2-modbuilder", "hd2-runtime-sdk", "hd2-runtime", "hd2-runtime-template"], "helldivers hd2"),
    _route("bethesda", "Bethesda plugins, archives and scripts: the game's own forge owns these; this kit covers the native exe and DLLs",
           [], "bethesda skyrim fallout starfield papyrus bsa ba2 esp esm"),
    _route("package", "archives and installers: list or unpack without running them", ["7zip"], "nsis msi iso rar 7z cab", "installer setup archive zip"),
    _route("firmware", "firmware images: carve and inventory", ["rea:rea:firmware", "7zip"], "firmware uefi bios squashfs uimage"),
    _route("capture", "network traffic: read a saved capture, or hook the live socket calls", ["rea:rea:pcap", "frida"],
           "pcap pcapng wireshark", "capture packet packets traffic network protocol"),
    _route("graphics", "frames, draw calls and shaders", ["renderdoc:renderdoccmd", "safetyhook"],
           "renderdoc d3d9 d3d11 d3d12 dx11 dx12 vulkan opengl swapchain drawcall", "shader shaders frame render"),
    _route("live", "a running process: hooks, tracing, debugging", ["frida", "x64dbg", "systeminformer"], "frida",
           "live running process hook hooking attach debug debugger breakpoint trace memory crash crashes crashing step"),
    _route("native-hook", "a compiled hook DLL", ["safetyhook", "minhook"], "detour trampoline minhook safetyhook"),
    _route("web-api", "a website's HTTP API", ["reverse-api-engineer"], "", "website web http https api endpoint har rest graphql site"),
    _route("diff", "what changed between two builds of a binary", ["ghidriff", "aob-gen"], "ghidriff bindiff", "diff compare changed patch update versions"),
    _route("rules", "scan files with your own byte rules", ["yara-x"], "yara", "rules scan"),
    _route("signature", "byte signatures that survive a game update", ["aob-gen", "rea"], "signature signatures aob sigscan", "pattern"),
    _route("packer", "compiler, packer and protector detection", ["die", "pe-recon", "upx"], "packer packed protector upx vmprotect themida", "unpack"),
    _route("binary-format", "an undocumented file format: look, then write a parser", ["imhex", "kaitai", "quickbms"],
           "hex kaitai", "format structure parser save savegame layout"),
    _route("pe-facts", "PE facts and capabilities", ["pe-recon", "capa", "floss", "die"], "",
           "imports exports header capabilities capability strings pdb malware"),
    _route("native", "native code: REA first, Ghidra headless, Craft Anything's quick inventory",
           ["rea", "ghidra:analyzeHeadless", "craft-anything:craft-anything-cli"], "",
           "native x64 x86 stripped decompile decompiler disassemble disassembly function functions exe dll binary reverse analyze analyse damage health "
           "ammo offset address xref xrefs ghidra cpp routine procedure pseudocode"),
    _route("clean-room", "clean-room study and an agent rebuild of an app, site or game",
           ["craft-anything:craft-anything-cli", "replica-skill"], "", "rebuild clone recreate remake cleanroom parity"),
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
                  "use using get have has just like also out off one two new all are was not but you your my file files "
                  "in of on to is it by as at or if an be do does so we me no up its it's what which who when where why "
                  "game games app apps tool tools inside without extract read find open edit make create build module modules".split())


_SPELLED = ((re.compile(r"\bre engine\b"), " reengine "), (re.compile(r"\bnode\.?js\b"), " javascript "),
            (re.compile(r"\btotal war\b"), " totalwar "), (re.compile(r"\bdata\.win\b"), " gamemaker "),
            (re.compile(r"(?<![a-z0-9])c#"), " csharp "), (re.compile(r"(?<![a-z0-9])f#"), " fsharp "),
            (re.compile(r"(?<![a-z0-9])vb\.net\b"), " vbnet "))


def _words(text: str) -> set[str]:
    text = text.lower()
    for pattern, word in _SPELLED:  # "C#" and "F#" lose the '#' to the tokenizer
        text = pattern.sub(word, text)
    return {w for w in re.findall(r"[a-z0-9]+", text) if len(w) > 1 and w not in _STOP}


def _rank(request: str, rows: list[dict]) -> list[tuple[float, dict]]:
    """Catalog rows by how much their rarest shared words say: a word most rows carry counts for
    almost nothing, so "unpack a .foo archive" does not list every tool that unpacks something."""
    docs = [_words(f"{r['id']} {r['name']} {r['job']}") for r in rows]
    scored = [0.0] * len(rows)
    for w in _words(request):
        hits = [(i, 1.0 if w in d else 0.5) for i, d in enumerate(docs)
                if w in d or (len(w) >= 5 and any(len(x) >= 5 and x[:5] == w[:5] for x in d))]
        for i, weight in hits:
            scored[i] += weight * math.log(1 + len(rows) / len(hits))
    return sorted(((s, r) for s, r in zip(scored, rows, strict=True) if s), key=lambda t: (-t[0], not t[1]["installed"]))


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
        # "sprite" or "model" alone is any engine; the asset route needs Unity named.
        if score and not (intent[0] == "unity-assets" and not words & markers):
            hits.append((score, order, intent))
    return sorted(hits, key=lambda h: (-h[0], h[1]))


def _opens_window(shim: Path) -> bool:
    """Whether the program behind a .cmd shim is a GUI one (PE subsystem 2): it has no --help to print."""
    try:
        target = re.search(r'^"([^"]+\.exe)"', shim.read_text(encoding="utf-8", errors="replace"), re.M | re.I)
        with open(target.group(1).replace("%~dp0", str(shim.parent) + os.sep), "rb") as exe:
            head = exe.read(4096)
        at = int.from_bytes(head[60:64], "little")
        return head[at:at + 4] == b"PE\0\0" and int.from_bytes(head[at + 92:at + 94], "little") == 2
    except (OSError, AttributeError):
        return False


def _next_step(kit: Path | None, row: dict, shim: str | None, tri, fmt: str = "", path: str | None = None) -> str:
    """The exact command to run next: the tool's real arguments, the named path filled in."""
    if row["installed"] and row["shims"]:
        shim = shim or row["shims"][0]
        argv = (tri.REA_COMMANDS.get(fmt or "pe-native") if shim == "rea" else None) or USAGE.get(f"{shim}:{fmt}" if fmt else shim)
        if argv is None:
            argv = tri.ANALYZERS[shim][1] if shim in tri.ANALYZERS else []
        if not argv:
            opened = tri.shim_path(kit, shim)
            return f'"{opened}" (opens a window)' if opened and _opens_window(opened) else f"rethis run {shim} --help"
        words = [a.replace("{target}", path or "<file>").replace("{root}", path or "<game-folder>") for a in argv]
        words = [w if re.fullmatch(r"[\w.\\/:+@=,-]+", w) else f'"{w}"' for w in words]
        return " ".join(["rethis", *([] if tri.RUNS_AS.get(shim) == "rethis" else ["run", shim]), *words])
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
    # A path given as its own argument, or as one word inside the request sentence.
    words = [*a.request, *(w.strip("\"'") for w in request.split())]
    path = next((w for w in words if re.search(r"[\\/.]", w) and len(w) > 2 and os.path.exists(w)), None)
    rows = {r["id"]: r for r in _tool_rows(kit, tri)}
    picked: list[dict] = []
    seen: set[tuple] = set()

    def pick(row: dict, shim: str, fmt: str, via: str) -> None:
        if (row["id"], fmt) in seen or len(picked) >= PLAN_ROWS:
            return
        seen.add((row["id"], fmt))
        picked.append({"id": row["id"], "job": row["job"], "installed": row["installed"], "shim": shim or (row["shims"] or [None])[0],
                       "via": via, "next": _next_step(kit, row, shim or None, tri, fmt, path)})

    intents = _intent_hits(request)
    # A route far behind the best one matched a passing word; it would only crowd out the answer.
    # "decompile" next to a named format is that format's job, not a native one.
    intents = [h for h in intents if h[0] * 3 > intents[0][0] or (h[0] * 3 == intents[0][0] and h[2][0] != "native")]
    for _hit, _, (name, _desc, _, tools, _markers) in intents:
        for entry in tools:
            tool_id, shim, fmt = (entry.split(":") + ["", ""])[:3]
            if tool_id in rows:
                pick(rows[tool_id], shim, fmt, "route:" + name)
    # The catalog's own words answer what the routes do not cover: with a route, only a word that
    # singles out a tool or two and that no route knows; without one, a word a handful of tools share.
    if not intents or picked:
        used = {w for intent in INTENTS for w in intent[2]} if picked else set()
        rest = " ".join(w for w in _words(request) if w not in used and w.rstrip("s") not in used)
        ranked = _rank(rest, list(rows.values()))
        for score, row in ranked[:2 if picked else PLAN_ROWS]:
            if score >= max(ranked[0][0] * 0.6, 3.9 if picked else 3.2) and not any(row["id"] == p["id"] for p in picked):
                pick(row, "", "", "catalog")
    start = f'rethis triage "{path}"' if path else "rethis triage <file-or-folder>: the bytes decide the route"
    doc = {"ok": True, "request": request, "kit": str(kit) if kit else None,
           "routes": [{"route": name, "about": about} for _, _, (name, about, *_) in intents[:3]],
           "start": start, "matches": picked,
           "note": "replace <...> before running; triage reads the bytes when the format is unknown. Routes are a starting point: "
                   "any other method that fits the target is fine"}
    if not picked and intents:
        doc["note"] = intents[0][2][1]
    elif not intents:
        # A keyword miss says nothing about the job. Hand over the whole map and let the reader judge.
        doc["note"] = ("no route matched these words, which does not mean the kit cannot do it: pick a route from all_routes by meaning, "
                       "ask again in its words, or triage the target")
        if picked:
            doc["note"] += ". The matches only share a word with the request and may be unrelated"
        doc["all_routes"] = {name: about for name, about, *_ in INTENTS}
    return emit(_bounded(doc, "matches", "rethis tools <query> --full"))


def cmd_tools(a, kit, tri) -> int:
    rows = _tool_rows(kit, tri)
    if a.installed:
        rows = [r for r in rows if r["installed"]]
    query = " ".join(a.query)
    if query:
        rows = [r for _score, r in _rank(query, rows)]
    if not a.full:
        # Trim fields before rows: the whole catalog without the job text fits the ceiling.
        rows = [dict({"id": r["id"], "installed": r["installed"], "shim": (r["shims"] or [None])[0]},
                     **({"job": r["job"][:120]} if query else {})) for r in rows]
    doc = {"ok": True, "kit": str(kit) if kit else None, "count": len(rows), "tools": rows}
    if not query and not a.full:
        doc["hint"] = "rethis tools <words> adds each match's job; --full adds every field"
    return emit(doc if a.full else _bounded(doc, "tools", "rethis tools --full"))


def cmd_triage(a, kit, tri) -> int:
    argv = [a.target, *(["--run"] if a.run else []), *(["--deep"] if a.deep else []), *(["--out", a.out] if a.out else []),
            *(["--timeout", str(a.timeout)] if a.timeout else []), *(["--kit", str(kit)] if kit else [])]
    return int(tri.main(argv) or 0)


def _keep(kit: Path, shim: str, text: str, suffix: str) -> Path:
    """The whole output of one run, where the reply only has room for its end."""
    folder = kit / "sandbox" / "work" / "_runs"
    folder.mkdir(parents=True, exist_ok=True)
    handle, path = tempfile.mkstemp(prefix=f"{time.strftime('%Y%m%d-%H%M%S')}-{shim}-", suffix="." + suffix, dir=folder)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
        out.write(text)
    return Path(path)


def cmd_run(a, kit, tri) -> int:
    shim = tri.shim_path(kit, a.shim)
    if shim is None:
        known = sorted(p.stem for p in (kit / "sandbox" / "bin").glob("*.cmd")) if kit else []
        close = [k for k in known if a.shim.lower()[:4] in k.lower()][:8]
        return emit({"ok": False, "error": f"no shim named {a.shim!r} in the kit", "did_you_mean": close,
                     "fix": "pick an installed shim, or install the tool that provides it",
                     "next": "rethis tools --installed"}, EXIT_MISSING)
    if a.cwd and not Path(a.cwd).is_dir():
        return emit({"ok": False, "error": f"--cwd is not a folder: {a.cwd}", "fix": "create it first", "next": "rethis capabilities run"}, EXIT_USAGE)
    r = tri.launch(shim, list(a.args), a.timeout, a.cwd)
    out = r["stdout"].decode("utf-8", "replace")
    err = r["stderr"].decode("utf-8", "replace")
    doc = {"ok": r["exit"] == 0, "shim": str(shim), "exit": r["exit"], "seconds": r["seconds"], "error": r["error"]}
    long = 0 < a.max_chars < len(out)
    try:
        data = json.loads(out) if out.strip() else None
        if long:
            doc["data_shape"] = {k: type(v).__name__ for k, v in list(data.items())[:40]} if isinstance(data, dict) else f"{type(data).__name__} of {len(data)}"
            doc["stdout_file"] = str(_keep(kit, a.shim, out, "json"))
        else:
            doc["data"] = data
    except ValueError:
        doc["stdout"] = out[-a.max_chars:] if long else out
        if long:
            doc["stdout_file"] = str(_keep(kit, a.shim, out, "txt"))
    if long:
        doc["stdout_truncated"] = len(out)
    if err.strip():
        doc["stderr"] = err[-4000:]
        if len(err) > 4000:
            doc["stderr_file"] = str(_keep(kit, a.shim, err, "stderr.txt"))
    return emit(doc, EXIT_OK if doc["ok"] else EXIT_FAIL)


def cmd_unity_export(a, kit, tri) -> int:
    """AssetRipper has no command line for exports: it is a web app on 127.0.0.1. Start it
    headless, load the target, export, end it, and report what landed on disk."""
    source, out = Path(a.source).resolve(), Path(a.out).resolve()
    if not source.exists():
        return emit({"ok": False, "error": f"no such file or folder: {source}", "fix": "pass a Unity bundle, .assets file or game folder",
                     "next": "rethis triage <game-folder>"}, EXIT_FAIL)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        # AssetRipper deletes what is in the export folder before it writes.
        return emit({"ok": False, "error": f"the output folder is not empty: {out}",
                     "fix": "name a new folder; the exporter clears its output folder first",
                     "next": f'rethis unity-export "{source}" "{out}-2"'}, EXIT_FAIL)
    shim = tri.shim_path(kit, "assetripper")
    if shim is None:
        return emit({"ok": False, "error": "AssetRipper is not installed in the kit", "fix": "install it once",
                     "next": _installer_command(kit, "assetripper")}, EXIT_MISSING)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    log = Path(tempfile.mkdtemp(prefix="rethis-unity-")) / "assetripper.log"
    base, web = f"http://127.0.0.1:{port}", urllib.request.build_opener(urllib.request.ProxyHandler({}))
    started = time.monotonic()
    deadline = started + a.timeout

    def post(route: str, path: Path) -> None:
        body = urllib.parse.urlencode({"path": str(path)}).encode()
        with web.open(base + route, body, timeout=max(1.0, deadline - time.monotonic())) as reply:
            reply.read()

    process = tri.start(shim, ["--headless", "--port", str(port), "--log-path", str(log)], subprocess.DEVNULL)
    error = None
    try:
        while True:
            try:
                # Windows spends two seconds on a refused connect; a short probe finds the port as it opens.
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError as exc:
                if process.poll() is not None or time.monotonic() > min(deadline, started + 90):
                    raise RuntimeError(f"AssetRipper did not start (exit {process.poll()})") from exc
                time.sleep(0.2)
        post("/LoadFolder" if source.is_dir() else "/LoadFile", source)
        post("/Export/UnityProject" if a.project else "/Export/PrimaryContent", out)
    except (OSError, RuntimeError) as exc:
        error = f"{type(exc).__name__}: {exc}"
    finally:
        tri._kill_tree(process)
        process.wait(30)
    kinds: dict[str, int] = {}
    for item in out.rglob("*") if out.is_dir() else ():
        if item.is_file():
            kinds[item.suffix.lower() or "(none)"] = kinds.get(item.suffix.lower() or "(none)", 0) + 1
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []
    trouble = [line[:300] for line in lines if re.search(r"\[(?:Warning|Error)\]|Exception", line)]
    # As a project it copies the game's own DLLs even when it could read no asset, so files on disk prove nothing.
    if not error and (not kinds or any("could not find any valid assets" in line for line in trouble)):
        error = "AssetRipper read no Unity assets from this target"
    doc = {"ok": not error, "source": str(source), "out": str(out), "mode": "unity-project" if a.project else "files",
           "files": sum(kinds.values()), "by_type": dict(sorted(kinds.items(), key=lambda k: -k[1])),
           "seconds": round(time.monotonic() - started, 1), "warnings": len(trouble), "warning_lines": trouble[:6]}
    if any("Dependency '" in line for line in trouble):
        doc["hint"] = "materials and textures this target shares live in other bundles: export a folder that holds them too"
    if error:
        doc.update(error=error, fix="read the log; a game made with a newer Unity than AssetRipper knows gives nothing, and UnityPy in the kit "
                                    "may still read it; for a large game export one bundle or raise --timeout",
                   next=f'rethis triage "{source}"')
    if error or trouble:
        doc["log"] = str(log)
    else:
        shutil.rmtree(log.parent, ignore_errors=True)
    return emit(doc, EXIT_FAIL if error else EXIT_OK)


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
           "mcp": "sandbox/bin/forge-mcp.cmd, or python kit/forge_mcp.py in a checkout (opt-in stdio server: plan, triage, tools, run, capabilities, doctor)",
           "next": "rethis plan \"<request>\" or rethis triage <file-or-folder>"}
    if not a.full:
        doc["more"] = "rethis capabilities <command> for its arguments; --full for all"
    return emit(doc)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(f"{self.prog}: {message}")


class _Usage(Exception):
    pass


def _seconds(text: str) -> float:
    value = float(text)
    if not 0 < value < 1e7:
        raise ValueError(text)
    return value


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
    s.add_argument("--deep", action="store_true", help="run every static analyzer that fits and keep all output (minutes)")
    s.add_argument("--out", help="folder for kept output")
    s.add_argument("--timeout", type=_seconds, help="seconds per analyzer (default 120, deep ones 1800)")
    s = sub.add_parser("tools", help="search the catalog: id, installed, shim (job with a query)")
    s.add_argument("query", nargs="*")
    s.add_argument("--installed", action="store_true", help="only installed tools")
    s.add_argument("--full", action="store_true", help="every field, shim paths included, no size limit")
    s = sub.add_parser("run", help="run one sandbox/bin shim with a bounded wait; output parsed as JSON when it is")
    s.add_argument("shim")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.add_argument("--timeout", type=_seconds, default=600, help="seconds before the tool's process tree is ended")
    s.add_argument("--max-chars", type=int, default=40000, help="longer output goes to a file and the reply keeps its end (0 = never)")
    s.add_argument("--cwd", help="folder to run the tool in, for tools that write beside themselves")
    s = sub.add_parser("unity-export", help="export a Unity bundle, .assets file or game folder to files (GLB, PNG, audio, JSON) without a GUI")
    s.add_argument("source", help="bundle, .assets file or game folder; a whole game is loaded into memory, one bundle takes about a second")
    s.add_argument("out", help="a new or empty folder")
    s.add_argument("--project", action="store_true", help="write an editable Unity project (scenes, prefabs, scripts) instead")
    s.add_argument("--timeout", type=_seconds, default=1800, help="seconds for the whole export (default 1800)")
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
            "unity-export": cmd_unity_export,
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
        if a.kit and kit is None:
            return emit({"ok": False, "error": f"no kit at {a.kit}", "fix": "pass a folder that holds sandbox/bin, or leave --kit out",
                         "next": "rethis doctor"}, EXIT_MISSING)
        return COMMANDS[a.cmd](a, kit, tri)
    except Exception as e:  # noqa: BLE001 - one JSON object, whatever went wrong
        return emit({"ok": False, "error": f"{type(e).__name__}: {e}", "command": a.cmd,
                     "next": f"rethis capabilities {a.cmd}"}, EXIT_FAIL)


if __name__ == "__main__":
    sys.exit(main())
