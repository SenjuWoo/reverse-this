"""Agent contract: the checks every forge CLI and its MCP bridge must pass.

Shared shape across forges; only BASE (how to start this CLI) differs. Runs under
unittest and pytest, standard library only. Also holds this forge's own agent-facing
claims: rethis plan routes REA first, listings stay under 8 KB, AGENTS.md is the one
home of the contract, and public text names no private path or other handle.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BASE = ["kit/rethis.py"]
PYTHONPATH = []
BRIDGE = ROOT / "kit" / "forge_mcp.py"
CEILING = 8 * 1024


def cli(*args: str, timeout: float = 180) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if PYTHONPATH:
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / p) for p in PYTHONPATH] + [env.get("PYTHONPATH", "")])
    return subprocess.run([sys.executable, *BASE, *args], cwd=ROOT, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


def load_rethis():
    spec = importlib.util.spec_from_file_location("rethis_under_test", ROOT / "kit" / "rethis.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AgentContract(unittest.TestCase):
    def test_version_exits_zero(self):
        r = cli("--version")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\d+\.\d+\.\d+")

    def test_capabilities_and_plan_accept_json(self):
        for args in (("capabilities", "--json"), ("plan", "make a new thing", "--json"), ("--json", "tools")):
            r = cli(*args)
            self.assertEqual(r.returncode, 0, f"{args}\n{r.stdout}\n{r.stderr}")
            json.loads(r.stdout)

    def test_unknown_command_fails_with_usage(self):
        r = cli("no-such-command-xyz")
        self.assertNotEqual(r.returncode, 0)

    def test_usage_error_is_one_envelope_on_stdout(self):
        for args, names in ((("no-such-command-xyz", "--json"), "plan"), (("plan", "--json"), "plan"),
                            (("tools", "--bogus", "--json"), "tools")):
            r = cli(*args)
            self.assertEqual((r.returncode, r.stderr), (2, ""), args)
            doc = json.loads(r.stdout)
            self.assertFalse(doc["ok"])
            for key in ("error", "fix", "next"):
                self.assertTrue(doc.get(key), (args, key))
            self.assertIn(names, doc["next"], "next must name the subcommand, not the whole listing")
            self.assertNotEqual(doc["next"], "rethis capabilities")

    def test_json_is_compact_when_piped(self):
        r = cli("capabilities")
        self.assertEqual(r.stdout.count("\n"), 1, "a pipe gets one compact line")

    def test_listings_stay_under_the_byte_ceiling(self):
        for args in (("capabilities",), ("tools",), ("tools", "--installed"), ("plan", "decompile a unity game"),
                     ("capabilities", "plan")):
            r = cli(*args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertLess(len(r.stdout.encode("utf-8")), CEILING, args)
        self.assertGreater(len(cli("tools", "--full").stdout.encode("utf-8")), CEILING,
                           "--full is the everything view; the default is the trimmed one")

    def test_doctor_summary_is_bounded_even_when_every_tool_fails(self):
        rethis = load_rethis()
        failures = [{"check": f"tool{i}", "group": "payload", "file": "x" * 200, "cause": "Get-FileHash is not recognized " * 3,
                     "fix": "powershell -File Install-Modkit.ps1 -Only tool%d -Force" % i} for i in range(97)]
        report = {"schema": 1, "ok": False, "counts": {"ok": 0, "failed": 97}, "tools": [{"id": f"tool{i}"} for i in range(97)],
                  "not_installed": ["rethis"], "failures": failures}
        fake = subprocess.CompletedProcess([], 1, stdout=json.dumps(report).encode("utf-8"), stderr=b"")
        seen = {}

        def run(command, **kwargs):
            seen["env"] = kwargs.get("env")
            seen["command"] = command
            return fake
        out = io.StringIO()
        with mock.patch.object(rethis.subprocess, "run", side_effect=run), \
                mock.patch.object(rethis.shutil, "which", side_effect=lambda n: r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" if n == "powershell" else None), \
                mock.patch.dict(os.environ, {"PSModulePath": r"C:\Program Files\PowerShell\7\Modules"}), \
                contextlib.redirect_stdout(out):
            code = rethis.main(["doctor"])
        self.assertEqual(code, 1)
        text = out.getvalue()
        self.assertLess(len(text.encode("utf-8")), 2048 + 1024 * 2, "doctor summary must stay small")
        doc = json.loads(text)
        self.assertEqual(len(doc["failures"]), rethis.DOCTOR_FAILURES)
        self.assertEqual(doc["failures_more"], 97 - rethis.DOCTOR_FAILURES)
        self.assertEqual(doc["next"], "rethis doctor --full")
        self.assertNotIn("tools", doc)
        self.assertNotIn("PSModulePath", {k for k in seen["env"]}, "Windows PowerShell must not inherit 7's module path")

    @unittest.skipUnless(BRIDGE.is_file(), "this forge ships its own MCP server")
    def test_mcp_bridge_stdio_handshake(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "x_capabilities", "arguments": {}}},
                {"jsonrpc": "2.0", "id": 4, "method": "no/such"}]
        feed = "".join(json.dumps(m) + "\n" for m in msgs)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / x) for x in PYTHONPATH] + [os.environ.get("PYTHONPATH", "")]))
        r = subprocess.run([sys.executable, str(BRIDGE)], input=feed, capture_output=True, text=True,
                           encoding="utf-8", timeout=240, cwd=ROOT, env=env)
        replies = {m["id"]: m for m in map(json.loads, r.stdout.splitlines())}
        init = replies[1]["result"]
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        self.assertRegex(init["serverInfo"]["version"], r"^\d+\.\d+\.\d+$", "the bridge must reach the CLI")
        tid = init["serverInfo"]["name"]
        names = [t["name"] for t in replies[2]["result"]["tools"]]
        for k in ("plan", "capabilities", "doctor", "run"):  # a richer server may add tools; these four are the contract
            self.assertIn(f"{tid}_{k}", names)
        self.assertIn("error", replies[3])  # wrong prefix is refused, not guessed
        self.assertEqual(replies[4]["error"]["code"], -32601)
        call = {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": f"{tid}_capabilities", "arguments": {}}}
        r = subprocess.run([sys.executable, str(BRIDGE)], input=json.dumps(call) + "\n", capture_output=True,
                           text=True, encoding="utf-8", timeout=240, cwd=ROOT, env=env)
        res = json.loads(r.stdout)["result"]
        self.assertFalse(res["isError"], res)
        self.assertTrue(res["structuredContent"]["commands"])
        call["params"] = {"name": f"{tid}_plan", "arguments": {"request": "decompile a native exe"}}
        r = subprocess.run([sys.executable, str(BRIDGE)], input=json.dumps(call) + "\n", capture_output=True,
                           text=True, encoding="utf-8", timeout=240, cwd=ROOT, env=env)
        res = json.loads(r.stdout)["result"]
        self.assertFalse(res["isError"], res)
        self.assertEqual(res["structuredContent"]["data"]["matches"][0]["id"], "rea")


class PlanRouting(unittest.TestCase):
    """rethis plan follows AGENTS.md: REA first for native code, Unity dumpers before loaders."""

    @classmethod
    def setUpClass(cls):
        cls.rethis = load_rethis()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kit = Path(self.tmp.name) / "kit"
        (self.kit / "sandbox" / "bin").mkdir(parents=True)
        tools = {"rea": {"id": "rea", "dir": "sandbox/tools/rea"},
                 "bepinex5": {"id": "bepinex5", "dir": "sandbox/tools/bepinex5"},
                 "cpp2il": {"id": "cpp2il", "dir": "sandbox/tools/cpp2il"}}
        (self.kit / "sandbox" / "installed.json").write_text(json.dumps({"kit_version": "0", "tools": tools}), encoding="utf-8")
        for shim in ("rea", "cpp2il"):
            (self.kit / "sandbox" / "bin" / (shim + ".cmd")).write_text("@echo off\r\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, request: str) -> dict:
        out = io.StringIO()  # in process: a Python start per request would take most of the suite's time
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.rethis.main(["--kit", str(self.kit), "plan", request]), 0)
        return json.loads(out.getvalue())

    def test_documented_requests_rank_the_documented_tool_first(self):
        self.assertEqual(self.plan("find the damage function in game.exe")["matches"][0]["id"], "rea")
        self.assertEqual(self.plan("decompile a native exe")["matches"][0]["id"], "rea")
        self.assertIn(self.plan("decompile a unity game")["matches"][0]["id"], ("cpp2il", "il2cppdumper"))
        self.assertEqual(self.plan("reconstruct the http api of a website")["matches"][0]["id"], "reverse-api-engineer")

    def test_a_named_dotnet_platform_ranks_ilspy_before_native_and_unity(self):
        # "assembly" alone is not Unity, and "decompile"/"exe"/"dll" do not outvote a .NET or C# marker.
        for request in ("decompile a .NET assembly", "inspect a C# dll", "decompile a dotnet assembly",
                        "decompile a managed assembly", "decompile a .NET exe"):
            doc = self.plan(request)
            self.assertEqual([m["id"] for m in doc["matches"][:2]], ["ilspycmd", "dnspyex"], request)
            self.assertEqual(doc["routes"][0]["route"], "dotnet", request)
            self.assertNotIn("unity", [r["route"] for r in doc["routes"]], request)
        self.assertEqual(self.plan("disassemble an assembly function")["matches"][0]["id"], "rea")

    def test_installed_tools_are_never_told_to_reinstall(self):
        for request in ("decompile a unity game", "load a bepinex mod in a unity game", "find the damage function in game.exe"):
            for match in self.plan(request)["matches"]:
                if match["installed"]:
                    self.assertNotIn("Install-Modkit", match["next"], (request, match))
                else:
                    self.assertIn("Install-Modkit.ps1", match["next"], (request, match))
        bepinex = [m for m in self.plan("load a bepinex mod in a unity game")["matches"] if m["id"] == "bepinex5"]
        self.assertTrue(bepinex and bepinex[0]["next"].startswith("drop-in: "), bepinex)

    def test_a_named_existing_file_is_in_the_commands(self):
        target = Path(self.tmp.name) / "game.exe"
        target.write_bytes(b"MZ")
        doc = self.plan(f"find the damage function in {target}")
        self.assertEqual(doc["start"], f'rethis triage "{target}"')
        self.assertIn("list-procedures", doc["matches"][0]["next"])
        self.assertIn(str(target), doc["matches"][0]["next"])

    def test_everyday_requests_reach_the_right_tool(self):
        """What agents really ask, one or two per route. Before 1.29.0 most of these listed tools
        that shared a word like "extract" or "in" with the request."""
        corpus = {
            "extract music from a wem bank": "vgmstream",
            "unpack the wwise audio banks of my unreal game": "vgmstream",
            "convert a dds texture to png": "directxtex",
            "read a wireshark capture of my game's traffic": "rea",
            "decompile a compiled python pyc": "pycdc",
            "unpack a pyinstaller exe": "pyinstxtractor-ng",
            "decompile a compiled lua script": "unluac",
            "export the actionscript of a scaleform swf": "ffdec",
            "unminify a webpack javascript bundle": "wakaru",
            "unpack an RE Engine pak": "ree-pak",
            "what changed between two versions of an exe diff": "ghidriff",
            "scan a folder with yara rules": "yara-x",
            "load an elden ring mod with me3": "smithbox",
            "inspect an electron app": "asar",
            "dump the code from a gamemaker data.win": "utmt-cli",
            "extract models from a unity game": "assetripper",
            "dump il2cpp and hook a method": "cpp2il",
            "hook d3d11 present and capture a frame": "renderdoc",
            "find what packer an exe uses": "die",
            "make a frida hook on a function": "frida",
            "unpack a pokemon switch rom romfs": "nstool",
            "extract assets from league of legends wad": "wadtools",
            "decompile a wasm module": "wasm-tools",
            "mod cyberpunk archive files": "wolvenkit-cli",
            "edit a save file binary format in hex": "imhex",
            "generate an AOB signature for a function": "aob-gen",
            "decompile a java jar": "jadx",
            "list what an nsis setup contains": "7zip",
            "recover a godot project from a pck": "gdre",
            "decompile a csgo bsp map": "source2viewer-cli",
            "edit elden ring params": "smithbox",
            "open a total war pack": "rpfm",
            "find the function that computes damage in a stripped x64 exe": "rea",
        }
        self.assertEqual({q: next((m["id"] for m in self.plan(q)["matches"]), None) for q in corpus}, corpus)
        # No route has these words: no look-alikes, and no claim that the kit cannot do it; the whole map instead.
        miss = self.plan("unlock the fps cap in my single player game")
        self.assertEqual(miss["matches"], [])
        self.assertIn("does not mean", miss["note"])
        self.assertEqual(set(miss["all_routes"]), {intent[0] for intent in self.rethis.INTENTS})
        self.assertLess(len(json.dumps(miss)), CEILING)
        # A lone catalog word is a guess: it comes labelled, with the map beside it.
        guess = self.plan("bypass the license check")
        self.assertIn("all_routes", guess)
        if guess["matches"]:
            self.assertIn("may be unrelated", guess["note"])
        self.assertEqual(self.plan("why does this program crash, I want to step through it")["routes"][0]["route"], "live")
        bethesda = self.plan("unpack a bethesda bsa archive")
        self.assertEqual(bethesda["matches"], [])
        self.assertIn("forge", bethesda["note"])

    def test_every_route_names_a_catalog_tool_and_a_real_shim(self):
        rethis = load_rethis()
        catalog = {t["id"]: {s["name"] for s in t.get("shims") or []}
                   for t in json.loads((ROOT / "catalog" / "tools.json").read_text(encoding="utf-8"))["tools"]}
        shims = set().union(*catalog.values())
        for name, _about, _words, tools, _markers in rethis.INTENTS:
            for entry in tools:
                tool, _, rest = entry.partition(":")
                self.assertIn(tool, catalog, name)
                if rest:
                    self.assertIn(rest.partition(":")[0], catalog[tool], entry)
        for shim in [*rethis._triage().ANALYZERS, *(u.partition(":")[0] for u in rethis.USAGE)]:
            self.assertIn(shim, shims)


FAKE_ASSETRIPPER = '''
import json, pathlib, sys, urllib.parse
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer
args = sys.argv[1:]
port, calls = int(args[args.index("--port") + 1]), pathlib.Path(__file__).with_name("calls.txt")
log = pathlib.Path(args[args.index("--log-path") + 1])
log.write_text("started")
loaded = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def answer(self, code=200):
        self.send_response(code); self.send_header("Content-Length", "0"); self.end_headers()
    def do_GET(self): self.answer()
    def do_POST(self):
        form = urllib.parse.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        path = pathlib.Path(form["path"][0])
        with calls.open("a") as f: f.write(self.path + " " + str(path) + "\\n")
        if self.path.startswith("/Load"):
            loaded.append(path)
        elif loaded and b"UnityFS" in loaded[0].read_bytes():
            path.mkdir(parents=True); (path / "mesh.glb").write_bytes(b"glTF"); (path / "tex.png").write_bytes(b"png")
        elif loaded and b"too new" in loaded[0].read_bytes():
            log.write_text("Import [Warning] : The game structure processor could not find any valid assets.")
            path.mkdir(parents=True); (path / "Game.dll").write_bytes(b"MZ")
        self.answer()
TCPServer(("127.0.0.1", port), H).serve_forever()
'''


class UnityExport(unittest.TestCase):
    """rethis unity-export drives AssetRipper's local web app: load, export, end, report."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.kit = self.dir / "kit (stub)"
        shims = self.kit / "sandbox" / "bin"
        shims.mkdir(parents=True)
        (self.kit / "sandbox" / "installed.json").write_text('{"tools": {}}', encoding="utf-8")
        server = self.dir / "server.py"
        server.write_text(FAKE_ASSETRIPPER, encoding="utf-8")
        if os.name == "nt":
            (shims / "assetripper.cmd").write_text(f'@"{sys.executable}" "{server}" %*\n', encoding="utf-8")
        else:
            shim = shims / "assetripper"
            shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{server}" "$@"\n', encoding="utf-8")
            shim.chmod(0o755)
        self.bundle = self.dir / "my game.bundle"
        self.bundle.write_bytes(b"UnityFS\0")

    def tearDown(self):
        self.tmp.cleanup()  # fails on Windows if the server outlived the command

    def export(self, source, out, *extra):
        r = cli("--kit", str(self.kit), "unity-export", str(source), str(out), "--timeout", "60", *extra)
        return r.returncode, json.loads(r.stdout)

    def test_export_loads_the_target_and_reports_what_landed(self):
        code, doc = self.export(self.bundle, self.dir / "out")
        self.assertEqual((code, doc["ok"], doc["files"], doc["by_type"]), (0, True, 2, {".glb": 1, ".png": 1}), doc)
        calls = (self.dir / "calls.txt").read_text().splitlines()
        self.assertEqual([c.split(" ")[0] for c in calls], ["/LoadFile", "/Export/PrimaryContent"])
        code, doc = self.export(self.bundle, self.dir / "project", "--project")
        self.assertIn("/Export/UnityProject", (self.dir / "calls.txt").read_text())
        self.assertNotIn("log", doc, "a clean export leaves no log folder behind")

    def test_a_filled_output_folder_is_refused_and_an_empty_result_is_a_failure(self):
        # AssetRipper clears its output folder, so a filled one must never reach it.
        keep = self.dir / "mine" / "notes.txt"
        keep.parent.mkdir()
        keep.write_text("keep", encoding="utf-8")
        code, doc = self.export(self.bundle, keep.parent)
        self.assertEqual((code, keep.read_text(encoding="utf-8")), (1, "keep"))
        self.assertIn("not empty", doc["error"])
        other = self.dir / "other.bin"
        other.write_bytes(b"nothing")
        code, doc = self.export(other, self.dir / "none")
        self.assertEqual((code, doc["ok"], doc["files"]), (1, False, 0))
        self.assertEqual(Path(doc["log"]).read_text(), "started")
        shutil.rmtree(Path(doc["log"]).parent)

    def test_a_project_with_only_the_games_own_dlls_is_a_failure(self):
        newer = self.dir / "newer.bin"
        newer.write_bytes(b"too new")
        code, doc = self.export(newer, self.dir / "dlls", "--project")
        self.assertEqual((code, doc["ok"], doc["by_type"]), (1, False, {".dll": 1}), doc)
        self.assertIn("UnityPy", doc["fix"])
        shutil.rmtree(Path(doc["log"]).parent)


class RunOutput(unittest.TestCase):
    """rethis run never loses output: what does not fit the reply is in a file it names."""

    def setUp(self):
        self.rethis = load_rethis()
        self.tmp = tempfile.TemporaryDirectory()
        self.kit = Path(self.tmp.name) / "kit"
        (self.kit / "sandbox" / "bin").mkdir(parents=True)
        (self.kit / "stub.py").write_text(
            "import json, os, sys\n"
            "if sys.argv[1] == 'json': print(json.dumps({'rows': list(range(5000)), 'name': 'x'}))\n"
            "elif sys.argv[1] == 'cwd': print(os.getcwd())\n"
            "else: print('first ' + 'y' * 5000 + ' last'); sys.stderr.write('e' * 5000)\n", encoding="utf-8")
        shim = self.kit / "sandbox" / "bin" / ("probe.cmd" if os.name == "nt" else "probe")
        if os.name == "nt":
            shim.write_bytes(f'@"{sys.executable}" "%~dp0..\\..\\stub.py" %*\r\n'.encode())
        else:
            shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.kit / "stub.py"}" "$@"\n', encoding="utf-8")
            shim.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def run_shim(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.rethis.main(["--kit", str(self.kit), "run", *args])
        return json.loads(out.getvalue())

    def test_long_text_keeps_its_end_in_the_reply_and_all_of_it_on_disk(self):
        doc = self.run_shim("--max-chars", "100", "probe", "text")
        self.assertTrue(doc["stdout"].rstrip().endswith("last"))
        self.assertLessEqual(len(doc["stdout"]), 100)
        self.assertTrue(Path(doc["stdout_file"]).read_text(encoding="utf-8").startswith("first "))
        self.assertEqual(len(Path(doc["stderr_file"]).read_text(encoding="utf-8")), 5000)

    def test_long_json_answers_with_its_shape_and_a_file(self):
        doc = self.run_shim("--max-chars", "100", "probe", "json")
        self.assertEqual(doc["data_shape"], {"rows": "list", "name": "str"})
        self.assertEqual(len(json.loads(Path(doc["stdout_file"]).read_text(encoding="utf-8"))["rows"]), 5000)
        self.assertEqual(len(self.run_shim("--max-chars", "0", "probe", "json")["data"]["rows"]), 5000)

    def test_a_tool_can_be_run_in_a_chosen_folder(self):
        self.assertEqual(Path(self.run_shim("--cwd", self.tmp.name, "probe", "cwd")["stdout"].strip()).resolve(), Path(self.tmp.name).resolve())
        self.assertFalse(self.run_shim("--cwd", str(self.kit / "nope"), "probe", "cwd")["ok"])


class AgentDocs(unittest.TestCase):
    """AGENTS.md is the one home of the agent contract, and it stays true."""

    def test_the_mcp_bridge_is_installed_beside_rethis_with_its_own_shim(self):
        # The bridge starts rethis.py from its own folder, so the installer must put both in one tool folder.
        catalog = json.loads((ROOT / "catalog" / "tools.json").read_text(encoding="utf-8"))
        entry = next(t for t in catalog["tools"] if t["id"] == "rethis")
        self.assertIn("kit/forge_mcp.py", entry.get("extra_scripts", []))
        self.assertEqual({s["name"]: s["exe_glob"] for s in entry["shims"]},
                         {"rethis": "rethis.py", "forge-mcp": "forge_mcp.py"})
        self.assertIn('"argv": ["rethis.py"]', BRIDGE.read_text(encoding="utf-8"))

    def test_claude_md_is_only_the_pointer(self):
        self.assertEqual((ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")

    def test_agents_md_is_small_and_holds_the_contract_once(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLess(len(text.encode("utf-8")), 8800)
        self.assertNotIn("``", text, "nested backticks render as broken markup")
        for claim in ("rethis.cmd", "forge-mcp.cmd", "plan", "triage", "doctor", "--json", "capabilities", "forge_mcp.py", "docs/RELEASE.md"):
            self.assertIn(claim, text)
        for path in re.findall(r"`((?:docs|kit|scripts|tests|encyclopedia)/[\w./-]+\.(?:md|py|ps1|json))`", text):
            self.assertTrue((ROOT / path).is_file(), path)

    def test_every_file_the_shipped_guides_name_is_in_the_release_archive(self):
        # The release ZIP is what a user runs; a guide that names a file the builder leaves out
        # sends an agent to nothing. Source-only files are fine on a line that says so.
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import build_release as builder
        finally:
            sys.path.pop(0)
        product = builder.PRODUCT_FILES | builder.ENCYCLOPEDIA_REQUIRED

        def shipped(name):
            # Mirrors build_release.build: listed files plus whole folders, minus changelogs and agent plans.
            stem = Path(name).stem.casefold()
            if "changelog" in stem or name.startswith("docs/superpowers/"):
                return False
            return name in product or name.startswith(("catalog/", "docs/", "encyclopedia/", "skills/"))

        # docs/RELEASE.md is a maintainer page that ships; its opening paragraph says it runs from a checkout.
        source_only = {"docs/RELEASE.md"}
        # A record the target project keeps, named as a convention, not a kit file.
        target_records = {"WORKSPACE_OWNERSHIP.md"}
        guides = ["AGENTS.md", "README.md", "kit/README.md", "docs/RELEASE.md"]
        guides += [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "skills").glob("*/SKILL.md"))]
        token = re.compile(r"(?<![\w/.:-])((?:[\w-]+/)*[\w.-]+\.(?:md|py|ps1|cmd|json|txt))(?!\w)")
        missing = []
        for guide in guides:
            self.assertTrue(shipped(guide), guide)
            text = (ROOT / guide).read_text(encoding="utf-8")
            if guide in source_only:
                self.assertIn("source checkout", text.split("\n\n", 2)[1], guide)
                continue
            for line in text.splitlines():
                if "source checkout" in line:
                    continue
                for name in token.findall(line):
                    name = name.removeprefix("./")
                    # Runtime state under sandbox/ is written by the installer; only real repo files count.
                    if name.startswith("sandbox/") or name in target_records or not (ROOT / name).is_file():
                        continue
                    if not shipped(name):
                        missing.append(f"{guide}: {name}")
        self.assertEqual(missing, [])
        self.assertFalse(shipped("CHANGELOG.md"))

    def test_plan_md_holds_open_rows_only(self):
        text = (ROOT / "PLAN.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| ID") and "---" not in line]
        self.assertTrue(rows)
        for row in rows:
            self.assertNotRegex(row.lower(), r"\|\s*done\s*\|", row)
        self.assertFalse((ROOT / "ROADMAP.md").exists())

    def test_public_text_names_only_the_owner_handle(self):
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
        # Generic shapes: a real profile folder (placeholders like <user> or %USERPROFILE% are fine),
        # a Linux home, and this machine's own user name and checkout location, read at run time so
        # the test itself never spells them.
        patterns = [re.compile(r"(?i)[A-Z]:\\Users\\(?![<%{$]|Public\\|Default\\|you\\|name\\|user\\|u\\|runneradmin\\)[A-Za-z0-9_.-]+\\"),
                    re.compile(r"/home/(?!user/|runner/|you/)[a-z0-9_-]+/"),
                    re.compile(r"(?i)github\.com/(?!SenjuWoo\b|other\b|example\b|owner\b)[A-Za-z0-9-]+/(?:reverse-this|ultimate-ai-starter-bundle)\b")]
        for private in {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), str(ROOT.parent.parent)}:
            if len(private) >= (12 if os.sep in private else 4) and private.lower() not in ("runner", "runneradmin", "user", "root"):
                patterns.append(re.compile(r"(?i)(?<![A-Za-z0-9])" + re.escape(private) + r"(?![A-Za-z0-9])"))
        problems = []
        for name in filter(None, tracked):
            path = ROOT / name
            if path.suffix.lower() in (".png", ".zip", ".jpg", ".ico") or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for pattern in patterns:
                match = pattern.search(text)
                if match:
                    problems.append(f"{name}: {match.group(0)}")
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
