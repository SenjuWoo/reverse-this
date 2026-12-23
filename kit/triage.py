#!/usr/bin/env python3
"""First look at an unknown target: what it is, which installed tools read it, what to run.

    re-triage <file-or-folder> [--run | --deep] [--out DIR] [--kit ROOT] [--timeout SECONDS]

The target is identified from its bytes (a folder from the files in it). The answer
is one JSON document: the format with the evidence for it, every analyzer in this
kit that applies and whether it is installed, and the commands to run next.

`--run` also executes the quick, read-only static analyzers that are installed and
keeps their output under the kit's work folder; `--deep` runs every static analyzer
that fits, decompilers included. The target itself is never executed, loaded or
modified. What it recognises is data: kit/formats.json, plus the rows a kit's own
agents add in sandbox/formats.local.json. A tool that is missing or fails is reported in the
result and does not stop the others.

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mmap
import os
import re
import struct
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VERSION = "2"
READ_HEAD = 1 << 16
HASH_LIMIT = 8 << 30          # hashing more than this is announced, not skipped silently
POINTER = ("ReverseThis", "kit.json")

# shim, what it answers, argv after the shim ({target} is replaced), quick = safe for --run
ANALYZERS = {
    "pe-recon": ("PE fingerprint: bitness, graphics APIs, anti-cheat markers, RTTI, proxy DLL candidates", ["{target}"], True),
    "diec": ("compiler, linker, packer and protector detection", ["-j", "{target}"], True),
    "rz-bin": ("headers, sections, imports, exports, security flags", ["-I", "-j", "{target}"], True),
    "capa": ("capabilities from static rules (minutes on a large binary)", ["-j", "{target}"], False),
    "floss": ("decoded and stack strings (minutes on a large binary)", ["-j", "{target}"], False),
    "yr": ("YARA-X: match your own rules, JSON output", ["scan", "--output-format", "json", "<rules.yar>", "{target}"], False),
    "ghidriff": ("compare with another build of the same binary: added, removed and changed functions (minutes)", ["--no-symbols", "-o", "<out-dir>", "{target}", "<newer-build>"], False),
    "analyzeHeadless": ("Ghidra decompile without a GUI", ["<project-dir>", "<project-name>", "-import", "{target}"], False),
    # Fast first look, then depth: Craft Anything's built-in engine lists every function in
    # about a second and writes nothing without --project; REA over the kit Ghidra is the
    # default for depth (more function bodies, typed dossiers, ~0.2 s decompiles once its
    # MCP session is warm). Measured 2026-12-01; see VALIDATION.md.
    "craft-anything-cli": ("fast first look: every function with size, blocks and thunks in about a second (built-in engine, read-only)", ["--deep", "native-functions-list", "{target}", "--limit", "5000"], True),
    "rea": ("default deep analysis: REA over the kit Ghidra (function bodies, typed decompile, callers, call paths); agents use its MCP session", ["list-procedures", "{target}", "--provider", "ghidra", "--json"], False),
    "ilspycmd": (".NET decompile to C#", ["-p", "-o", "<out-dir>", "{target}"], False),
    "de4dot": (".NET obfuscator detection; drop -d and add -o <file> to write a cleaned copy", ["-d", "{target}"], True),
    "dnspy": (".NET debug and edit (GUI)", ["{target}"], False),
    "il2cppdumper": ("IL2CPP metadata v16-v31: recover type and method names from GameAssembly + global-metadata.dat. Create the output folder first: without it the dump lands in the tool's own folder", ["<GameAssembly.dll>", "<global-metadata.dat>", "<out-dir>"], False),
    "cpp2il": ("IL2CPP metadata v23-v39 incl. Unity 6: dummy DLLs with every type, method and field name", ["--game-path", "<game-folder>", "--output-as", "dummydll", "--output-to", "<out-dir>"], False),
    "assetripper": ("Unity: export every asset to files (GLB, PNG, audio, JSON); --project writes an editable Unity project instead", ["unity-export", "{root}", "<new-out-dir>"], False),
    "fmodel": ("Unreal: browse and export packaged assets (GUI)", [], False),
    "repak": ("Unreal .pak: list and unpack", ["list", "{target}"], False),
    "retoc": ("Unreal IoStore (.utoc/.ucas): list and convert", ["list", "{target}"], False),
    "uassetgui": ("Unreal: view and edit one .uasset (GUI)", ["{target}"], False),
    "gdre": ("Godot: recover a project from a .pck or executable", ["--headless", "--recover={target}", "--output=<out-dir>"], False),
    "utmt-cli": ("GameMaker data.win: dump code, strings and assets", ["dump", "{target}", "-c", "UMT_DUMP_ALL", "-s", "-o", "<out-dir>"], False),
    "source2viewer-cli": ("Source 2 VPK: list and export", ["-i", "{target}", "-l"], False),
    "bspsrc": ("Source BSP: decompile a map", ["{target}"], False),
    "crowbar": ("Source models: decompile and compile (GUI)", [], False),
    "jadx": ("Android/Java: decompile DEX, APK or JAR to Java", ["-d", "<out-dir>", "{target}"], False),
    "apktool": ("APK: decode resources and smali", ["d", "-f", "{target}", "-o", "<out-dir>"], False),
    "vineflower": ("Java bytecode decompile", ["{target}", "<out-dir>"], False),
    "pyinstxtractor-ng": ("PyInstaller: unpack the embedded archive", ["{target}"], False),
    "pycdc": ("Python bytecode to source; newer Python versions come out incomplete", ["{target}"], True),
    "pycdas": ("Python bytecode disassembly, when pycdc stops short", ["{target}"], True),
    "unluac": ("compiled Lua 5.0-5.5, LuaJIT 2.1 or Luau to source", ["{target}"], True),
    "wakaru": ("JavaScript bundle: split into modules and undo minification", ["{target}", "--unpack", "-o", "<out-dir>"], False),
    "ffdec-cli": ("Flash/Scaleform: export ActionScript; replace `script` with `all` for images, shapes and sounds", ["-export", "script", "<out-dir>", "{target}"], False),
    "ffdec": ("Flash/Scaleform browser and editor (GUI)", ["{target}"], False),
    "ree-pak": ("RE Engine .pak: unpack with real names from a path list", ["unpack", "-p", "<game.list>", "-i", "{target}", "-o", "<out-dir>"], False),
    "asar": ("Electron app.asar: list and extract", ["list", "{target}"], False),
    "wasm-tools": ("WebAssembly: print, validate, demangle", ["print", "{target}"], False),
    "7z": ("archives and installers: list without extracting", ["l", "{target}"], True),
    "upx": ("UPX: test or unpack a packed executable", ["-t", "{target}"], False),
    "quickbms": ("custom game archives through a BMS script", ["<script.bms>", "{target}", "<out-dir>"], False),
    "wolvenkit-cli": ("REDengine .archive: list and extract", ["unbundle", "{target}", "-o", "<out-dir>"], False),
    "rpfm": ("Total War .pack files (GUI)", [], False),
    "nstool": ("Nintendo Switch containers: NSO, NRO, NCA, XCI", ["{target}"], False),
    "vgmstream": ("game audio (Wwise .wem/.bnk, FMOD .fsb/.bank, Bink audio): stream metadata; drop -m and add -o to decode to WAV", ["-m", "{target}"], True),
    "texdiag": ("DDS: format, size and mip information", ["info", "{target}"], True),
    "imhex": ("hex editor with pattern language (GUI)", ["{target}"], False),
    "kaitai-struct-compiler": ("write a parser for an unknown binary format", [], False),
    "redress": ("Go binary: compiler, modules and package counts; also packages, types, source, gomod", ["info", "{target}"], True),
    "gore-sym": ("Go binary: function and type names as JSON (archived upstream, second opinion)", ["-t", "-p", "{target}"], False),
    "frida": ("live instrumentation of a running process you own", [], False),
    "x64dbg": ("native debugger (GUI)", ["{target}"], False),
}

# AssetRipper takes no file argument (it is a local web app): `rethis unity-export` drives it headless.
RUNS_AS = {"assetripper": "rethis"}

# Format id -> the REA subcommand that reads that format. Native code keeps the
# deep procedure inventory; the rest are the bounded readers REA 7.1.0 added, so
# a file no other installed tool understands still has an exact command.
REA_DEFAULT = ["list-procedures", "{target}", "--provider", "ghidra", "--json"]
REA_COMMANDS = {
    "pe-native": REA_DEFAULT,
    "elf": REA_DEFAULT,
    "macho": REA_DEFAULT,
    "pe-go": ["inspect-go-binary", "{target}", "--json"],
    "pe-dotnet": ["inventory-managed-features", "{target}", "--json"],
    "il2cpp-metadata": ["inspect-il2cpp-metadata", "{target}", "--json"],
    "wasm": ["inspect-wasm-artifact", "{target}", "--json"],
    "python-bytecode": ["inspect-python-pyc", "{target}", "--json"],
    "evtx": ["inspect-evtx-archive", "{target}", "--max-records", "200", "--json"],
    "lnk": ["inspect-windows-shortcut", "{target}", "--json"],
    "sqlite": ["inspect-sqlite-database", "{target}", "--json"],
    "model-artifact": ["inspect-model-artifact", "{target}", "--json"],
    "nupkg": ["inspect-nuget-nupkg", "{target}", "--json"],
    "vsix": ["inspect-vsix-package", "{target}", "--json"],
    "iso": ["inspect-artifact", "{target}", "--json"],
    "pcap": ["inspect-pcap-capture", "{target}", "--json"],
}
# Formats whose REA reader is a bounded single pass: --run may execute them.
REA_QUICK = frozenset({"pe-go", "pe-dotnet", "il2cpp-metadata", "wasm", "python-bytecode",
                       "evtx", "lnk", "sqlite", "model-artifact", "nupkg", "vsix"})

# format id -> (family, title, analyzers in the order to reach for them)
FORMATS = {
    "pe-native": ("executable", "Windows PE, native code", ["pe-recon", "diec", "rz-bin", "rea", "craft-anything-cli", "capa", "floss", "analyzeHeadless", "x64dbg", "yr", "ghidriff"]),
    "pe-dotnet": ("executable", "Windows PE, .NET assembly", ["diec", "rea", "ilspycmd", "de4dot", "dnspy", "pe-recon", "rz-bin"]),
    "pe-dotnet-bundle": ("executable", "Windows PE, .NET single-file bundle", ["ilspycmd", "diec", "pe-recon", "rz-bin"]),
    "pe-go": ("executable", "Windows PE, Go", ["rea", "redress", "gore-sym", "pe-recon", "diec", "rz-bin", "analyzeHeadless"]),
    "pe-pyinstaller": ("executable", "Windows PE, PyInstaller bundle", ["pyinstxtractor-ng", "diec", "pe-recon"]),
    "pe-upx": ("executable", "Windows PE, UPX packed", ["upx", "diec", "pe-recon", "rz-bin"]),
    "pe-nsis": ("package", "Windows PE, NSIS installer", ["7z", "diec", "pe-recon"]),
    "pe-godot": ("executable", "Windows PE with an embedded Godot pack", ["gdre", "pe-recon", "diec"]),
    "elf": ("executable", "ELF", ["diec", "rz-bin", "rea", "craft-anything-cli", "capa", "floss", "analyzeHeadless", "yr", "ghidriff"]),
    "macho": ("executable", "Mach-O", ["diec", "rz-bin", "rea", "craft-anything-cli", "analyzeHeadless"]),
    "wasm": ("executable", "WebAssembly module", ["wasm-tools", "rea", "rz-bin"]),
    "java-class": ("bytecode", "Java class file", ["vineflower", "jadx"]),
    "dex": ("bytecode", "Android DEX", ["jadx"]),
    "apk": ("package", "Android APK", ["jadx", "apktool", "7z"]),
    "jar": ("package", "Java archive", ["jadx", "vineflower", "7z"]),
    "asar": ("package", "Electron asar archive", ["asar"]),
    "zip": ("archive", "ZIP archive", ["7z"]),
    "7z": ("archive", "7-Zip archive", ["7z"]),
    "rar": ("archive", "RAR archive", ["7z"]),
    "gzip": ("archive", "gzip stream", ["7z"]),
    "cab": ("archive", "Microsoft cabinet", ["7z"]),
    "ole": ("archive", "OLE compound file (MSI installer, legacy Office)", ["7z"]),
    "iso": ("archive", "ISO 9660 disc image", ["7z", "rea"]),
    "xz": ("archive", "xz stream", ["7z"]),
    "bzip2": ("archive", "bzip2 stream", ["7z"]),
    "zstd": ("archive", "Zstandard frame", ["7z"]),
    "unityfs": ("game-data", "Unity asset bundle", ["assetripper"]),
    "unity-assets": ("game-data", "Unity serialized assets", ["assetripper"]),
    "il2cpp-metadata": ("game-data", "Unity IL2CPP global-metadata.dat", ["rea", "il2cppdumper", "cpp2il"]),
    "unreal-pak": ("game-data", "Unreal .pak", ["repak", "fmodel"]),
    "unreal-iostore": ("game-data", "Unreal IoStore container", ["retoc", "fmodel"]),
    "unreal-asset": ("game-data", "Unreal package (.uasset/.umap)", ["uassetgui", "fmodel"]),
    "unreal3-package": ("game-data", "Unreal Engine 3 package (.upk)", ["imhex", "quickbms"]),
    "godot-pck": ("game-data", "Godot pack", ["gdre"]),
    "gamemaker": ("game-data", "GameMaker data file", ["utmt-cli"]),
    "source-vpk": ("game-data", "Valve VPK", ["source2viewer-cli"]),
    "respawn-vpk": ("game-data", "Respawn VPK (Titanfall / Apex, LZHAM alpha)", ["rz-bin", "imhex"]),
    "source-bsp": ("game-data", "Source engine map", ["bspsrc"]),
    "red-archive": ("game-data", "REDengine archive", ["wolvenkit-cli"]),
    "total-war-pack": ("game-data", "Total War pack (PFH)", ["rpfm"]),
    "renpy-rpa": ("game-data", "Ren'Py archive (RPA)", ["imhex"]),
    "wwise-bank": ("audio", "Wwise sound bank (.bnk)", ["vgmstream"]),
    # vgmstream does not open the AKPK container itself (checked on a real Sleeping Dogs SFX.pck: exit 1).
    "wwise-pack": ("audio", "Wwise file package (AKPK .pck)", ["quickbms"]),
    "riff-audio": ("audio", "RIFF/RIFX WAVE audio (Wwise .wem when the format tag is 0xFFFF)", ["vgmstream"]),
    "fmod-bank": ("audio", "FMOD Studio bank (.bank)", ["vgmstream"]),
    "fmod-fsb": ("audio", "FMOD sound bank (FSB5)", ["vgmstream"]),
    "bink": ("video", "Bink video", ["vgmstream"]),
    "dds": ("texture", "DirectDraw Surface texture", ["texdiag"]),
    "switch": ("executable", "Nintendo Switch container", ["nstool"]),
    "lua-bytecode": ("bytecode", "compiled Lua", ["unluac", "imhex"]),
    "luajit-bytecode": ("bytecode", "compiled LuaJIT", ["unluac", "imhex"]),
    "python-bytecode": ("bytecode", "compiled Python", ["rea", "pycdc", "pycdas"]),
    "evtx": ("event-log", "Windows Event Log", ["rea"]),
    "lnk": ("metadata", "Windows shortcut (.lnk)", ["rea"]),
    "sqlite": ("database", "SQLite database", ["rea"]),
    "model-artifact": ("model", "model weights or checkpoint (GGUF, safetensors, PyTorch, pickle)", ["rea"]),
    "nupkg": ("package", "NuGet package", ["rea", "7z"]),
    "vsix": ("package", "VS Code extension", ["rea", "7z"]),
    "pcap": ("capture", "packet capture (pcap/pcapng)", ["rea"]),
    "bethesda-plugin": ("game-data", "Bethesda plugin or archive", []),
    "unknown": ("unknown", "not recognised", ["diec", "7z", "imhex", "kaitai-struct-compiler", "quickbms"]),
}

ENGINES = {
    "unity-il2cpp": ("Unity, IL2CPP", ["il2cppdumper", "cpp2il", "assetripper", "rea", "analyzeHeadless"]),
    "unity-mono": ("Unity, Mono", ["ilspycmd", "de4dot", "dnspy", "assetripper"]),
    "unreal": ("Unreal Engine", ["fmodel", "repak", "retoc", "uassetgui"]),
    "godot": ("Godot", ["gdre"]),
    "gamemaker": ("GameMaker", ["utmt-cli"]),
    "source": ("Source engine", ["source2viewer-cli", "bspsrc", "crowbar"]),
    "respawn": ("Respawn Source fork (Titanfall / Apex)", ["rz-bin", "imhex"]),
    "electron": ("Electron", ["asar", "wakaru"]),
    "renpy": ("Ren'Py", ["imhex"]),
    "rpgmaker": ("RPG Maker MV/MZ", ["7z"]),
    "redengine": ("REDengine", ["wolvenkit-cli"]),
    "bethesda": ("Creation Engine", []),
    "java": ("Java application", ["jadx", "vineflower"]),
}

# GUI programs, live attachers and exporters that can write tens of gigabytes: offered, never
# started by --deep. analyzeHeadless without a script only builds a project; REA covers it.
NOT_DEEP = frozenset({"dnspy", "fmodel", "uassetgui", "crowbar", "rpfm", "imhex", "ffdec", "frida", "x64dbg",
                      "assetripper", "wolvenkit-cli", "analyzeHeadless"})
# In a game folder these read one kind of file, not whatever the first target is.
INPUT_SUFFIX = {"repak": (".pak",), "retoc": (".utoc",), "ree-pak": (".pak",), "wolvenkit-cli": (".archive",),
                "bspsrc": (".bsp",), "uassetgui": (".uasset", ".umap"), "source2viewer-cli": (".vpk",),
                "wakaru": (".js",), "ffdec-cli": (".swf", ".gfx")}
# These stop when their output folder is missing.
NEEDS_OUT_DIR = frozenset({"ilspycmd", "vineflower", "quickbms", "analyzeHeadless", "il2cppdumper"})


# ------------------------------------------------------------------- knowledge

# Formats and engines kept as data: kit/formats.json, then the kit's own sandbox/formats.local.json,
# which an agent extends when it works a format out. A broken row is reported, never fatal.
MAGIC: list[dict] = []
DATA_ENGINES: list[dict] = []
NOTES: dict[str, str] = {}


def _magic_bytes(text: str) -> bytes:
    return bytes.fromhex(text[4:]) if text.startswith("hex:") else text.encode("latin-1")


def _text(value) -> str:
    if not isinstance(value, str):
        raise TypeError("%r is not text" % (value,))
    return value


def _texts(row: dict, key: str) -> list[str]:
    """A list of strings; one string counts as a list of one."""
    value = row.get(key) or []
    return [_text(v) for v in ([value] if isinstance(value, str) else value)]


def load_knowledge(path: Path, first: bool = False) -> list[str]:
    """Merge one knowledge file. Returns what was wrong with it, one line per bad row."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        return ["%s could not be read: %s" % (path.name, exc)]
    problems, magics, engines = [], [], []
    if not isinstance(doc, dict):
        return ["%s was ignored: it must be an object with formats and engines lists" % path.name]
    problems += ["%s: %s was ignored: it must be a list" % (path.name, key) for key in ("formats", "engines")
                 if doc.get(key) is not None and not isinstance(doc[key], list)]
    for kind, rows in (("format", doc.get("formats")), ("engine", doc.get("engines"))):
        for row in rows if isinstance(rows, list) else []:
            try:
                name, title, tools = _text(row["id"]), _text(row["title"]), _texts(row, "tools")
                family, note, ext = _text(row.get("family") or "unknown"), _text(row.get("note") or ""), _texts(row, "ext")
                unknown = [t for t in tools if t not in ANALYZERS]
                if unknown:
                    problems.append("%s: %s %s names unknown analyzers: %s" % (path.name, kind, name, ", ".join(unknown)))
                    tools = [t for t in tools if t in ANALYZERS]
                if kind == "format":
                    magic = _magic_bytes(row["magic"]) if row.get("magic") else b""
                    offset = int(row.get("offset", 0))
                    if offset < 0 or not (magic or ext):
                        raise ValueError("needs magic or ext, and an offset of 0 or more")
                    magics.append({"id": name, "magic": magic, "offset": offset, "ext": tuple(e.lower() for e in ext), "local": first})
                    FORMATS[name] = (family, title, tools)
                else:
                    conditions = [row["any"]] if isinstance(row["any"], dict) else row["any"]
                    if not isinstance(conditions, list) or not conditions or not all(
                            isinstance(c, dict) and c and all(isinstance(v, str) for v in c.values()) for c in conditions):
                        raise ValueError('any must be a list of conditions like {"file": "*.pak"}')
                    engines.append({"id": name, "any": conditions, "targets": _texts(row, "targets"), "local": first})
                    ENGINES[name] = (title, tools)
                if note:
                    NOTES[name] = note
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                problems.append("%s: a %s row was skipped (%s: %s)" % (path.name, kind, type(exc).__name__, exc))
    if first:
        MAGIC[:0], DATA_ENGINES[:0] = magics, engines
    else:
        MAGIC.extend(magics)
        DATA_ENGINES.extend(engines)
    return problems


KNOWLEDGE_PROBLEMS = load_knowledge(Path(__file__).resolve().with_name("formats.json"))
_LOCAL_LOADED: set[str] = set()


def load_local_knowledge(kit: Path | None) -> list[str]:
    """The rows this kit's agents added, once per process."""
    if kit is None or str(kit) in _LOCAL_LOADED:
        return []
    _LOCAL_LOADED.add(str(kit))
    return load_knowledge(kit / "sandbox" / "formats.local.json", first=True)


def _magic_match(head: bytes, suffix: str, local: bool, named: bool = False) -> dict | None:
    for row in MAGIC:
        if row["local"] != local or bool(row["magic"]) == named or (row["ext"] and suffix not in row["ext"]):
            continue
        if named or head[row["offset"]:row["offset"] + len(row["magic"])] == row["magic"]:
            return row
    return None


# ------------------------------------------------------------------ detection

# Il2CppDumper v6.7.46 (its last release, 2024-07) throws "Metadata file supplied is not a
# supported version" outside 16-31. Unity 6000.3 writes v39; the pinned Cpp2IL preview reads it.
IL2CPPDUMPER_MAX_METADATA = 31
# REA's metadata reader accepts exactly these versions without a dumper.
REA_IL2CPP_VERSIONS = frozenset({24, 27, 29, 31, 39})
# Unity 3.x-5.x, 2017-2023 and 6000.x revisions, e.g. 5.6.7f1, 2022.3.21f1, 6000.3.12f1.
UNITY_VERSION = re.compile(rb"(?<![0-9.])(?:[3-5]|20[0-9]{2}|[6-9][0-9]{3})\.[0-9]{1,2}\.[0-9]{1,3}[abfpx][0-9]{1,3}")


# First bytecode magic number of each CPython release line (Lib/importlib/_bootstrap_external.py).
PYC_FIRST = ((3390, "3.7"), (3400, "3.8"), (3420, "3.9"), (3430, "3.10"), (3450, "3.11"), (3500, "3.12"), (3550, "3.13"), (3600, "3.14"), (3650, "3.15"))


def il2cpp_metadata_version(head: bytes) -> int | None:
    """The version field of global-metadata.dat, or None when the magic is absent."""
    if len(head) < 8 or head[:4] != b"\xaf\x1b\xb1\xfa":
        return None
    return int.from_bytes(head[4:8], "little")


def il2cpp_tools(version: int | None, tools: list[str], promote_rea: bool = True) -> list[str]:
    """Order the metadata readers by the versions each one actually reads."""
    # Il2CppDumper v6.7.46 reads 16-31; REA reads 24, 27, 29, 31 and 39 without a
    # dumper; the pinned Cpp2IL preview reads 23-39.
    rest = [t for t in tools if t != "rea"]
    if version is not None and version > IL2CPPDUMPER_MAX_METADATA:
        rest = ["cpp2il"] + [t for t in rest if t not in ("cpp2il", "il2cppdumper")]
    if not promote_rea:
        return rest + (["rea"] if "rea" in tools else [])
    if version is None:
        return rest + ["rea"]
    return (["rea"] if version in REA_IL2CPP_VERSIONS else []) + rest


def unity_bundle_revision(head: bytes) -> str | None:
    """The engine revision a UnityFS/UnityWeb/UnityRaw header records ("0.0.0" when stripped)."""
    try:
        end = head.index(b"\x00")
        fields = head[end + 5:end + 5 + 128].split(b"\x00")
        return fields[1].decode("ascii") if len(fields) > 2 else None
    except (ValueError, UnicodeDecodeError):
        return None


def unity_notes(details: dict) -> list[str]:
    notes = []
    version = details.get("metadata_version")
    if version is not None and version > IL2CPPDUMPER_MAX_METADATA:
        notes.append("global-metadata.dat is version %d; Il2CppDumper reads 16-%d, so start with cpp2il. If no dumper reads it "
                     "and the file is not encrypted, its string table still names every type, method and field: "
                     "scan it for printable identifier strings" % (version, IL2CPPDUMPER_MAX_METADATA))
    revision = details.get("unity_revision")
    if revision is not None and not UNITY_VERSION.fullmatch(revision.encode("ascii", "replace")):
        notes.append("the bundle header's Unity version is stripped (%r); UnityPy then fails every load with UnityVersionFallbackError. "
                     "Read the real version from the game's globalgamemanagers and set UnityPy.config.FALLBACK_UNITY_VERSION before "
                     "loading; AssetRipper needs the same version" % revision)
    if details.get("unity_version"):
        notes.append("Unity %s (from globalgamemanagers): for UnityPy on stripped bundles set "
                     "UnityPy.config.FALLBACK_UNITY_VERSION = %r before loading" % (details["unity_version"], details["unity_version"]))
    return notes


def _pe_details(head: bytes, path: Path) -> tuple[str, list[str], dict]:
    """Classify a PE from its headers. Returns (format id, evidence, details)."""
    evidence, details = [], {}
    try:
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        if head[pe:pe + 4] != b"PE\x00\x00":
            return "unknown", ["MZ stub without a PE header (DOS program or damaged file)"], details
        machine, sections = struct.unpack_from("<HH", head, pe + 4)
        opt_size = struct.unpack_from("<H", head, pe + 20)[0]
        characteristics = struct.unpack_from("<H", head, pe + 22)[0]
        magic = struct.unpack_from("<H", head, pe + 24)[0]
        plus = magic == 0x20B
        details.update(bits=64 if plus else 32, machine=hex(machine), dll=bool(characteristics & 0x2000))
        evidence.append("PE%s header, machine %s" % ("32+" if plus else "32", hex(machine)))
        directory = pe + 24 + (112 if plus else 96)
        count = struct.unpack_from("<I", head, directory - 4)[0]
        clr_rva = clr_size = 0
        if count > 14 and directory + 15 * 8 <= len(head):
            clr_rva, clr_size = struct.unpack_from("<II", head, directory + 14 * 8)
        names = []
        overlay = 0
        table = pe + 24 + opt_size
        for index in range(min(sections, 96)):
            entry = table + index * 40
            if entry + 40 > len(head):
                break
            names.append(head[entry:entry + 8].rstrip(b"\x00").decode("latin-1"))
            raw_size, raw_offset = struct.unpack_from("<II", head, entry + 16)
            overlay = max(overlay, raw_offset + raw_size if raw_size else 0)
        details["sections"] = names
    except struct.error:
        return "unknown", ["PE headers are truncated"], details
    if clr_rva and clr_size:
        return "pe-dotnet", evidence + ["CLR runtime header is present"], details
    if any(name.startswith("UPX") for name in names):
        return "pe-upx", evidence + ["section names " + ", ".join(n for n in names if n.startswith("UPX"))], details
    # NSIS writes its first header at the start of the overlay: flags, 0xDEADBEEF, "NullsoftInst".
    if overlay and _read_at(path, overlay + 4, 16) == b"\xef\xbe\xad\xdeNullsoftInst":
        return "pe-nsis", evidence + ["NSIS first header at the start of the overlay"], details
    # Godot 4 embeds its pack in the executable and ends the file with the pack size and "GDPC".
    if _read_at(path, -4, 4) == b"GDPC":
        return "pe-godot", evidence + ["Godot pack footer (GDPC) at the end of the file"], details
    if _tail_contains(path, b"MEI\x0c\x0b\x0a\x0b\x0e"):
        return "pe-pyinstaller", evidence + ["PyInstaller archive cookie near the end of the file"], details
    if b"Go build ID:" in head or (".symtab" in names and b"runtime.main" in head):
        return "pe-go", evidence + ["Go build ID in the header region"], details
    if ".managed" in names and "hydrated" in names:
        return "pe-native", evidence + [".managed and hydrated sections: .NET NativeAOT, compiled to machine code (no IL to decompile)"], details
    bundle = _dotnet_host(path, overlay)
    if bundle is not None:
        managed = path.with_suffix(".dll")
        if bundle:
            return "pe-dotnet-bundle", evidence + ["single-file bundle header at 0x%x" % bundle], details
        if managed.is_file():
            details["managed_dll"] = str(managed)
            evidence.append(".NET launcher stub: the program is %s beside it" % managed.name)
    return "pe-native", evidence, details


# SHA-256 of ".net core bundle" and a newline: every .NET host carries it, with the bundle header offset in the
# eight bytes before it (zero when nothing is bundled and the program is the .dll beside it).
DOTNET_BUNDLE = hashlib.sha256(b".net core bundle\n").digest()


def _dotnet_host(path: Path, image_end: int) -> int | None:
    """The bundle offset of a .NET host executable, 0 for a plain launcher, None for anything else."""
    data = _read_at(path, 0, min(image_end, 64 << 20))
    at = data.find(DOTNET_BUNDLE)
    return int.from_bytes(data[at - 8:at], "little") if at >= 8 else None


def _tail_contains(path: Path, needle: bytes, window: int = 1 << 16) -> bool:
    try:
        size = path.stat().st_size
        with open(path, "rb") as handle:
            handle.seek(max(0, size - window))
            return needle in handle.read(window)
    except OSError:
        return False


def _read_at(path: Path, offset: int, size: int) -> bytes:
    """Bytes at a file offset (negative counts from the end); b"" when the file is shorter."""
    try:
        with open(path, "rb") as handle:
            handle.seek(offset, os.SEEK_END if offset < 0 else os.SEEK_SET)
            return handle.read(size)
    except (OSError, ValueError):
        return b""


def _zip_kind(path: Path) -> tuple[str, list[str]]:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist()[:20000])
    except (zipfile.BadZipFile, OSError, ValueError):
        return "zip", ["ZIP signature; the central directory could not be read"]
    if "extension.vsixmanifest" in names:
        return "vsix", ["ZIP holding extension.vsixmanifest"]
    if any(n.lower().endswith(".nuspec") for n in names):
        return "nupkg", ["ZIP holding a .nuspec manifest"]
    if "archive/data.pkl" in names:
        return "model-artifact", ["ZIP holding a PyTorch archive/data.pkl"]
    if "AndroidManifest.xml" in names and any(n.endswith(".dex") for n in names):
        return "apk", ["ZIP holding AndroidManifest.xml and a .dex"]
    if "META-INF/MANIFEST.MF" in names or any(n.endswith(".class") for n in names):
        return "jar", ["ZIP holding Java classes or a JAR manifest"]
    return "zip", ["ZIP signature, %d entries" % len(names)]


def identify_file(path: Path) -> dict:
    """Format of one file, from its bytes first and its name second."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(READ_HEAD)
    except OSError as exc:
        return {"id": "unknown", "evidence": ["could not be read: %s" % exc], "details": {}, "confidence": "none"}
    suffix = path.suffix.lower()
    name = path.name.lower()
    details: dict = {}
    confidence = "high"

    def answer(fmt, evidence):
        family, title, _ = FORMATS[fmt]
        return {"id": fmt, "family": family, "title": title, "evidence": evidence,
                "details": details, "confidence": confidence}

    row = _magic_match(head, suffix, local=True)
    if row:
        return answer(row["id"], ["magic from formats.local.json"])
    if head[:2] == b"MZ":
        fmt, evidence, details = _pe_details(head, path)
        return answer(fmt, evidence)
    if head[:4] == b"\x7fELF":
        details = {"bits": 64 if head[4:5] == b"\x02" else 32, "endian": "big" if head[5:6] == b"\x02" else "little"}
        return answer("elf", ["ELF magic"])
    if head[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xfe\xed\xfa\xce"):
        return answer("macho", ["Mach-O magic"])
    if head[:4] == b"\xca\xfe\xba\xbe" and len(head) >= 8:
        # A fat Mach-O and a Java class share this magic; the next field tells them apart.
        if struct.unpack_from(">I", head, 4)[0] < 40:
            return answer("macho", ["universal (fat) Mach-O header"])
        return answer("java-class", ["Java class magic"])
    if head[:4] == b"\x00asm":
        return answer("wasm", ["WebAssembly magic"])
    if head[:4] == b"dex\n":
        return answer("dex", ["DEX magic"])
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        fmt, evidence = _zip_kind(path)
        return answer(fmt, evidence)
    if head[:6] == b"7z\xbc\xaf\x27\x1c":
        return answer("7z", ["7-Zip magic"])
    if head[:4] == b"Rar!":
        return answer("rar", ["RAR magic"])
    if head[:2] == b"\x1f\x8b":
        return answer("gzip", ["gzip magic"])
    if head[:4] == b"MSCF":
        return answer("cab", ["cabinet magic"])
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return answer("ole", ["OLE compound file magic"])
    if head[0x8001:0x8006] == b"CD001":
        return answer("iso", ["ISO 9660 volume descriptor at 0x8001"])
    if head[:6] == b"\xfd7zXZ\x00":
        return answer("xz", ["xz magic"])
    if head[:3] == b"BZh" and head[3:4].isdigit():
        return answer("bzip2", ["bzip2 magic"])
    if head[:4] == b"\x28\xb5\x2f\xfd":
        return answer("zstd", ["Zstandard frame magic"])
    if head[:7] in (b"UnityFS", b"UnityWe", b"UnityRa"):
        revision = unity_bundle_revision(head)
        if revision is not None:
            details["unity_revision"] = revision
        return answer("unityfs", ["Unity bundle signature %s" % head[:8].rstrip(b"\x00").decode("latin-1")])
    if head[:4] == b"\xaf\x1b\xb1\xfa":
        version = il2cpp_metadata_version(head)
        if version is None:
            return answer("il2cpp-metadata", ["IL2CPP metadata magic, header truncated"])
        details["metadata_version"] = version
        return answer("il2cpp-metadata", ["IL2CPP metadata magic, version %d" % version])
    if head[:4] == b"GDPC":
        return answer("godot-pck", ["Godot pack magic"])
    if head[:4] == b"FORM" and (name == "data.win" or head[8:12] == b"GEN8"):
        return answer("gamemaker", ["GameMaker FORM/GEN8 chunk"])
    if head[:4] == b"\x34\x12\xaa\x55":
        major, minor = struct.unpack_from("<HH", head, 4) if len(head) >= 8 else (0, 0)
        if (major, minor) == (2, 3):
            details["vpk_version"] = "2.3"
            return answer("respawn-vpk", ["VPK directory magic, Respawn version 2.3"])
        return answer("source-vpk", ["VPK directory magic"])
    if head[:4] == b"VBSP":
        return answer("source-bsp", ["Source BSP magic"])
    if head[:4] == b"RDAR":
        return answer("red-archive", ["REDengine archive magic"])
    if head[:3] == b"PFH" and head[3:4].isdigit():
        return answer("total-war-pack", ["Total War pack magic %s" % head[:4].decode("ascii")])
    if head[:7] in (b"RPA-3.0", b"RPA-3.2", b"RPA-2.0", b"RPA-4.0"):
        return answer("renpy-rpa", ["Ren'Py archive header %s" % head[:7].decode("ascii")])
    if head[:4] == b"BKHD":
        return answer("wwise-bank", ["Wwise bank header chunk (BKHD)"])
    if head[:4] == b"AKPK":
        return answer("wwise-pack", ["Wwise file package magic (AKPK)"])
    if head[:4] in (b"RIFF", b"RIFX") and head[8:12] == b"WAVE":
        tag = struct.unpack_from("<H" if head[:4] == b"RIFF" else ">H", head, 20)[0] if len(head) >= 22 and head[12:16] == b"fmt " else None
        if tag is not None:
            details["format_tag"] = hex(tag)
        return answer("riff-audio", ["%s WAVE%s" % (head[:4].decode("ascii"), ", format tag 0xFFFF (Wwise)" if tag == 0xFFFF else "")])
    if head[:4] == b"RIFF" and head[8:12] == b"FEV ":
        return answer("fmod-bank", ["RIFF FEV (FMOD Studio bank)"])
    if head[:4] == b"FSB5":
        return answer("fmod-fsb", ["FMOD FSB5 magic"])
    if head[:3] in (b"BIK", b"KB2") and head[3:4].islower() and len(head) >= 8 and \
            int.from_bytes(head[4:8], "little") + 8 == path.stat().st_size:
        return answer("bink", ["Bink %s header, revision %s, size field matches" % (
            "2" if head[:3] == b"KB2" else "1", head[3:4].decode())])
    if head[:4] == b"DDS ":
        return answer("dds", ["DDS magic"])
    # NSP is a PFS0 partition; an XCI card image has a 0x100-byte signature before HEAD.
    if head[:4] in (b"NSO0", b"NRO0", b"PFS0") or head[0x10:0x14] == b"NRO0" or head[0x100:0x104] == b"HEAD":
        return answer("switch", ["Nintendo Switch container magic"])
    if head[:4] == b"\x1bLua" and len(head) > 4:
        details = {"lua_version": "%d.%d" % (head[4] >> 4, head[4] & 15)}
        return answer("lua-bytecode", ["Lua bytecode header"])
    if head[:3] == b"\x1bLJ" and len(head) > 3:
        details = {"luajit_dump": head[3], "luajit_version": {1: "2.0", 2: "2.1"}.get(head[3], "unknown")}
        return answer("luajit-bytecode", ["LuaJIT bytecode header, dump version %d" % head[3]])
    if head[:8] == b"ElfFile\x00":
        return answer("evtx", ["Windows Event Log file header (ElfFile)"])
    # A shell link is a 0x4C header size followed by the fixed CLSID 00021401-...
    if head[:4] == b"\x4c\x00\x00\x00" and head[4:20] == b"\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46":
        return answer("lnk", ["Shell Link header and CLSID"])
    if head[:16] == b"SQLite format 3\x00":
        return answer("sqlite", ["SQLite 3 header"])
    if head[:4] == b"GGUF":
        details = {"model_format": "gguf"}
        return answer("model-artifact", ["GGUF magic"])
    if head[:4] in (b"\xa1\xb2\xc3\xd4", b"\xd4\xc3\xb2\xa1", b"\x0a\x0d\x0d\x0a") and suffix in (".pcap", ".pcapng", ".cap"):
        return answer("pcap", ["pcap/pcapng magic"])
    if len(head) >= 9 and head[8:9] == b"{" and suffix in (".safetensors", ".st"):
        return answer("model-artifact", ["safetensors header length and JSON"])
    if head[:2] in (b"\x80\x02", b"\x80\x03", b"\x80\x04", b"\x80\x05") and suffix in (".pkl", ".pickle", ".pt", ".pth"):
        return answer("model-artifact", ["pickle protocol opcode"])
    if head[:4] in (b"TES4", b"BSA\x00", b"BTDX"):
        return answer("bethesda-plugin", ["Creation Engine %s header" % head[:4].rstrip(b"\x00").decode("latin-1")])
    if head[:4] == b"\xc1\x83\x2a\x9e":
        # Unreal 4 and 5 write a negative legacy version after the tag; Unreal 3 a small positive one.
        version = int.from_bytes(head[4:6], "little")
        if len(head) >= 8 and int.from_bytes(head[4:8], "little", signed=True) > 0:
            details["package_version"] = version
            return answer("unreal3-package", ["Unreal package tag, Unreal 3 file version %d" % version])
        return answer("unreal-asset", ["Unreal package tag"])
    row = _magic_match(head, suffix, local=False)
    if row:
        confidence = "high" if len(row["magic"]) > 2 else "medium"
        return answer(row["id"], ["%s magic at offset %d" % (FORMATS[row["id"]][1], row["offset"])])
    if head[:4] == b"-==-" or suffix == ".utoc" or suffix == ".ucas":
        return answer("unreal-iostore", ["IoStore container (%s)" % (suffix or "magic")])
    if suffix == ".pak":
        confidence = "high" if _tail_contains(path, b"\xe1\x12\x6f\x5a", 512) else "medium"
        return answer("unreal-pak", ["Unreal pak footer magic" if confidence == "high" else ".pak extension without the Unreal footer"])
    # an asar header is a pickle: uint32 4, uint32 header size, uint32, uint32 json length, then JSON
    if suffix == ".asar" or (len(head) > 20 and head[:4] == b"\x04\x00\x00\x00" and head[16:17] == b"{"):
        return answer("asar", ["asar pickle header"])
    magic = int.from_bytes(head[:2], "little")
    if suffix == ".pyc" or (head[2:4] == b"\r\n" and PYC_FIRST[0][0] <= magic < 4000):
        version = next((v for first, v in reversed(PYC_FIRST) if magic >= first), None) if head[2:4] == b"\r\n" else None
        if version:
            details["python_version"] = version
        return answer("python-bytecode", ["bytecode magic %d%s" % (magic, " (Python %s)" % version if version else "")])
    if suffix in (".assets", ".unity3d") or name in ("globalgamemanagers", "maindata", "resources.assets"):
        confidence = "medium"
        return answer("unity-assets", ["Unity data file name"])
    row = _magic_match(head, suffix, local=True, named=True) or _magic_match(head, suffix, local=False, named=True)
    if row:
        confidence = "medium"
        return answer(row["id"], ["%s file name" % suffix])
    confidence = "none"
    printable = sum(1 for byte in head[:4096] if 32 <= byte < 127 or byte in (9, 10, 13))
    details = {"first_bytes": head[:16].hex(), "text_like": bool(head) and printable / max(1, min(len(head), 4096)) > 0.9}
    return answer("unknown", ["no known signature; first bytes %s" % head[:8].hex()])


def _respawn_vpks(paths: list[str]) -> list[str]:
    """The VPK directory files whose header says Respawn version 2.3."""
    return [p for p in paths if _read_at(Path(p), 0, 8) == b"\x34\x12\xaa\x55\x02\x00\x03\x00"]


def _builtin_engine(root: Path) -> dict | None:
    """The engines recognised by their own folder layout, from the top two levels of one folder."""
    top = {}
    try:
        for item in root.iterdir():
            top[item.name.lower()] = item
    except OSError:
        return None
    evidence, targets = [], []

    def has(name):
        return name.lower() in top

    def glob(pattern, limit=12):
        return [str(p) for p in sorted(root.glob(pattern))[:limit]]

    engine = None
    details: dict = {}
    data_dirs = [p for n, p in top.items() if n.endswith("_data") and p.is_dir()]
    respawn = _respawn_vpks(glob("vpk/*_dir.vpk", 64)) if has("vpk") else []
    if has("unityplayer.dll") or data_dirs:
        il2cpp = has("gameassembly.dll")
        engine = "unity-il2cpp" if il2cpp else "unity-mono"
        evidence.append("UnityPlayer.dll or a *_Data folder")
        if il2cpp:
            evidence.append("GameAssembly.dll (IL2CPP)")
            metadata = glob("*_Data/il2cpp_data/Metadata/global-metadata.dat")
            targets += [str(top["gameassembly.dll"])] + metadata
            if metadata:
                try:
                    with open(metadata[0], "rb") as handle:
                        version = il2cpp_metadata_version(handle.read(8))
                    if version is not None:
                        details["metadata_version"] = version
                        evidence.append("global-metadata.dat version %d" % version)
                except OSError:
                    pass
        else:
            managed = sorted(glob("*_Data/Managed/Assembly-CSharp*.dll"), key=lambda p: (Path(p).name.lower() != "assembly-csharp.dll", p))
            if managed:
                evidence.append("Managed/Assembly-CSharp.dll (Mono)")
            targets += managed
    elif (has("engine") and (root / "Engine" / "Binaries").is_dir()) or glob("*/Content/Paks/*.pak", 1) or glob("*/Content/Paks/*.utoc", 1):
        engine = "unreal"
        evidence.append("Engine/Binaries or Content/Paks")
        targets += glob("*/Content/Paks/*.pak") + glob("*/Content/Paks/*.utoc") + glob("*/Binaries/Win64/*-Shipping.exe")
    elif [p for p in glob("*.pck") if _read_at(Path(p), 0, 4) == b"GDPC"]:   # Wwise and Ubisoft use .pck too
        engine = "godot"
        evidence.append("a .pck beside the executable")
        targets += glob("*.pck")
    elif has("data.win"):
        engine = "gamemaker"
        evidence.append("data.win")
        targets.append(str(top["data.win"]))
    elif respawn:
        engine = "respawn"
        evidence.append("vpk/*_dir.vpk with Respawn VPK version 2.3")
        # The game's own LZHAM-alpha decoder lives in this DLL; the triage note explains the route.
        targets += respawn[:12] + glob("bin/x64_retail/filesystem_stdio.dll", 1)
        if has("r2northstar"):
            evidence.append("R2Northstar/ (Northstar mod loader installed)")
    elif glob("*/gameinfo.txt", 1) or glob("*/gameinfo.gi", 1) or glob("*/*_dir.vpk", 1):
        engine = "source"
        evidence.append("gameinfo or *_dir.vpk")
        targets += glob("*/*_dir.vpk")
    elif (root / "resources" / "app.asar").is_file() or (root / "resources" / "app").is_dir():
        engine = "electron"
        evidence.append("resources/app.asar")
        targets += glob("resources/app.asar")
    elif has("renpy") and has("game"):
        engine = "renpy"
        evidence.append("renpy/ and game/ folders")
        targets += glob("game/*.rpa")
    elif (root / "www" / "js" / "rpg_core.js").is_file() or (root / "js" / "rmmz_core.js").is_file():
        engine = "rpgmaker"
        evidence.append("rpg_core.js or rmmz_core.js")
    elif glob("archive/pc/content/*.archive", 1):
        engine = "redengine"
        evidence.append("archive/pc/content/*.archive")
        targets += glob("archive/pc/content/*.archive", 6)
    elif glob("Data/*.esm", 1) or glob("Data/*.bsa", 1) or glob("Data/*.ba2", 1):
        engine = "bethesda"
        evidence.append("Data/*.esm, .bsa or .ba2")
    elif glob("*.jar", 1) and not glob("*.exe", 1):
        engine = "java"
        evidence.append("JAR files and no native executable")
        targets += glob("*.jar")
    if engine is None:
        return None
    return {"id": engine, "evidence": evidence, "targets": targets, "details": details}


SCAN_FILES = 120_000
SCAN_SECONDS = 12.0
REPARSE_POINT = 0x400
# Folders and executables that ship beside a game and are never the game.
SIDE_DIR = re.compile(r"(?:^|/)(?:_?_?common_?redist|_?redist\w*|__installer|support|directx|dotnet\w*|vcredist\w*|prereq\w*|"
                      r"easyanticheat(?:_eos)?|eaanticheat|battleye|anticheat\w*|crash\w*|launcher|installers?|uninstall\w*|cef\w*)(?:/|$)")
SIDE_EXE = re.compile(r"^(?:unins|setup|install|dxsetup|vc_?redist|vcredist|dotnet|ndp\d|oalinst|ue4?prereq|ueprereq|physx)|"
                      r"uninstall|crash|report|redist|launcher|bootstrap|updater|helper|webhelper|anticheat|easyanticheat|battleye|"
                      r"^be(?:service|client)|touchup|cleanup|activation|diagnos|subprocess|createdump|_be\.exe$|full_setup|start_protected")
# Lower-case path fragment -> what it means when a game folder holds it.
PROTECTIONS = [("easyanticheat", "Easy Anti-Cheat"), ("battleye", "BattlEye"), ("beservice", "BattlEye"), ("eaanticheat", "EA AntiCheat"),
               ("gameguard", "nProtect GameGuard"), ("xigncode", "XIGNCODE3"), ("x3.xem", "XIGNCODE3"), ("anticheatexpert", "Anti-Cheat Expert"),
               ("faceit", "FACEIT"), ("equ8", "EQU8"), ("ricochet", "RICOCHET"), ("vmprotectsdk", "VMProtect SDK"), ("denuvo", "Denuvo")]
MOD_LOADERS = [("bepinex/core/", "BepInEx"), ("melonloader/", "MelonLoader"), ("ue4ss.dll", "UE4SS"), ("reframework/", "REFramework"),
               ("r2northstar/", "Northstar"), ("reshade.ini", "ReShade"), ("skse64_loader.exe", "SKSE64"), ("f4se_loader.exe", "F4SE"),
               ("sfse_loader.exe", "SFSE"), ("red4ext/", "RED4ext"), ("cyber_engine_tweaks", "Cyber Engine Tweaks"),
               ("modengine", "Mod Engine"), ("me3/", "me3"), ("doorstop_config.ini", "Unity Doorstop"), ("scripthookv.dll", "Script Hook V")]
PROXY_DLLS = frozenset({"dinput8.dll", "dxgi.dll", "d3d9.dll", "d3d11.dll", "d3d12.dll", "winhttp.dll", "version.dll", "winmm.dll",
                        "xinput1_3.dll", "xinput1_4.dll", "dsound.dll", "opengl32.dll", "wininet.dll"})


class Tree:
    """One bounded breadth-first listing of a folder: shallow files are always there, links are not followed."""

    def __init__(self, root: Path, limit: int = SCAN_FILES, seconds: float = SCAN_SECONDS):
        self.root, self.files, self.truncated = root, [], None
        deadline, queue, at = time.monotonic() + seconds, [""], 0
        while at < len(queue):
            rel = queue[at]
            at += 1
            try:
                with os.scandir(os.path.join(root, rel) if rel else root) as entries:
                    for entry in entries:
                        path = rel + "/" + entry.name if rel else entry.name
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & REPARSE_POINT:
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                queue.append(path)
                            else:
                                self.files.append((path, info.st_size))
                        except OSError:
                            continue
            except OSError:
                continue
            if len(self.files) >= limit or time.monotonic() > deadline:
                self.truncated = "stopped after %d files; %d folders were not opened" % (len(self.files), len(queue) - at)
                break
        self.lower = [(path.lower(), path, size) for path, size in self.files]

    def full(self, rel: str) -> str:
        return str(self.root / rel)

    def suffix(self, ext: str) -> list[tuple[str, int]]:
        """Files with one suffix, largest first."""
        return sorted(((path, size) for low, path, size in self.lower if low.endswith(ext)), key=lambda f: (-f[1], f[0]))

    def glob(self, pattern: str) -> list[str]:
        """A relative glob over the listing; ** spans folders (including none), * stays in one."""
        regex = re.escape(pattern.lower()).replace(r"\*\*/", "(?:.*/)?").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
        match = re.compile(regex + r"\Z").match
        return [path for low, path, _size in self.lower if match(low)]


def executables_of(tree: Tree, limit: int = 8) -> list[str]:
    """Programs in the folder, the likely main one first: helpers, installers and crash tools go last."""
    title = re.sub(r"[^a-z0-9]", "", tree.root.name.lower())
    ranked = []
    for low, path, size in tree.lower:
        if low.endswith(".exe"):
            folder, _, name = low.rpartition("/")
            side = bool(SIDE_EXE.search(name)) or bool(SIDE_DIR.search(folder))
            stem = re.sub(r"[^a-z0-9]", "", name[:-4])
            shared = next((i for i, pair in enumerate(zip(stem, title, strict=False)) if pair[0] != pair[1]), min(len(stem), len(title)))
            # Named after the folder beats merely big: game.exe next to a bigger editor or dev build.
            named = shared >= 4 and shared / max(len(stem), 1)
            ranked.append((side, not name.endswith("-shipping.exe"), -round(named or 0, 1), -size, path))
    return [tree.full(row[-1]) for row in sorted(ranked)[:limit]]


def inventory_of(tree: Tree, limit: int = 14) -> list[dict]:
    """What the folder is made of: each suffix by size, with the format its largest file really has."""
    groups: dict[str, list] = {}
    for low, path, size in tree.lower:
        ext = os.path.splitext(low)[1] or "(none)"
        group = groups.setdefault(ext[:16], [0, 0, "", -1])
        group[0] += 1
        group[1] += size
        if size > group[3]:
            group[2], group[3] = path, size
    rows = []
    for ext, (count, total, sample, _size) in sorted(groups.items(), key=lambda g: -g[1][1])[:limit]:
        try:
            kind = identify_file(tree.root / sample)
        except (OSError, ValueError, LookupError, struct.error) as exc:   # one odd file never costs the folder its report
            kind = {"id": "unreadable", "details": {}, "evidence": [str(exc)]}
        text = kind["id"] == "unknown" and (kind.get("details") or {}).get("text_like")
        row = {"ext": ext, "files": count, "bytes": total, "largest": sample, "format": "text" if text else kind["id"]}
        if row["format"] == "unknown":
            row["first_bytes"] = (kind.get("details") or {}).get("first_bytes", "")
        rows.append(row)
    return rows


def _named(tree: Tree, table: list[tuple[str, str]]) -> list[str]:
    found = []
    for needle, label in table:
        if label not in found and any(needle in low for low, _path, _size in tree.lower):
            found.append(label)
    return found


def mod_loaders_of(tree: Tree, main: str | None) -> list[str]:
    found = _named(tree, MOD_LOADERS)
    if main:
        beside = {p.name.lower(): p.name for p in Path(main).parent.glob("*.dll")}
        proxies = sorted(beside[name] for name in PROXY_DLLS & set(beside))
        if proxies:
            found.append("DLL beside the main executable that Windows also ships (game file or proxy loader): " + ", ".join(proxies))
    return found


def unreal_version(executable: Path) -> str | None:
    """The engine release an Unreal executable was built from, out of its ++UE5+Release-5.4 branch string."""
    try:
        with open(executable, "rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for pattern, codec in ((rb"\+\x00\+\x00U\x00E\x00[45]\x00\+\x00R\x00e\x00l\x00e\x00a\x00s\x00e\x00-\x00[45]\x00\.\x00(?:\d\x00){1,2}", "utf-16-le"),
                                   (rb"\+\+UE[45]\+Release-[45]\.\d{1,2}", "ascii")):
                found = re.search(pattern, data)
                if found:
                    return found.group(0).decode(codec).rpartition("-")[2]
    except (OSError, ValueError):
        pass
    return None


def unity_version(root: Path) -> tuple[str, str] | None:
    """The Unity revision and the file it was read from."""
    for pattern in ("*_Data/globalgamemanagers", "*_Data/data.unity3d", "*_Data/mainData", "*_Data/resources.assets"):
        for path in sorted(root.glob(pattern))[:1]:
            found = UNITY_VERSION.search(_read_at(path, 0, READ_HEAD))
            if found:
                return found.group(0).decode("ascii"), path.name
    return None


def _nested_roots(tree: Tree) -> list[str]:
    """Folders below the top that hold an engine's own marker files, shallowest first."""
    roots = {}
    for low, path, _size in tree.lower:
        if SIDE_DIR.search(low.rpartition("/")[0]):
            continue
        parts, name = path.split("/"), low.rpartition("/")[2]
        up = 0
        if name in ("unityplayer.dll", "data.win") or name.endswith(".pck"):
            up = 1
        elif name in ("gameinfo.txt", "gameinfo.gi", "app.asar"):
            up = 2
        elif "/content/paks/" in low and name.endswith((".pak", ".utoc")):
            up = len(parts) - low.split("/").index("content") + 1
        elif low.endswith("archive/pc/content/basegame_1_engine.archive"):
            up = 4
        root = "/".join(parts[:-up]) if up else ""
        if root and len(root.split("/")) <= 4:
            roots.setdefault(root, name == "app.asar")
    # An Electron launcher inside a game folder must not outrank the game.
    return sorted(roots, key=lambda r: (roots[r], r.count("/"), r))[:16]


def _data_engine(tree: Tree, executables: list[str]) -> dict | None:
    """The first engine row of formats.json / formats.local.json this folder satisfies."""
    formats: dict[str, str] = {}
    by_ext: dict[str, list[tuple[str, int]]] = {}

    def files(ext):
        if ext not in by_ext:
            by_ext[ext] = tree.suffix(ext)
        return by_ext[ext]

    def format_of(path):
        if path not in formats:
            formats[path] = identify_file(Path(path))["id"]
        return formats[path]

    def holds(condition):
        if condition.get("main"):
            return condition["main"] if executables and format_of(executables[0]) == condition["main"] else None
        if condition.get("file"):
            hits = tree.glob(condition["file"])
            return hits[0] if hits else None
        ext = str(condition.get("ext", "")).lower()
        sample = files(ext) if ext else []
        if not condition.get("format"):
            return sample[0][0] if sample else None
        # The largest, the smallest and two between: one odd file must not decide.
        picks = {0, len(sample) // 3, 2 * len(sample) // 3, len(sample) - 1} if sample else set()
        for index in sorted(picks):
            if format_of(tree.full(sample[index][0])) == condition["format"]:
                return "%s is %s" % (sample[index][0], condition["format"])
        return None

    for row in DATA_ENGINES:
        for condition in row["any"]:
            proof = holds(condition)
            if not proof:
                continue
            targets: list[str] = []
            for wanted in row.get("targets") or ():
                if wanted == "main-exe":
                    targets += executables[:1]
                elif wanted == "runtimeconfig-dll":
                    targets += [tree.full(p[:-len(".runtimeconfig.json")] + ".dll") for p in tree.glob("*.runtimeconfig.json")
                                if (tree.root / (p[:-len(".runtimeconfig.json")] + ".dll")).is_file()]
                elif wanted.startswith(".") and "/" not in wanted:
                    targets += [tree.full(path) for path, _size in files(wanted)[:6]]
                else:
                    targets += [tree.full(path) for path in tree.glob(wanted)[:6]]
            return {"id": row["id"], "evidence": [str(proof)], "targets": targets, "details": {},
                    "confidence": "high" if condition.get("format") or condition.get("file") else "medium"}
    return None


def identify_folder(root: Path) -> dict:
    """Engine of a game or application folder: its own top levels, then nested game folders, then the
    data rows; an unrecognised folder still answers with its likely main program and an inventory."""
    try:
        with os.scandir(root) as entries:
            next(entries, None)
    except OSError as exc:
        return {"id": "unknown", "family": "folder", "title": "folder could not be listed", "evidence": [str(exc)],
                "details": {}, "confidence": "none", "targets": []}
    tree = Tree(root)
    executables = executables_of(tree)
    found = _builtin_engine(root)
    if found and found["id"] == "unreal" and not tree.suffix(".uasset") and not any(tree.suffix(e) for e in (".pak", ".utoc")):
        found = _data_engine(tree, executables) or found
    nested = _nested_roots(tree) if found is None else []
    electron = [r for r in nested if (root / r / "resources" / "app.asar").is_file()]
    for candidate in [r for r in nested if r not in electron] + [None] + electron:
        if found is not None:
            break
        if candidate is None:
            found = _data_engine(tree, executables)
            continue
        found = _builtin_engine(root / candidate)
        if found:
            found["details"]["game_root"] = str(root / candidate)
            found["evidence"].append("in the subfolder " + candidate)
    extra = {"executables": executables, "protection": _named(tree, PROTECTIONS),
             "mod_loaders": mod_loaders_of(tree, executables[0] if executables else None),
             "files": len(tree.files), "bytes": sum(size for _path, size in tree.files), "inventory": inventory_of(tree)}
    if tree.truncated:
        extra["scan"] = tree.truncated
    if found is None:
        return {"id": "unknown", "family": "folder", "title": "no engine recognised", "confidence": "none",
                "evidence": ["no engine marker in %d files; the inventory lists what is there" % len(tree.files)], "details": {},
                "targets": executables, "engine_tools": [], **extra}
    title, tools = ENGINES[found["id"]]
    details = found["details"]
    if found["id"].startswith("unity") and "unity_version" not in details:
        version = unity_version(Path(details.get("game_root", root)))
        if version:
            details["unity_version"], source = version
            if source != "globalgamemanagers":
                details["unity_version_source"] = source
    if found["id"] == "unreal" and executables:
        version = unreal_version(Path(executables[0]))
        if version:
            details["unreal_version"] = version
    if found["id"] == "unity-il2cpp":
        # A game folder is usually read for its managed API surface, which the dumpers
        # produce as DLLs; the metadata file itself promotes REA's reader instead.
        tools = il2cpp_tools(details.get("metadata_version"), tools, promote_rea=False)
    targets = list(dict.fromkeys(found["targets"] + executables))
    return {"id": found["id"], "family": "folder", "title": title, "confidence": found.get("confidence", "high"),
            "evidence": found["evidence"], "details": details, "targets": targets, "engine_tools": tools, **extra}


# ----------------------------------------------------------------- kit lookup

def find_kit(explicit: str | None = None, here: Path | None = None) -> Path | None:
    """The kit root: an explicit one, the kit this script is in, then the owner pointer."""
    if explicit:   # a kit asked for by name is that kit or none
        return Path(explicit).resolve() if (Path(explicit) / "sandbox" / "bin").is_dir() else None
    candidates = []
    # An installed copy (<kit>/sandbox/tools/triage/triage.py) or a source checkout with its own
    # sandbox serves its own kit; the shared pointer only covers a checkout that has no sandbox.
    here = (here or Path(__file__)).resolve()
    if len(here.parents) > 3 and here.parents[1].name.lower() == "tools" and here.parents[2].name.lower() == "sandbox":
        candidates.append(here.parents[3])
    candidates.append(here.parents[1])
    base = os.environ.get("LOCALAPPDATA")
    if base:
        pointer = Path(base, *POINTER)
        try:
            data = json.loads(pointer.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("kit_root"):
                candidates.append(Path(data["kit_root"]))
        except (OSError, ValueError):
            pass
    for root in candidates:
        if (root / "sandbox" / "bin").is_dir():
            return root.resolve()
    return None


def shim_path(kit: Path | None, shim: str) -> Path | None:
    if kit is None:
        return None
    for suffix in (".cmd", ".bat", ".exe", ""):
        candidate = kit / "sandbox" / "bin" / (shim + suffix)
        if candidate.is_file():
            return candidate
    return None


def kit_version(kit: Path | None) -> str | None:
    if kit is None:
        return None
    try:
        return json.loads((kit / "sandbox" / "installed.json").read_text(encoding="utf-8-sig")).get("kit_version")
    except (OSError, ValueError, AttributeError):
        return None


# -------------------------------------------------------------------- running

def _cmd_word(word: str) -> str:
    """One argument cmd.exe cannot read as syntax: quoted unless plainly safe, an inner quote doubled so
    cmd's idea of "inside quotes" never flips, backslashes before a quote doubled for the program."""
    if re.fullmatch(r"[\w.\\/:+@-]+", word):
        return word
    return '"%s"' % re.sub(r"(\\*)$", r"\1\1", re.sub(r'(\\*)"', r'\1\1""', word))


def start(shim: Path, arguments: list[str], output: int, cwd: str | None = None) -> subprocess.Popen:
    """Start one shim with its arguments exactly as given. File names are untrusted input: a .cmd goes
    through cmd.exe, where a bare & or | in a name would start another command and %NAME% would expand."""
    env = None
    if os.name == "nt" and shim.suffix.lower() in (".cmd", ".bat"):
        words = [str(shim)] + arguments
        if any(c in w for w in words for c in "\r\n\0"):
            raise OSError("an argument holds a line break, which cmd.exe cannot pass on")
        # The line travels in a variable: cmd expands %RETHIS_LINE% once and does not expand what it held.
        env = {**os.environ, "RETHIS_LINE": " ".join('"%s"' % w if i == 0 else _cmd_word(w) for i, w in enumerate(words))}
        command = '"%s" /d /v:off /s /c "%%RETHIS_LINE%%"' % os.environ.get("COMSPEC", "cmd.exe")
    else:
        command = [str(shim)] + arguments
    # A new process group/session lets a timeout end the tool cmd.exe or sh started,
    # not just the wrapper: an orphaned tool keeps the pipes open and the wait never ends.
    return subprocess.Popen(command, stdout=output, stderr=output, stdin=subprocess.DEVNULL, cwd=cwd, env=env,
                            **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                               else {"start_new_session": True}))


def launch(shim: Path, arguments: list[str], timeout: float, cwd: str | None = None) -> dict:
    """Run one shim to its end with a bounded wait."""
    started = time.monotonic()
    try:
        process = start(shim, arguments, subprocess.PIPE, cwd)
    except OSError as exc:
        return {"exit": None, "stdout": b"", "stderr": b"", "seconds": 0.0, "error": str(exc)}
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        return {"exit": process.returncode, "stdout": stdout, "stderr": stderr,
                "seconds": round(time.monotonic() - started, 2), "error": None}
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            stdout, stderr = b"", b""
        return {"exit": None, "stdout": stdout or b"", "stderr": stderr or b"",
                "seconds": round(time.monotonic() - started, 2), "error": "timed out after %gs" % timeout}


def _kill_tree(process: subprocess.Popen) -> None:
    """End a launched shim and everything it started."""
    if os.name == "nt":
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        try:
            subprocess.run([str(taskkill), "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(process.pid, 9)
        except OSError:
            pass
    if process.poll() is None:
        process.kill()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def workspace_for(kit: Path | None, target: Path, digest: str | None, explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit)
    if kit is None:
        return None
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in target.stem)[:48] or "target"
    # A folder has no content hash; its resolved path keeps two same-named folders apart.
    key = digest or hashlib.sha256(str(target).casefold().encode("utf-8")).hexdigest()
    return kit / "sandbox" / "work" / ("%s-%s" % (safe, key[:8])) / "triage"


# ---------------------------------------------------------------------- triage

def _il2cpp_parts(fmt: dict, target: Path) -> dict[str, str]:
    """The files an IL2CPP dumper asks for, from a game folder or from global-metadata.dat itself."""
    files = {Path(t).name.lower(): t for t in fmt.get("targets") or [] if Path(t).name.lower() in ("gameassembly.dll", "global-metadata.dat")}
    if fmt["id"] == "il2cpp-metadata" and len(target.parents) > 3:
        files["global-metadata.dat"] = str(target)          # <game>/<x>_Data/il2cpp_data/Metadata/global-metadata.dat
        native = target.parents[3] / "GameAssembly.dll"
        if native.is_file():
            files["gameassembly.dll"] = str(native)
    parts = {}
    if "gameassembly.dll" in files:
        parts = {"<GameAssembly.dll>": files["gameassembly.dll"], "<game-folder>": str(Path(files["gameassembly.dll"]).parent)}
    if "global-metadata.dat" in files:
        parts["<global-metadata.dat>"] = files["global-metadata.dat"]
    return parts


def _subject(name: str, fmt: dict, primary: Path | None, target: Path) -> str:
    """The file one analyzer should be given: in a folder, the first target of the kind it reads."""
    if fmt.get("family") != "folder":
        return str(target)
    wanted = INPUT_SUFFIX.get(name)
    if wanted:
        return next((t for t in fmt["targets"] if t.lower().endswith(wanted)), "<file%s>" % wanted[0])
    if primary is not None and FORMATS[(fmt.get("primary_target") or {}).get("format", "unknown")][0] != "executable" \
            and name in FORMATS["pe-native"][2]:
        return next((t for t in fmt["targets"] if t.lower().endswith((".exe", ".dll"))), str(primary))
    return str(primary if primary else target)


def _run_one(entry: dict, shim: Path, workspace: Path, timeout: float) -> None:
    """Run one offered command and keep everything it printed or wrote."""
    name, arguments = entry["shim"], entry["command"][1:]
    if name == "rea" and "--detail" not in arguments:
        arguments = arguments + ["--detail", "complete"]   # past 32 KB REA prints a summary instead
    out_dir = workspace / name
    if name in NEEDS_OUT_DIR and str(out_dir) in arguments:
        out_dir.mkdir(parents=True, exist_ok=True)
    # A tool that writes beside itself (an unpacker without an output flag) writes into the workspace.
    result = launch(shim, arguments, timeout, str(workspace))
    entry.update(ran=True, exit=result["exit"], seconds=result["seconds"], error=result["error"])
    text = result["stdout"].decode("utf-8", errors="replace")
    artifact = workspace / ("%s.%s" % (name, "json" if text.lstrip().startswith(("{", "[")) else "txt"))
    artifact.write_text(text, encoding="utf-8", newline="\n")
    entry["artifact"] = str(artifact)
    if out_dir.is_dir() and any(out_dir.iterdir()):
        entry["output_dir"] = str(out_dir)
    if result["stderr"].strip():
        log = workspace / ("%s.stderr.txt" % name)
        log.write_bytes(result["stderr"])
        entry["stderr"] = str(log)
    refused = None
    if result["exit"] and artifact.suffix == ".json":
        try:
            answer = json.loads(text)
            refused = answer.get("message") or answer.get("error") if isinstance(answer, dict) else None
        except ValueError:
            pass
    if refused:
        entry["failed"] = str(refused)[:600]
    elif result["error"] or (result["exit"] not in (0, None) and not text.strip() and "output_dir" not in entry):
        # The tool's own last line says more than its exit code.
        said = result["stderr"].decode("utf-8", errors="replace").strip().splitlines()
        entry["failed"] = result["error"] or "exit %s: %s" % (result["exit"], said[-1].strip()[:300] if said else "no output")


def triage(target: Path, kit: Path | None, run: bool = False, out: str | None = None, timeout: float | None = None,
           deep: bool = False) -> dict:
    """Identify a target, name its analyzers and commands; run=quick readers, deep=every static analyzer."""
    problems = KNOWLEDGE_PROBLEMS + load_local_knowledge(kit)
    target = target.expanduser().resolve()
    is_dir = target.is_dir()
    digest = None
    notes: list[str] = list(problems)
    if is_dir:
        fmt = identify_folder(target)
        names = list(fmt.get("engine_tools") or [])
        primary = Path(fmt["targets"][0]) if fmt.get("targets") else None
        if primary and primary.is_file():
            inner = identify_file(primary)
            fmt["primary_target"] = {"path": str(primary), "format": inner["id"], "title": inner["title"]}
            names += [n for n in FORMATS[inner["id"]][2] if n not in names]
        size = None
    else:
        fmt = identify_file(target)
        names = list(FORMATS[fmt["id"]][2])
        if fmt["id"] == "il2cpp-metadata":
            names = il2cpp_tools(fmt["details"].get("metadata_version"), names)
        primary = target
        size = target.stat().st_size
        if size > HASH_LIMIT:
            notes.append("file is larger than %d GiB; hashing it takes a while" % (HASH_LIMIT >> 30))
        digest = sha256_of(target)
    notes += unity_notes(fmt.get("details") or {})
    kinds = {fmt["id"], (fmt.get("primary_target") or {}).get("format")}
    notes += [NOTES[kind] for kind in sorted(k for k in kinds if k) if kind in NOTES]
    if "unreal3-package" in kinds:
        notes.append("Unreal 3 packages: FModel, repak and retoc read Unreal 4 and 5 only; UE Viewer (umodel) reads them and does not ship in this kit")
    if "luajit-bytecode" in kinds and (fmt.get("details") or {}).get("luajit_version") == "2.0":
        notes.append("LuaJIT 2.0 bytecode: unluac reads 2.1 only; `luajit -bl` from a matching LuaJIT 2.0 build lists it")
    if "python-bytecode" in kinds:
        notes.append("pycdc output can be incomplete from Python 3.12 on (it says so in the text), and the shipped build reads no 3.14 file at all; "
                     "REA's reader and `python -m dis` from the same Python version cover the rest")
    if "pe-pyinstaller" in kinds:
        notes.append("pyinstxtractor-ng writes <name>_extracted into the current folder; triage the .pyc files it unpacks next")
    managed = (fmt.get("details") or {}).get("managed_dll")
    if managed:
        notes.append("this executable only starts .NET: triage %s instead" % managed)
    if kinds & {"respawn-vpk", "respawn"}:
        notes.append("Respawn VPK 2.3 entries are LZHAM alpha; Source 2 Viewer and QuickBMS (LZHAM 1.0) return nothing. "
                     "Working route: call the game's own decoder in bin/x64_retail/filesystem_stdio.dll through ctypes "
                     "(locate its init/decompress thunks from the string 'decompStatus == LZHAM_DECOMP_STATUS_SUCCESS')")
    if kinds & {"renpy", "renpy-rpa"}:
        notes.append("an RPA archive is a header line (version, index offset, XOR key) plus a zlib-compressed pickle index "
                     "of (offset, length, prefix) records; unrpa or rpatool read it. Scripts ship as .rpyc (compiled) or .rpy")
    if kinds & {"wwise-pack"}:
        notes.append("AKPK packs hold .wem and .bnk entries; list them with QuickBMS and the public wwise_pck_extractor.bms "
                     "script, then decode each .wem with vgmstream")
    if kinds & {"riff-audio"} and (fmt.get("details") or {}).get("format_tag") == "0xffff":
        notes.append("format tag 0xFFFF is Wwise's own (.wem): ordinary audio players fail on it; vgmstream decodes it")
    if fmt["id"] in ("bethesda", "bethesda-plugin"):
        notes.append("Creation Engine plugins, archives and scripts belong to the game's own forge; this kit covers the native executable and DLLs")

    workspace = workspace_for(kit, target, digest, out)
    parts = _il2cpp_parts(fmt, target)
    analyzers, jobs = [], []
    for name in names:
        purpose, template, quick = ANALYZERS[name]
        if name == "rea":
            reads = (fmt.get("primary_target") or fmt).get("format", fmt["id"])
            route = REA_COMMANDS.get(reads)
            if route and route is not REA_DEFAULT:
                template = route
                purpose = "REA reader for this format: %s (read-only, no disassembler)" % route[0]
                quick = quick or reads in REA_QUICK
        shim = shim_path(kit, name)
        runner = shim_path(kit, RUNS_AS[name]) if name in RUNS_AS else shim
        subject = _subject(name, fmt, primary, target)
        fill = {"{target}": subject, "{root}": str((fmt.get("details") or {}).get("game_root") or target), **parts}
        if workspace is not None:
            fill.update({"<out-dir>": str(workspace / name), "<new-out-dir>": str(workspace.parent / "unity-export"),
                         "<project-dir>": str(workspace / name), "<project-name>": "triage"})
        arguments = []
        for part in template:
            for token, value in fill.items():
                part = part.replace(token, value)
            arguments.append(part)
        entry = {"shim": name, "purpose": purpose, "available": shim is not None,
                 "path": str(shim) if shim else None,
                 "command": [str(runner) if runner else RUNS_AS.get(name, name)] + arguments,
                 "quick": quick, "ran": False}
        wanted = (quick and (run or deep)) or (deep and name not in NOT_DEEP)
        if wanted and shim is not None and template and not any("<" in a for a in arguments) \
                and workspace is not None and (Path(subject).is_file() or "{root}" in template or "<game-folder>" in template):
            jobs.append((entry, shim, timeout or (120 if quick else 1800)))
        analyzers.append(entry)
    if jobs:
        workspace.mkdir(parents=True, exist_ok=True)
        # REA gives Ghidra 330 s to import and analyze; a large game library needs most of what we allow.
        os.environ.setdefault("REA_GHIDRA_STARTUP_TIMEOUT_MS", str(int((timeout or 1800) * 950)))
        # Quick readers first, side by side; then the decompilers, few enough at once to fit in memory.
        for quick, workers in ((True, 4), (False, 3)):
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(lambda job: _run_one(job[0], job[1], workspace, job[2]), [j for j in jobs if j[0]["quick"] == quick]))

    available = [a for a in analyzers if a["available"]]
    next_steps = []
    for entry in analyzers:
        if entry["ran"] and not entry.get("failed"):
            continue
        if entry["available"] and entry["command"][1:]:
            next_steps.append({"why": entry["purpose"], "command": entry["command"]})
    if not available and analyzers:
        notes.append("none of the tools for this format are installed in the kit; "
                     "run Install-Modkit.ps1 -Only %s" % ",".join(a["shim"] for a in analyzers[:4]))
    if kit is None:
        notes.append("no kit was found; pass --kit <root> or install the workbench")
    if fmt["id"] == "unknown":
        notes.append("unrecognised: the routes here are a starting point, not the limit. Work from the bytes (hex view, strings, the program that "
                     "reads the file), then add a row to <kit>/sandbox/formats.local.json so the next run recognises it (shape: kit/formats.json)")

    report = {
        "schema": 1,
        "tool": "re-triage %s" % VERSION,
        "kit": {"root": str(kit) if kit else None, "version": kit_version(kit)},
        "target": {"path": str(target), "kind": "folder" if is_dir else "file", "bytes": size, "sha256": digest},
        "format": fmt,
        "analyzers": analyzers,
        "next": next_steps[:8],
        "workspace": str(workspace) if workspace else None,
        "notes": notes,
        "ran": [a["shim"] for a in analyzers if a["ran"]],
        "failed": [{"shim": a["shim"], "error": a["failed"]} for a in analyzers if a.get("failed")],
        "executed_target": False,
    }
    if (run or deep) and workspace is not None:
        workspace.mkdir(parents=True, exist_ok=True)
        (workspace / "triage.json").write_text(json.dumps(report, indent=2), encoding="utf-8", newline="\n")
    return report


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # one JSON envelope on stdout, never argparse text on stderr
        raise _UsageError(message)


def _print_json(doc: dict) -> None:
    """Indented for a person at a terminal, compact for a program reading a pipe."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    tty = sys.stdout.isatty()
    print(json.dumps(doc, indent=2 if tty else None, separators=None if tty else (",", ":"), ensure_ascii=False))


def seconds(text: str) -> float:
    """A wait an argument parser accepts: a real, positive number."""
    value = float(text)
    if not 0 < value < 1e7:
        raise ValueError(text)
    return value


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="re-triage", description=__doc__.split("\n\n")[0])
    parser.add_argument("target", help="file or folder to identify")
    parser.add_argument("--run", action="store_true", help="also run the quick read-only analyzers and keep their output")
    parser.add_argument("--deep", action="store_true",
                        help="run every static analyzer that fits and keep all output (minutes; decompilers included, no GUI, nothing executes the target)")
    parser.add_argument("--out", help="folder for kept output (default: <kit>/sandbox/work/<name>-<hash>/triage)")
    parser.add_argument("--kit", help="kit root (default: the kit this script is installed in, then the owner pointer)")
    parser.add_argument("--timeout", type=seconds, help="seconds allowed per analyzer (default 120 for quick ones, 1800 for deep ones)")
    parser.add_argument("--json", action="store_true", help="accepted for the agent contract; output is always JSON")
    parser.add_argument("--version", action="version", version="re-triage schema %s" % VERSION)
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        _print_json({"schema": 1, "ok": False, "error": "re-triage: %s" % exc,
                     "fix": "pass one file or folder; flags: --run, --deep, --out, --kit, --timeout, --json",
                     "next": "re-triage --help"})
        return 2
    target = Path(args.target)
    if not target.exists():
        _print_json({"schema": 1, "ok": False, "error": "no such file or folder", "target": str(target),
                     "fix": "pass an existing file or game folder", "next": "re-triage <file-or-folder>"})
        return 3
    kit = find_kit(args.kit)
    if args.kit and kit is None:
        _print_json({"schema": 1, "ok": False, "error": "no kit at %s" % args.kit, "fix": "pass a folder that holds sandbox/bin, or leave --kit out",
                     "next": "re-triage --help"})
        return 3
    try:
        report = triage(target, kit, run=args.run, out=args.out, timeout=args.timeout, deep=args.deep)
    except Exception as exc:  # noqa: BLE001 - one JSON object, whatever a strange file does
        _print_json({"schema": 1, "ok": False, "error": "%s: %s" % (type(exc).__name__, exc), "target": str(target),
                     "fix": "identify it with another reader, for example rethis run diec -j <file>", "next": "re-triage --help"})
        return 1
    _print_json(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
