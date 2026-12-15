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
        r = cli("--kit", str(self.kit), "plan", request)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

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
        rea = self.plan("decompile a native exe")["matches"][0]
        self.assertEqual(rea["next"], "rethis run rea --help")

    def test_a_named_existing_file_starts_with_triage(self):
        target = Path(self.tmp.name) / "game.exe"
        target.write_bytes(b"MZ")
        self.assertEqual(self.plan(f"find the damage function in {target}")["start"], f'rethis triage "{target}"')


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
        self.assertLess(len(text.encode("utf-8")), 9000)
        self.assertEqual(text.count("## Target project ownership"), 1)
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
