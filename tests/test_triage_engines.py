"""Triage on whole games: engines known by magic, nested roots, evidence for the unknown, deep runs.

The layouts copy what real installs look like; every file is built here.
"""
import contextlib
import io
import json
import os
import struct
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_triage as base
import triage

pe_bytes = base.pe_bytes


class Case(base.Fixture):
    def tree(self, files, name="Some Game"):
        root = self.dir / name
        for path, data in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return root


class GameFolders(Case):
    def test_engines_known_by_the_bytes_of_their_archives(self):
        cases = {
            "re-engine": ({"re_chunk_000.pak": b"KPKA" + bytes(32)}, "ree-pak"),
            "rage": ({"x64a.rpf": b"7FPR" + bytes(32)}, None),
            "frostbite": ({"Data/Win32/a.toc": bytes.fromhex("00d1ce01") + bytes(32)}, None),
            "dragon-engine": ({"runtime/media/a.par": b"PARC" + bytes(32)}, "quickbms"),
            "unreal3": ({"Engine/Core.upk": bytes.fromhex("c1832a9e60032000") + bytes(16)}, None),
            "rpgmaker-rgss": ({"Game.rgss3a": b"RGSSAD\x00\x03" + bytes(16)}, None),
            "fromsoftware": ({"Game/regulation.bin": bytes(16), "Game/Data0.bdt": bytes(16)}, None),
            "casc": ({"data/data.000.001": b"BLTE" + bytes(16)}, None),
        }
        for engine, (files, tool) in cases.items():
            with self.subTest(engine=engine):
                result = triage.identify_folder(self.tree({**files, "Game.exe": pe_bytes()}, engine))
                self.assertEqual(result["id"], engine)
                if tool:
                    self.assertIn(tool, result["engine_tools"])

    def test_the_same_suffix_with_other_bytes_is_not_that_engine(self):
        root = self.tree({"data.pak": b"PK\x05\x06" + bytes(18), "SoundPackages/a.pck": b"\xc0\x4e" + bytes(30), "Game.exe": pe_bytes()})
        self.assertEqual(triage.identify_folder(root)["id"], "unknown")

    def test_a_game_one_folder_down_is_found_and_its_root_named(self):
        root = self.tree({
            "Start.exe": pe_bytes(), "client/UnityPlayer.dll": pe_bytes(),
            "client/Game_Data/Managed/Assembly-CSharp.dll": pe_bytes(clr=True),
            "client/Game_Data/Managed/Assembly-CSharp-firstpass.dll": pe_bytes(clr=True),
            "client/Game_Data/data.unity3d": b"UnityFS\x00\x00\x00\x00\x085.x.x\x002022.3.6f1\x00" + bytes(64),
            "launcher/resources/app.asar": bytes(16)})
        result = triage.identify_folder(root)
        self.assertEqual(result["id"], "unity-mono")
        self.assertEqual(Path(result["details"]["game_root"]).name, "client")
        self.assertEqual((result["details"]["unity_version"], result["details"]["unity_version_source"]), ("2022.3.6f1", "data.unity3d"))
        self.assertEqual(Path(result["targets"][0]).name, "Assembly-CSharp.dll", "the game's code, not its firstpass library")
        report = triage.triage(root, self.kit(["rethis", "assetripper"]))
        ripper = next(a for a in report["analyzers"] if a["shim"] == "assetripper")
        self.assertEqual(Path(ripper["command"][2]).name, "client", "AssetRipper takes the game folder, not one DLL")

    def test_the_main_program_outranks_installers_crash_tools_and_editors(self):
        big = pe_bytes(tail=bytes(5000))
        root = self.tree({"_CommonRedist/vcredist/vc_redist.x64.exe": big, "CrashReport.exe": big, "unins000.exe": big,
                          "LevelEditor.exe": big, "bin/SomeGame.exe": pe_bytes()})
        self.assertEqual([Path(p).name for p in triage.identify_folder(root)["executables"][:2]], ["SomeGame.exe", "LevelEditor.exe"])

    def test_an_unknown_folder_answers_with_evidence(self):
        root = self.tree({
            "game.exe": pe_bytes(), "data/a.zzz": b"QQQQ" + bytes(4096), "data/b.zzz": b"QQQQ", "readme.txt": b"hello there\n" * 20,
            "BattlEye/BEService.exe": pe_bytes(), "BepInEx/core/BepInEx.dll": pe_bytes(clr=True)})
        result = triage.identify_folder(root)
        rows = {r["ext"]: r for r in result["inventory"]}
        self.assertEqual((rows[".zzz"]["files"], rows[".zzz"]["largest"], rows[".zzz"]["format"]), (2, "data/a.zzz", "unknown"))
        self.assertTrue(rows[".zzz"]["first_bytes"].startswith("51515151"))
        self.assertEqual(rows[".txt"]["format"], "text")
        self.assertEqual((result["protection"], result["mod_loaders"]), (["BattlEye"], ["BepInEx"]))
        self.assertTrue(any("formats.local.json" in n for n in triage.triage(root, self.kit())["notes"]))

    def test_the_scan_is_bounded_and_says_when_it_stopped(self):
        root = self.tree({"d%d/f.bin" % i: b"x" for i in range(30)})
        tree = triage.Tree(root, limit=10)
        self.assertLess(len(tree.files), 30)
        self.assertIn("not opened", tree.truncated)
        self.assertIsNone(triage.Tree(root).truncated)

    def test_unreal_names_the_engine_release_and_each_tool_gets_its_own_file(self):
        branch = "++UE5+Release-5.4".encode("utf-16-le")
        root = self.tree({"Game/Content/Paks/a.pak": bytes(16), "Game/Content/Paks/a.utoc": b"-==--==--==--==-" + bytes(16),
                          "Game/Binaries/Win64/Game-Win64-Shipping.exe": pe_bytes(tail=branch)})
        report = triage.triage(root, self.kit())
        self.assertEqual(report["format"]["details"]["unreal_version"], "5.4")
        commands = {a["shim"]: a["command"] for a in report["analyzers"]}
        self.assertTrue(commands["repak"][-1].endswith("a.pak"))
        self.assertTrue(commands["retoc"][-1].endswith("a.utoc"))

    def test_il2cpp_commands_come_with_the_real_paths(self):
        root = self.tree({"Game.exe": pe_bytes(), "UnityPlayer.dll": pe_bytes(), "GameAssembly.dll": pe_bytes(),
                          "Game_Data/il2cpp_data/Metadata/global-metadata.dat": base.UnityVersions.metadata(29)})
        kit = self.kit()
        for target in (root, root / "Game_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat"):
            report = triage.triage(target, kit)
            for shim in ("il2cppdumper", "cpp2il"):
                with self.subTest(target=target.name, shim=shim):
                    command = next(a["command"] for a in report["analyzers"] if a["shim"] == shim)
                    self.assertFalse([p for p in command if "<" in p], "an agent should not have to fill in what triage knows")


class DotNetAndLua(Case):
    def host(self, name, offset):
        image = bytearray(pe_bytes())
        struct.pack_into("<II", image, 0x98 + 240 + 16, 0x200, 0x400)
        return self.write(name, bytes(image) + offset.to_bytes(8, "little") + triage.DOTNET_BUNDLE + bytes(0x200 - 40))

    def test_a_dotnet_host_is_told_from_native_code(self):
        self.assertEqual(triage.DOTNET_BUNDLE.hex()[:16], "8b1202b96a612038")
        self.assertEqual(triage.identify_file(self.host("single.exe", 0x5000))["id"], "pe-dotnet-bundle")
        stub = self.host("App.exe", 0)
        self.write("App.dll", pe_bytes(clr=True))
        report = triage.triage(stub, None)
        self.assertEqual(Path(report["format"]["details"]["managed_dll"]).name, "App.dll")
        self.assertTrue(any("only starts .NET" in n for n in report["notes"]))

    def test_a_managed_primary_target_gets_the_managed_reader(self):
        root = self.tree({"UnityPlayer.dll": pe_bytes(), "G_Data/Managed/Assembly-CSharp.dll": pe_bytes(clr=True)})
        rea = next(a for a in triage.triage(root, None)["analyzers"] if a["shim"] == "rea")
        self.assertEqual(rea["command"][1], "inventory-managed-features")

    def test_python_bytecode_names_its_python(self):
        for magic, version in ((3413, "3.8"), (3531, "3.12"), (3571, "3.13"), (3627, "3.14")):
            found = triage.identify_file(self.write("m%d.bin" % magic, magic.to_bytes(2, "little") + b"\r\n" + bytes(16)))
            self.assertEqual((found["id"], found["details"]["python_version"]), ("python-bytecode", version))

    def test_luajit_and_unreal3_versions(self):
        old = triage.triage(self.write("a.lua", b"\x1bLJ\x01" + bytes(16)), None)
        self.assertEqual(old["format"]["id"], "luajit-bytecode")
        self.assertTrue(any("2.1 only" in n for n in old["notes"]))
        new = triage.triage(self.write("b.lua", b"\x1bLJ\x02" + bytes(16)), None)
        self.assertFalse(any("2.1 only" in n for n in new["notes"]))
        ue4 = b"\xc1\x83\x2a\x9e" + (-7).to_bytes(4, "little", signed=True) + bytes(16)
        self.assertEqual(triage.identify_file(self.write("a.uasset", ue4))["id"], "unreal-asset")
        self.assertEqual(triage.identify_file(self.write("a.upk", bytes.fromhex("c1832a9e60032000") + bytes(16)))["id"], "unreal3-package")


class Knowledge(Case):
    """Formats are data, and a kit's own rows extend them without an edit to the code."""

    def setUp(self):
        super().setUp()
        self.saved = (list(triage.MAGIC), list(triage.DATA_ENGINES), dict(triage.FORMATS), dict(triage.ENGINES), dict(triage.NOTES))

    def tearDown(self):
        magic, engines, formats, names, notes = self.saved
        triage.MAGIC[:], triage.DATA_ENGINES[:] = magic, engines
        for live, kept in ((triage.FORMATS, formats), (triage.ENGINES, names), (triage.NOTES, notes)):
            live.clear()
            live.update(kept)
        super().tearDown()

    def test_the_shipped_file_loads_clean(self):
        self.assertEqual(triage.KNOWLEDGE_PROBLEMS, [])
        doc = json.loads((base.KIT / "formats.json").read_text(encoding="utf-8"))
        for row in doc["engines"]:
            for condition in row["any"]:
                for key in ("format", "main"):
                    if key in condition:
                        self.assertIn(condition[key], triage.FORMATS, "%s names a format nobody defines" % row["id"])

    def test_local_rows_win_and_bad_rows_are_reported_not_fatal(self):
        kit = self.kit()
        (kit / "sandbox" / "formats.local.json").write_text(json.dumps({
            "formats": [{"id": "my-pack", "title": "My pack", "magic": "KPKA", "tools": ["quickbms", "no-such-tool"], "note": "learned here"},
                        {"title": "no id"}],
            "engines": [{"id": "my-engine", "title": "Mine", "any": [{"ext": ".pak", "format": "my-pack"}], "targets": [".pak"], "tools": []}],
        }), encoding="utf-8")
        report = triage.triage(self.tree({"a.pak": b"KPKA" + bytes(16)}), kit)
        self.assertEqual((report["format"]["id"], report["format"]["primary_target"]["format"]), ("my-engine", "my-pack"))
        self.assertIn("quickbms", [a["shim"] for a in report["analyzers"]])
        self.assertIn("learned here", report["notes"])
        self.assertTrue(any("no-such-tool" in n for n in report["notes"]))
        self.assertTrue(any("skipped" in n for n in report["notes"]))

    def test_a_broken_local_file_does_not_stop_triage(self):
        kit = self.kit()
        (kit / "sandbox" / "formats.local.json").write_text("{not json", encoding="utf-8")
        report = triage.triage(self.write("a.exe", pe_bytes()), kit)
        self.assertEqual(report["format"]["id"], "pe-native")
        self.assertTrue(any("could not be read" in n for n in report["notes"]))


class Deep(Case):
    def test_deep_runs_every_static_analyzer_and_never_a_gui_or_attacher(self):
        target = self.write("a (1).exe", pe_bytes())
        kit = self.kit(["pe-recon", "capa", "floss", "rea", "x64dbg", "yr", "ghidriff", "analyzeHeadless"])
        report = triage.triage(target, kit, deep=True, timeout=60)
        self.assertEqual(sorted(report["ran"]), ["capa", "floss", "pe-recon", "rea"],
                         "a GUI, or a command with a blank to fill in, is offered and not run")
        rea = json.loads((Path(report["workspace"]) / "rea.json").read_text(encoding="utf-8"))
        self.assertEqual(rea["args"][-2:], ["--detail", "complete"], "kept output is the whole record, not a summary")
        self.assertTrue((Path(report["workspace"]) / "triage.json").is_file())
        self.assertFalse(report["failed"])

    def run_one(self, name, arguments, result):
        workspace = self.dir / "work"
        workspace.mkdir(exist_ok=True)
        entry, seen = {"shim": name, "command": [name] + [a.replace("OUT", str(workspace / name)) for a in arguments]}, {}

        def launch(_shim, _arguments, _timeout, _cwd=None):
            seen["out_dir"] = (workspace / name).is_dir()
            return {"exit": 1, "seconds": 0.1, "error": None, "stdout": b"", "stderr": b"", **result}
        with mock.patch.object(triage, "launch", launch):
            triage._run_one(entry, Path(name), workspace, 5)
        return entry, seen

    def test_il2cppdumper_gets_its_output_folder_before_it_starts(self):
        # Into a missing folder it writes beside its own program instead.
        self.assertTrue(self.run_one("il2cppdumper", ["a.dll", "b.dat", "OUT"], {"exit": 0})[1]["out_dir"])

    def test_a_failure_carries_the_tools_own_words(self):
        self.assertEqual(self.run_one("unluac", ["x"], {"stderr": b"noise\nerror: unsupported version 1\n"})[0]["failed"],
                         "exit 1: error: unsupported version 1")
        self.assertEqual(self.run_one("rea", ["x"], {"stdout": b'{"error": "Analysis failed", "message": "Ghidra did not finish"}'})[0]["failed"],
                         "Ghidra did not finish")

    @unittest.skipUnless(os.name == "nt", "cmd.exe is the shell in question")
    def test_a_file_name_is_data_and_never_a_command(self):
        folder = self.dir / "kit bin & (1)"
        folder.mkdir()
        (folder / "echo.py").write_text("import json, sys; print(json.dumps(sys.argv[1:]))", encoding="utf-8")
        shim = folder / "echo.cmd"
        shim.write_bytes(('@echo off\r\nsetlocal DisableDelayedExpansion\r\n"%s" "%%~dp0echo.py" %%*\r\nexit /b %%errorlevel%%\r\n' % sys.executable).encode())
        hostile = ["y&mkdir,PWNED&.exe", "a|b", "Tom&Jerry(1)!.exe", "%PATH%", "%%PATH%%", "^x^&y", "a>b<c", "C:\\dir with space\\", "C:\\nospace&\\",
                   '{"a & b": "c|d"}', 'say "hi" & echo "x', 'back\\\\"slash', "", "plain", "--x=1;2,3", "\u65e5\u672c & \u8a9e", "*.txt?"]
        done = triage.launch(shim, hostile, 60, str(self.dir))
        self.assertEqual(json.loads(done["stdout"]), hostile, done["stderr"])
        self.assertEqual([p.name for p in self.dir.iterdir()], [folder.name], "an argument ran as a command")
        self.assertIn("line break", triage.launch(shim, ["a\r\ndir"], 60)["error"])

    def test_broken_local_rows_are_reported_and_never_fatal(self):
        rows = {"formats": [{"id": ["a"], "title": "z", "magic": "ZZTOP"}, {"id": "neg", "title": "z", "magic": "Z", "offset": -1},
                            {"id": "one-ext", "title": "One", "ext": ".zzq", "magic": "QQ"}],
                "engines": [{"id": "e", "title": "E", "any": "x"}, {"id": "e", "title": "E", "any": ["x"]},
                            {"id": "e", "title": "E", "any": [{"file": 5}]}, {"id": "e", "title": "E", "any": [{"file": "*"}], "targets": [5]}]}
        kit = self.kit()
        (kit / "sandbox" / "formats.local.json").write_text(json.dumps(rows), encoding="utf-8")
        problems = triage.load_local_knowledge(kit)
        self.assertEqual(len(problems), 6, problems)
        triage.identify_folder(self.tree({"a.exe": pe_bytes()}))
        self.assertEqual(triage.identify_file(self.write("a.zzq", b"QQ" + bytes(9)))["id"], "one-ext", "one string counts as a list of one")
        for text in ("[]", '"x"', '{"formats": {}}'):
            other = self.dir / "other.json"
            other.write_text(text, encoding="utf-8")
            self.assertEqual(len(triage.load_knowledge(other)), 1, text)

    def test_a_truncated_file_never_costs_the_folder_its_report(self):
        self.assertTrue(triage.identify_file(self.write("a.luac", b"\x1bLua"))["id"])
        root = self.tree({"a.luac": b"\x1bLua", "game.exe": pe_bytes()})
        with mock.patch.object(triage, "identify_file", side_effect=IndexError("index out of range")):
            self.assertEqual({r["format"] for r in triage.inventory_of(triage.Tree(root))}, {"unreadable"})
        self.assertTrue(triage.identify_folder(root)["evidence"])

    def test_bad_flags_answer_in_json(self):
        target = str(self.write("a.bin", bytes(9)))
        for argv, code in (([target, "--timeout", "nan"], 2), ([target, "--timeout", "0"], 2), ([target, "--kit", str(self.dir / "nope")], 3)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(triage.main(argv), code)
            self.assertFalse(json.loads(out.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
