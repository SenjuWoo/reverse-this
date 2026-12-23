"""Target triage: format detection from bytes, tool routing, and the --run boundary.

Fixtures are built here. The fake kit has stub shims, so the launch path is real
(cmd.exe on Windows) while no analysis tool has to be installed. The folder names
carry a space, '!', parentheses and a non-ASCII letter.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "kit"
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import triage
from test_pe_recon import make_pe

AWKWARD = "!targets (x) é"


def pe_bytes(clr=False, sections=(b".text",), tail=b""):
    """A PE32+ image that is just large enough to be classified."""
    data = bytearray(0x400)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\x00\x00"
    struct.pack_into("<HH", data, 0x84, 0x8664, len(sections))
    struct.pack_into("<H", data, 0x94, 240)           # optional header size
    struct.pack_into("<H", data, 0x96, 0x22)          # characteristics
    struct.pack_into("<H", data, 0x98, 0x20B)         # PE32+
    struct.pack_into("<I", data, 0x98 + 108, 16)      # number of data directories
    if clr:
        struct.pack_into("<II", data, 0x98 + 112 + 14 * 8, 0x2000, 72)
    table = 0x98 + 240
    for index, name in enumerate(sections):
        data[table + index * 40: table + index * 40 + len(name)] = name
    return bytes(data) + tail


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name).resolve() / AWKWARD
        self.dir.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, data):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def kit(self, shims=()):
        """A kit root holding stub shims that print their arguments as JSON."""
        root = self.dir / "kit (stub)"
        (root / "sandbox" / "bin").mkdir(parents=True)
        (root / "sandbox" / "installed.json").write_text(json.dumps({"kit_version": "9.9.9"}), encoding="utf-8")
        stub = root / "stub.py"
        stub.write_text(
            "import json, os, sys, time\n"
            "name = os.environ.get('STUB_NAME', '')\n"
            "if name == 'diec': sys.stderr.write('boom'); sys.exit(4)\n"
            "if name == 'hang': print('started', flush=True); time.sleep(60)\n"
            "print(json.dumps({'stub': name, 'args': sys.argv[1:], 'exists': os.path.isfile(sys.argv[-1])}))\n",
            encoding="utf-8")
        for name in shims:
            if os.name == "nt":
                # The stub is addressed through %~dp0, as the kit's own shims are, so no
                # path is written into the batch file in the console code page.
                (root / "sandbox" / "bin" / (name + ".cmd")).write_bytes(
                    ('@echo off\r\nsetlocal DisableDelayedExpansion\r\nset "STUB_NAME=%s"\r\n"%s" "%%~dp0..\\..\\stub.py" %%*\r\nexit /b %%errorlevel%%\r\n'
                     % (name, sys.executable)).encode("ascii"))
            else:
                path = root / "sandbox" / "bin" / name
                path.write_text('#!/bin/sh\nSTUB_NAME=%s exec "%s" "%s" "$@"\n' % (name, sys.executable, stub), encoding="utf-8")
                path.chmod(0o755)
        return root


class FileFormats(Fixture):
    def identify(self, name, data):
        return triage.identify_file(self.write(name, data))

    def test_native_dotnet_packed_and_bundled_pe(self):
        self.assertEqual(self.identify("a.exe", pe_bytes())["id"], "pe-native")
        dotnet = self.identify("b.dll", pe_bytes(clr=True))
        self.assertEqual(dotnet["id"], "pe-dotnet")
        self.assertIn("CLR runtime header is present", dotnet["evidence"])
        self.assertEqual(self.identify("c.exe", pe_bytes(sections=(b"UPX0", b"UPX1")))["id"], "pe-upx")
        self.assertEqual(self.identify("d.exe", pe_bytes(tail=b"x" * 64 + b"MEI\x0c\x0b\x0a\x0b\x0e" + b"y" * 32))["id"], "pe-pyinstaller")
        self.assertEqual(self.identify("e.exe", pe_bytes(tail=b""))["details"]["bits"], 64)

    def test_the_strict_parser_fixture_is_native(self):
        self.assertEqual(self.identify("strict.exe", bytes(make_pe()))["id"], "pe-native")

    def test_mz_without_pe_is_not_called_a_pe(self):
        result = self.identify("dos.exe", b"MZ" + b"\x00" * 0x3A + struct.pack("<I", 0x80) + b"\x00" * 0x100)
        self.assertEqual(result["id"], "unknown")
        self.assertIn("MZ stub", result["evidence"][0])

    def test_truncated_pe_does_not_raise(self):
        self.assertEqual(self.identify("cut.exe", pe_bytes()[:0x90])["id"], "unknown")

    def test_magic_table(self):
        cases = {
            "lib.so": (b"\x7fELF\x02\x01" + b"\x00" * 32, "elf"),
            "app": (b"\xcf\xfa\xed\xfe" + b"\x00" * 32, "macho"),
            "fat": (b"\xca\xfe\xba\xbe\x00\x00\x00\x02" + b"\x00" * 32, "macho"),
            "Main.class": (b"\xca\xfe\xba\xbe\x00\x00\x00\x41" + b"\x00" * 32, "java-class"),
            "m.wasm": (b"\x00asm\x01\x00\x00\x00", "wasm"),
            "classes.dex": (b"dex\n035\x00" + b"\x00" * 32, "dex"),
            "data.unity3d": (b"UnityFS\x00" + b"\x00" * 32, "unityfs"),
            "global-metadata.dat": (b"\xaf\x1b\xb1\xfa" + b"\x00" * 32, "il2cpp-metadata"),
            "game.pck": (b"GDPC" + b"\x00" * 32, "godot-pck"),
            "data.win": (b"FORM\x00\x00\x00\x00GEN8", "gamemaker"),
            "pak01_dir.vpk": (b"\x34\x12\xaa\x55" + b"\x00" * 32, "source-vpk"),
            "client.pak000_dir.vpk": (b"\x34\x12\xaa\x55\x02\x00\x03\x00" + b"\x00" * 32, "respawn-vpk"),
            "map.bsp": (b"VBSP" + b"\x00" * 32, "source-bsp"),
            "t.dds": (b"DDS " + b"\x00" * 32, "dds"),
            "x.7z": (b"7z\xbc\xaf\x27\x1c" + b"\x00" * 8, "7z"),
            "s.luac": (b"\x1bLua\x54" + b"\x00" * 8, "lua-bytecode"),
            "Skyrim.esm": (b"TES4" + b"\x00" * 32, "bethesda-plugin"),
            "pakchunk0.utoc": (b"-==--==--==--==-" + b"\x00" * 16, "unreal-iostore"),
            "setup.msi": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32, "ole"),
            "disc.iso": (b"\x00" * 0x8001 + b"CD001\x01" + b"\x00" * 16, "iso"),
            "a.xz": (b"\xfd7zXZ\x00" + b"\x00" * 8, "xz"),
            "a.bz2": (b"BZh9" + b"\x00" * 8, "bzip2"),
            "a.zst": (b"\x28\xb5\x2f\xfd" + b"\x00" * 8, "zstd"),
            "data.pack": (b"PFH5" + b"\x00" * 32, "total-war-pack"),
            "archive.rpa": (b"RPA-3.0 000000000a3f1c 42424242\n", "renpy-rpa"),
            "Init.bnk": (b"BKHD" + b"\x00" * 32, "wwise-bank"),
            "sounds.pck": (b"AKPK" + b"\x00" * 32, "wwise-pack"),
            "music.fsb": (b"FSB5" + b"\x00" * 32, "fmod-fsb"),
            "Master.bank": (b"RIFF\x00\x00\x00\x00FEV FMT " + b"\x00" * 16, "fmod-bank"),
            "intro.bik": (b"BIKi" + (32).to_bytes(4, "little") + b"\x00" * 32, "bink"),
            "intro.bk2": (b"KB2j" + (32).to_bytes(4, "little") + b"\x00" * 32, "bink"),
            "bike.txt": (b"BIKE rules, not a video", "unknown"),
            "System.evtx": (b"ElfFile\x00" + b"\x00" * 32, "evtx"),
            "shortcut.lnk": (b"\x4c\x00\x00\x00\x01\x14\x02\x00\x00\x00\x00\x00\xc0\x00\x00\x00\x00\x00\x00\x46" + b"\x00" * 32, "lnk"),
            "app.db": (b"SQLite format 3\x00" + b"\x00" * 32, "sqlite"),
            "model.gguf": (b"GGUF" + b"\x00" * 32, "model-artifact"),
            "weights.safetensors": (struct.pack("<Q", 32) + b"{" + b"\x00" * 32, "model-artifact"),
            "checkpoint.pt": (b"\x80\x04" + b"\x00" * 32, "model-artifact"),
            "capture.pcap": (b"\xd4\xc3\xb2\xa1" + b"\x00" * 32, "pcap"),
            # A pickle opcode only counts for a model-file name: ordinary .bin data stays unknown.
            "blob.bin": (b"\x80\x04" + b"\x00" * 32, "unknown"),
        }
        for name, (data, expected) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.identify(name, data)["id"], expected)

    def test_switch_containers_by_their_real_magic_offsets(self):
        # NSP is a PFS0 partition; XCI starts with a 0x100-byte signature, then HEAD.
        self.assertEqual(self.identify("game.nsp", b"PFS0" + b"\x00" * 60)["id"], "switch")
        self.assertEqual(self.identify("game.xci", b"\x11" * 0x100 + b"HEAD" + b"\x00" * 60)["id"], "switch")
        self.assertEqual(self.identify("main", b"NSO0" + b"\x00" * 60)["id"], "switch")
        self.assertEqual(self.identify("app.nro", b"\x00" * 0x10 + b"NRO0" + b"\x00" * 60)["id"], "switch")
        # A text file that happens to start with HEAD is not a cartridge image.
        self.assertNotEqual(self.identify("request.log", b"HEAD / HTTP/1.1\r\nHost: x\r\n")["id"], "switch")

    def test_unreal_pak_confidence_follows_the_footer(self):
        real = self.identify("game.pak", b"\x00" * 256 + b"\xe1\x12\x6f\x5a" + b"\x00" * 40)
        self.assertEqual((real["id"], real["confidence"]), ("unreal-pak", "high"))
        named = self.identify("other.pak", b"\x01" * 256)
        self.assertEqual((named["id"], named["confidence"]), ("unreal-pak", "medium"))

    def test_zip_family_is_told_apart_by_content(self):
        def zipped(name, members):
            path = self.dir / name
            with zipfile.ZipFile(path, "w") as archive:
                for member in members:
                    archive.writestr(member, b"x")
            return triage.identify_file(path)["id"]

        self.assertEqual(zipped("a.apk", ["AndroidManifest.xml", "classes.dex"]), "apk")
        self.assertEqual(zipped("b.jar", ["META-INF/MANIFEST.MF", "a/B.class"]), "jar")
        self.assertEqual(zipped("renamed.bin", ["readme.txt"]), "zip")
        self.assertEqual(zipped("pkg.nupkg", ["Package.nuspec", "lib/net8.0/a.dll"]), "nupkg")
        self.assertEqual(zipped("ext.vsix", ["extension.vsixmanifest", "extension/main.js"]), "vsix")
        self.assertEqual(zipped("model.pt", ["archive/data.pkl", "archive/data/0"]), "model-artifact")

    def test_wwise_wem_is_named_by_its_format_tag(self):
        wem = self.identify("1234.wem", b"RIFF\x00\x00\x00\x00WAVEfmt \x18\x00\x00\x00\xff\xff" + b"\x00" * 32)
        self.assertEqual((wem["id"], wem["details"]["format_tag"]), ("riff-audio", "0xffff"))
        self.assertIn("Wwise", wem["evidence"][0])
        pcm = self.identify("a.wav", b"RIFF\x00\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00" + b"\x00" * 32)
        self.assertEqual(pcm["details"]["format_tag"], "0x1")

    def test_installer_and_embedded_pack_executables(self):
        # The NSIS first header sits where the last section's raw data ends (the overlay).
        image = bytearray(pe_bytes())
        table = 0x98 + 240
        struct.pack_into("<II", image, table + 16, 0x100, 0x400)    # raw size, raw offset of .text
        nsis = bytes(image) + b"\x00" * 0x100 + b"\x00\x00\x00\x00\xef\xbe\xad\xdeNullsoftInst" + b"\x00" * 16
        self.assertEqual(self.identify("setup.exe", nsis)["id"], "pe-nsis")
        godot = self.identify("game.exe", pe_bytes(tail=b"\x00" * 64 + struct.pack("<Q", 64) + b"GDPC"))
        self.assertEqual(godot["id"], "pe-godot")
        self.assertIn("gdre", triage.FORMATS["pe-godot"][2])

    def test_unknown_bytes_say_so_with_the_first_bytes(self):
        result = self.identify("mystery.bin", b"\x01\x02\x03\x04ZZZZ" + b"\x00" * 64)
        self.assertEqual((result["id"], result["confidence"]), ("unknown", "none"))
        self.assertIn("0102030", result["evidence"][0])


class Folders(Fixture):
    def game(self, files):
        root = self.dir / "Game (GOTY)!"
        for name in files:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pe_bytes() if name.lower().endswith((".exe", ".dll")) else b"GDPC" if name.endswith(".pck") else b"\x00" * 8)
        return triage.identify_folder(root)

    def test_unity_il2cpp_points_at_the_two_files_the_dumper_needs(self):
        result = self.game(["Game.exe", "UnityPlayer.dll", "GameAssembly.dll",
                            "Game_Data/il2cpp_data/Metadata/global-metadata.dat"])
        self.assertEqual(result["id"], "unity-il2cpp")
        names = [Path(t).name for t in result["targets"]]
        self.assertEqual(names[:2], ["GameAssembly.dll", "global-metadata.dat"])
        self.assertIn("il2cppdumper", result["engine_tools"])

    def test_unity_mono_points_at_the_managed_assembly(self):
        result = self.game(["Game.exe", "UnityPlayer.dll", "Game_Data/Managed/Assembly-CSharp.dll"])
        self.assertEqual(result["id"], "unity-mono")
        self.assertEqual(Path(result["targets"][0]).name, "Assembly-CSharp.dll")

    def test_other_engines(self):
        cases = {
            "unreal": ["Game/Content/Paks/pakchunk0.pak", "Game/Binaries/Win64/Game-Win64-Shipping.exe"],
            "godot": ["game.exe", "game.pck"],
            "gamemaker": ["runner.exe", "data.win"],
            "source": ["hl2.exe", "mod/gameinfo.txt", "mod/pak01_dir.vpk"],
            "electron": ["app.exe", "resources/app.asar"],
            "redengine": ["bin/x64/Game.exe", "archive/pc/content/basegame.archive"],
            "bethesda": ["SkyrimSE.exe", "Data/Skyrim.esm"],
        }
        for engine, files in cases.items():
            with self.subTest(engine=engine):
                self.tearDown()
                self.setUp()
                self.assertEqual(self.game(files)["id"], engine)

    def test_respawn_vpks_are_not_called_source(self):
        root = self.dir / "Titanfall2"
        (root / "vpk").mkdir(parents=True)
        (root / "vpk" / "client_frontend.bsp.pak000_dir.vpk").write_bytes(b"\x34\x12\xaa\x55\x02\x00\x03\x00" + b"\x00" * 32)
        (root / "bin" / "x64_retail").mkdir(parents=True)
        (root / "bin" / "x64_retail" / "filesystem_stdio.dll").write_bytes(pe_bytes())
        (root / "Titanfall2.exe").write_bytes(pe_bytes())
        result = triage.identify_folder(root)
        self.assertEqual(result["id"], "respawn")
        self.assertEqual([Path(t).name for t in result["targets"][:2]],
                         ["client_frontend.bsp.pak000_dir.vpk", "filesystem_stdio.dll"])
        report = triage.triage(root, None)
        self.assertEqual(report["format"]["primary_target"]["format"], "respawn-vpk")
        self.assertTrue(any("LZHAM" in note for note in report["notes"]))
        self.assertNotIn("source2viewer-cli", [a["shim"] for a in report["analyzers"]])

    def test_a_plain_folder_is_unknown_and_lists_its_executables(self):
        result = self.game(["tool.exe", "readme.txt"])
        self.assertEqual(result["id"], "unknown")
        self.assertEqual(Path(result["targets"][0]).name, "tool.exe")


class Routing(Fixture):
    def test_report_names_tools_and_marks_what_is_installed(self):
        target = self.write("a (1).exe", pe_bytes())
        kit = self.kit(["pe-recon", "rz-bin"])
        report = triage.triage(target, kit)
        by_name = {a["shim"]: a for a in report["analyzers"]}
        self.assertTrue(by_name["pe-recon"]["available"])
        self.assertFalse(by_name["capa"]["available"])
        self.assertEqual(by_name["pe-recon"]["command"][-1], str(target))
        self.assertEqual(report["kit"]["version"], "9.9.9")
        self.assertEqual(len(report["target"]["sha256"]), 64)
        self.assertFalse(report["executed_target"])
        self.assertFalse(report["ran"], "nothing runs without --run")
        self.assertFalse((kit / "sandbox" / "work").exists(), "nothing is written without --run")

    def test_run_keeps_output_and_survives_a_failing_tool(self):
        target = self.write("a (1).exe", pe_bytes())
        kit = self.kit(["pe-recon", "diec", "rz-bin", "capa"])
        report = triage.triage(target, kit, run=True, timeout=60)
        self.assertEqual(report["ran"], ["pe-recon", "diec", "rz-bin"], "only quick analyzers run; capa is offered, not run")
        self.assertEqual([f["shim"] for f in report["failed"]], ["diec"])
        workspace = Path(report["workspace"])
        self.assertTrue(str(workspace).startswith(str(kit / "sandbox" / "work")))
        recon = json.loads((workspace / "pe-recon.json").read_text(encoding="utf-8"))
        self.assertTrue(recon["exists"], "the target path reached the tool intact: %s" % recon["args"])
        self.assertEqual(recon["args"][-1], str(target))
        self.assertEqual((workspace / "diec.stderr.txt").read_text(encoding="utf-8"), "boom")
        saved = json.loads((workspace / "triage.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["target"]["sha256"], report["target"]["sha256"])
        self.assertTrue(any(step["command"][0].endswith(("capa.cmd", "capa")) for step in report["next"]))

    def test_timeout_stops_the_tool_behind_a_batch_shim(self):
        # cmd.exe is only the parent; the timeout must also end the tool it started,
        # which otherwise holds the output pipes and keeps triage waiting.
        kit = self.kit(["hang"])
        shim = triage.shim_path(kit, "hang")
        started = time.monotonic()
        result = triage.launch(shim, [], 2)
        elapsed = time.monotonic() - started
        self.assertIn("timed out", result["error"] or "")
        self.assertIsNone(result["exit"])
        self.assertLess(elapsed, 20, "the timeout waited %.1fs for the tool to finish" % elapsed)

    def test_no_kit_still_identifies_and_says_what_is_missing(self):
        report = triage.triage(self.write("lib.so", b"\x7fELF\x02\x01" + b"\x00" * 64), None)
        self.assertEqual(report["format"]["id"], "elf")
        self.assertTrue(all(not a["available"] for a in report["analyzers"]))
        self.assertTrue(any("no kit was found" in note for note in report["notes"]))

    def test_folder_report_adds_the_tools_for_its_primary_file(self):
        root = self.dir / "Game"
        (root / "Game_Data" / "Managed").mkdir(parents=True)
        (root / "UnityPlayer.dll").write_bytes(pe_bytes())
        (root / "Game_Data" / "Managed" / "Assembly-CSharp.dll").write_bytes(pe_bytes(clr=True))
        report = triage.triage(root, self.kit(["ilspycmd"]))
        self.assertEqual(report["format"]["id"], "unity-mono")
        self.assertEqual(report["format"]["primary_target"]["format"], "pe-dotnet")
        self.assertEqual(report["analyzers"][0]["shim"], "ilspycmd")
        self.assertEqual(report["target"]["kind"], "folder")

    def test_native_route_puts_rea_first_and_keeps_craft_anything_as_the_gap_filler(self):
        # Measured 2026-12-01 (VALIDATION.md): Craft Anything's built-in engine lists every
        # function in about a second; REA over the kit Ghidra finds more function bodies,
        # returns typed dossiers and decompiles in ~0.2 s once its session is warm.
        self.assertTrue(triage.ANALYZERS["craft-anything-cli"][2], "the fast first look must run under --run")
        self.assertIn("{target}", triage.ANALYZERS["craft-anything-cli"][1])
        self.assertFalse(triage.ANALYZERS["rea"][2], "REA analysis is minutes long; never a quick step")
        for fmt in ("pe-native", "elf", "macho"):
            names = triage.FORMATS[fmt][2]
            # REA leads the depth route; Craft Anything follows it and still runs under --run.
            self.assertLess(names.index("rea"), names.index("craft-anything-cli"), fmt)
            self.assertLess(names.index("rea"), names.index("analyzeHeadless"), fmt)
            deep = [n for n in names if not triage.ANALYZERS[n][2]]
            self.assertEqual(deep[0], "rea", "%s: REA must be the first deep analyzer" % fmt)

    def test_every_format_routes_to_known_analyzers(self):
        for fmt, (_family, _title, names) in triage.FORMATS.items():
            for name in names:
                self.assertIn(name, triage.ANALYZERS, "%s names an analyzer with no entry: %s" % (fmt, name))
        for engine, (_title, names) in triage.ENGINES.items():
            for name in names:
                self.assertIn(name, triage.ANALYZERS, "%s names an analyzer with no entry: %s" % (engine, name))

    def test_every_analyzer_is_a_shim_the_catalog_ships(self):
        catalog = json.loads((ROOT / "catalog" / "tools.json").read_text(encoding="utf-8"))
        shims = {shim["name"] for tool in catalog["tools"] for shim in tool.get("shims", [])}
        missing = sorted(set(triage.ANALYZERS) - shims)
        self.assertEqual(missing, [], "triage routes to shims the catalog does not install")


class ReaRoutes(Fixture):
    """REA 7.1.0 reads more than native code: each format names its own subcommand."""

    def test_every_route_names_a_known_format_and_one_json_command(self):
        for fmt, argv in triage.REA_COMMANDS.items():
            with self.subTest(fmt=fmt):
                self.assertIn(fmt, triage.FORMATS)
                self.assertEqual(argv.count("{target}"), 1)
                self.assertIn("--json", argv, "an artifact an agent cannot parse is not evidence")
                self.assertTrue(argv[0].replace("-", "").isalnum(), argv[0])

    def test_the_report_shows_the_reader_that_fits_the_format(self):
        report = triage.triage(self.write("System.evtx", b"ElfFile\x00" + b"\x00" * 32), self.kit(["rea"]))
        rea = next(a for a in report["analyzers"] if a["shim"] == "rea")
        self.assertEqual(rea["command"][1], "inspect-evtx-archive")
        self.assertTrue(rea["quick"], "a bounded reader may run under --run")

    def test_native_code_keeps_the_deep_procedure_inventory(self):
        target = self.write("a.exe", pe_bytes())
        report = triage.triage(target, self.kit(["rea"]))
        rea = next(a for a in report["analyzers"] if a["shim"] == "rea")
        self.assertEqual(rea["command"][1:4], ["list-procedures", str(target.resolve()), "--provider"])
        self.assertFalse(rea["quick"], "a Ghidra analysis is minutes long")


class Workspaces(Fixture):
    def test_same_named_folders_get_their_own_workspace(self):
        kit = self.kit()
        first, second = self.dir / "a" / "Game", self.dir / "b" / "Game"
        first.mkdir(parents=True)
        second.mkdir(parents=True)
        one = triage.workspace_for(kit, first.resolve(), None, None)
        two = triage.workspace_for(kit, second.resolve(), None, None)
        self.assertNotEqual(one, two)
        self.assertEqual(one, triage.workspace_for(kit, first.resolve(), None, None))
        self.assertTrue(one.parent.name.startswith("Game-"))


class UnityVersions(Fixture):
    """Unity 6000.3 writes IL2CPP metadata v39, which Il2CppDumper rejects (it reads 16-31)."""

    @staticmethod
    def metadata(version):
        return b"\xaf\x1b\xb1\xfa" + struct.pack("<i", version) + b"\x00" * 32

    def test_v39_metadata_routes_to_cpp2il_and_drops_il2cppdumper(self):
        report = triage.triage(self.write("global-metadata.dat", self.metadata(39)), self.kit(["cpp2il", "il2cppdumper"]))
        shims = [a["shim"] for a in report["analyzers"]]
        # REA reads v39 itself (no dumper); the dumper that cannot read it is dropped.
        self.assertEqual(shims[:2], ["rea", "cpp2il"])
        self.assertNotIn("il2cppdumper", shims)
        self.assertEqual(report["format"]["details"]["metadata_version"], 39)
        self.assertTrue(any("version 39" in note and "string table" in note for note in report["notes"]))

    def test_v29_metadata_keeps_il2cppdumper_first(self):
        report = triage.triage(self.write("global-metadata.dat", self.metadata(29)), self.kit())
        self.assertEqual([a["shim"] for a in report["analyzers"]], ["rea", "il2cppdumper", "cpp2il"])
        self.assertFalse(any("string table" in note for note in report["notes"]))

    def test_a_version_rea_cannot_read_drops_its_reader(self):
        # REA's metadata reader accepts 24, 27, 29, 31 and 39 only.
        report = triage.triage(self.write("global-metadata.dat", self.metadata(20)), self.kit())
        self.assertEqual([a["shim"] for a in report["analyzers"]], ["il2cppdumper", "cpp2il"])

    def test_unity6_folder_reads_both_versions(self):
        root = self.dir / "Game"
        (root / "Game_Data" / "il2cpp_data" / "Metadata").mkdir(parents=True)
        (root / "UnityPlayer.dll").write_bytes(pe_bytes())
        (root / "GameAssembly.dll").write_bytes(pe_bytes())
        (root / "Game_Data" / "il2cpp_data" / "Metadata" / "global-metadata.dat").write_bytes(self.metadata(39))
        (root / "Game_Data" / "globalgamemanagers").write_bytes(b"\x00" * 48 + b"6000.3.12f1\x00" + b"\x00" * 64)
        result = triage.identify_folder(root)
        self.assertEqual(result["engine_tools"][0], "cpp2il")
        self.assertNotIn("il2cppdumper", result["engine_tools"])
        self.assertEqual(result["details"], {"unity_version": "6000.3.12f1", "metadata_version": 39})
        report = triage.triage(root, self.kit())
        self.assertTrue(any("FALLBACK_UNITY_VERSION = '6000.3.12f1'" in note for note in report["notes"]))

    def test_stripped_bundle_version_names_the_unitypy_setting(self):
        stripped = b"UnityFS\x00" + struct.pack(">i", 8) + b"5.x.x\x000.0.0\x00" + b"\x00" * 32
        kit = self.kit()
        report = triage.triage(self.write("data.bundle", stripped), kit)
        self.assertEqual(report["format"]["details"]["unity_revision"], "0.0.0")
        self.assertTrue(any("FALLBACK_UNITY_VERSION" in note for note in report["notes"]))
        normal = b"UnityFS\x00" + struct.pack(">i", 8) + b"5.x.x\x002022.3.21f1\x00" + b"\x00" * 32
        report = triage.triage(self.write("ok.bundle", normal), kit)
        self.assertEqual(report["format"]["details"]["unity_revision"], "2022.3.21f1")
        self.assertFalse(any("FALLBACK_UNITY_VERSION" in note for note in report["notes"]))
        for revision in ("4.7.2f1", "5.6.7f1", "2019.4.40f1", "6000.3.12f1"):
            with self.subTest(revision=revision):
                self.assertEqual(triage.unity_notes({"unity_revision": revision}), [])
        for revision in ("", "0.0.0"):
            with self.subTest(revision=revision):
                self.assertEqual(len(triage.unity_notes({"unity_revision": revision})), 1)


class KitLookup(Fixture):
    def test_installed_copy_serves_its_own_kit_before_the_owner_pointer(self):
        owner = self.dir / "owner kit"
        (owner / "sandbox" / "bin").mkdir(parents=True)
        isolated = self.dir / "isolated kit !"
        (isolated / "sandbox" / "bin").mkdir(parents=True)
        appdata = self.dir / "appdata"
        (appdata / "ReverseThis").mkdir(parents=True)
        (appdata / "ReverseThis" / "kit.json").write_text(json.dumps({"kit_root": str(owner)}), encoding="utf-8")
        old = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = str(appdata)
        try:
            installed = isolated / "sandbox" / "tools" / "triage" / "triage.py"
            self.assertEqual(triage.find_kit(here=installed), isolated.resolve())
            # A source checkout without its own sandbox falls back to the owner pointer.
            checkout = self.dir / "other checkout" / "kit" / "triage.py"
            self.assertEqual(triage.find_kit(here=checkout), owner.resolve())
            self.assertEqual(triage.find_kit(str(owner), here=installed), owner.resolve(), "--kit must win")
        finally:
            if old is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = old


class CommandLine(Fixture):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(KIT / "triage.py"), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)

    def test_json_on_stdout_and_exit_codes(self):
        target = self.write("a.exe", pe_bytes())
        done = self.run_cli(str(target), "--kit", str(self.kit(["pe-recon"])))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["format"]["id"], "pe-native")
        missing = self.run_cli(str(self.dir / "absent.exe"))
        self.assertEqual(missing.returncode, 3)
        self.assertEqual(json.loads(missing.stdout)["error"], "no such file or folder")
        # The agent contract: --json is accepted, and a missing target is still "not found" (3).
        done = self.run_cli("--json", str(target), "--kit", str(self.dir / "kit (stub)"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["format"]["id"], "pe-native")
        self.assertEqual(self.run_cli("--json", str(self.dir / "nope.exe")).returncode, 3)
        # A usage error is one JSON envelope on stdout, nothing on stderr, exit 2.
        bad = self.run_cli("--no-such-flag", str(target))
        self.assertEqual((bad.returncode, bad.stderr), (2, ""))
        envelope = json.loads(bad.stdout)
        self.assertFalse(envelope["ok"])
        self.assertTrue(envelope["fix"] and envelope["next"].startswith("re-triage"))

    @unittest.skipUnless(os.name == "nt", "system binary")
    def test_real_system_binary(self):
        notepad = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "notepad.exe"
        if not notepad.is_file():
            self.skipTest("notepad.exe not available")
        report = json.loads(self.run_cli(str(notepad), "--kit", str(self.kit())).stdout)
        self.assertEqual(report["format"]["id"], "pe-native")
        self.assertEqual(report["format"]["details"]["bits"], 64)


if __name__ == "__main__":
    unittest.main(verbosity=2)
