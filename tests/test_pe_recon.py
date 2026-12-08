# Synthetic PE fixtures for the strict header parser and CLI error contract.
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "kit"
sys.path.insert(0, str(KIT))


def make_pe(section_count=1, magic=0x20B, opt_size=240, raw_size=0x200, file_size=0x400, dir_count=16):
    data = bytearray(max(file_size, 0x200))
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    coff = 0x44
    struct.pack_into("<H", data, coff, 0x8664 if magic == 0x20B else 0x14C)
    struct.pack_into("<H", data, coff + 2, section_count)
    struct.pack_into("<H", data, coff + 16, opt_size)
    opt = coff + 20
    struct.pack_into("<H", data, opt, magic)
    struct.pack_into("<I", data, opt + 16, 0x1000)
    if magic == 0x20B:
        struct.pack_into("<Q", data, opt + 24, 0x140000000)
        struct.pack_into("<I", data, opt + 108, dir_count)
    else:
        struct.pack_into("<I", data, opt + 28, 0x400000)
        struct.pack_into("<I", data, opt + 92, dir_count)
    struct.pack_into("<H", data, opt + 68, 3)
    sec = opt + opt_size
    data[sec:sec + 8] = b".text\0\0\0"
    struct.pack_into("<I", data, sec + 8, 0x100)
    struct.pack_into("<I", data, sec + 12, 0x1000)
    struct.pack_into("<I", data, sec + 16, raw_size)
    struct.pack_into("<I", data, sec + 20, 0x200)
    struct.pack_into("<I", data, sec + 36, 0x60000020)
    return bytes(data)


def rich_pe():
    """PE32+ with one .rdata section (RVA 0x1000 = file 0x400) holding import, delay-import,
    export, debug (CodeView RSDS) and TLS directories."""
    data = bytearray(0x1400)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    coff = 0x44
    struct.pack_into("<HH", data, coff, 0x8664, 1)
    struct.pack_into("<H", data, coff + 16, 240)
    struct.pack_into("<H", data, coff + 18, 0x22)
    opt = coff + 20
    struct.pack_into("<H", data, opt, 0x20B)
    struct.pack_into("<I", data, opt + 16, 0x1000)
    struct.pack_into("<Q", data, opt + 24, 0x140000000)
    struct.pack_into("<H", data, opt + 68, 3)
    struct.pack_into("<H", data, opt + 70, 0x0160)      # high entropy VA, ASLR, DEP
    struct.pack_into("<I", data, opt + 108, 16)
    dirs = opt + 112
    sec = opt + 240
    data[sec:sec + 8] = b".rdata\0\0"
    struct.pack_into("<IIII", data, sec + 8, 0x1000, 0x1000, 0x1000, 0x400)
    struct.pack_into("<I", data, sec + 36, 0x40000040)

    def at(rva):
        return rva - 0x1000 + 0x400

    def put(rva, raw):
        data[at(rva):at(rva) + len(raw)] = raw

    def directory(index, rva, size):
        struct.pack_into("<II", data, dirs + index * 8, rva, size)

    # names
    put(0x1800, b"kernel32.dll\0")
    put(0x1810, b"D3D12.dll\0")
    put(0x1820, b"proxy.dll\0")
    put(0x1830, b"Alpha\0")
    put(0x1840, b"Beta\0")
    # import descriptor (name RVA at +12), then a zero descriptor
    struct.pack_into("<I", data, at(0x1100) + 12, 0x1800)
    directory(1, 0x1100, 40)
    # delay-import descriptor: attributes 1 (RVA layout), name RVA
    struct.pack_into("<II", data, at(0x1200), 1, 0x1810)
    directory(13, 0x1200, 64)
    # export directory: name RVA, function count, name count, names table
    struct.pack_into("<I", data, at(0x1300) + 12, 0x1820)
    struct.pack_into("<II", data, at(0x1300) + 20, 2, 2)
    struct.pack_into("<I", data, at(0x1300) + 32, 0x1380)
    struct.pack_into("<II", data, at(0x1380), 0x1830, 0x1840)
    directory(0, 0x1300, 40)
    # debug directory entry of type 2 (CodeView) pointing at an RSDS record
    rsds = b"RSDS" + bytes.fromhex("33221100554477668899aabbccddeeff") + struct.pack("<I", 7) + b"C:\\build\\game.pdb\0"
    struct.pack_into("<III", data, at(0x1400) + 12, 2, len(rsds), 0x1500)
    struct.pack_into("<I", data, at(0x1400) + 24, at(0x1500))
    put(0x1500, rsds)
    directory(6, 0x1400, 28)
    # TLS directory (PE32+): AddressOfCallBacks VA at +24 -> two callbacks, then zero
    struct.pack_into("<Q", data, at(0x1600) + 24, 0x140000000 + 0x1700)
    struct.pack_into("<QQQ", data, at(0x1700), 0x140001010, 0x140001020, 0)
    directory(9, 0x1600, 40)
    return bytes(data)


class PeReconTests(unittest.TestCase):
    def test_valid_pe32_and_pe32_plus(self):
        from pe_recon import PE
        self.assertTrue(PE(make_pe(magic=0x20B)).pe32_plus)
        self.assertFalse(PE(make_pe(magic=0x10B)).pe32_plus)

    def test_unsupported_optional_header_magic_is_rejected(self):
        from pe_recon import PE
        with self.assertRaisesRegex(ValueError, "optional-header magic"):
            PE(make_pe(magic=0x999))

    def test_truncated_section_and_directory_tables_are_rejected(self):
        from pe_recon import PE
        with self.assertRaisesRegex(ValueError, "section table"):
            PE(make_pe(section_count=40, file_size=0x200))
        with self.assertRaisesRegex(ValueError, "data-directory table"):
            PE(make_pe(opt_size=112, dir_count=16))

    def test_section_raw_range_is_bounded(self):
        from pe_recon import PE
        with self.assertRaisesRegex(ValueError, "section raw data"):
            PE(make_pe(raw_size=0x400, file_size=0x300))

    def test_security_indicators_are_grouped_by_purpose(self):
        from pe_recon import security_indicators
        indicators = security_indicators(b"denuvo vmprotect battleye")
        self.assertEqual(indicators["anti-cheat"], ["BattlEye"])
        self.assertEqual(indicators["drm-anti-tamper"], ["Denuvo"])
        self.assertEqual(indicators["protector-packer"], ["VMProtect"])
        self.assertNotIn("Denuvo", indicators["anti-cheat"])

    def test_markers_count_only_as_their_own_word(self):
        from pe_recon import security_indicators
        # Real BF2042.exe strings: gameplay words that only contain a marker are not hits...
        noise = (b"SchematicsSpawnProtectionTime\x00CryptUnprotectData\x00MissileProcessRicochets_Never\x00nobattleye\x00"
                 b"SPAWNPROTECTION\x00CRYPTUNPROTECTDATA\x00")
        self.assertEqual(security_indicators(noise), {"anti-cheat": [], "drm-anti-tamper": [], "protector-packer": []})
        # ...while a camelCase word that starts with the marker is.
        real = security_indicators(b"\x00UseDenuvoProtection\x00BattlEye/BEClient_x64.dll\x00EasyAntiCheatLauncher\x00")
        self.assertEqual(real["drm-anti-tamper"], ["Denuvo"])
        self.assertEqual(real["anti-cheat"], ["BattlEye", "EasyAntiCheat"])

    def test_graphics_dll_strings_need_a_whole_name(self):
        from pe_recon import graphics_dll_strings
        blob = b"\x00D3D12.dll\x00vulkan-1.dll\x00myd3d11.dll\x00d3d9.dllx\x00"
        self.assertEqual(graphics_dll_strings(blob), ["d3d12.dll", "vulkan-1.dll"])

    def test_directories_delay_imports_exports_pdb_tls(self):
        from pe_recon import PE
        image = rich_pe()
        pe = PE(image)
        self.assertEqual(pe.imports(), ["kernel32.dll"])
        self.assertEqual(pe.delay_imports(), ["d3d12.dll"])
        exports = pe.exports()
        self.assertEqual((exports["dll_name"], exports["named"], exports["names"]), ("proxy.dll", 2, ["Alpha", "Beta"]))
        pdb = pe.pdb()
        self.assertEqual(pdb["path"], r"C:\build\game.pdb")
        self.assertEqual(pdb["age"], 7)
        self.assertEqual(pdb["symbol_key"], "00112233445566778899AABBCCDDEEFF7")
        self.assertEqual(pe.tls_callbacks(), 2)
        self.assertEqual(pe.mitigations()["aslr"], True)
        self.assertEqual(pe.mitigations()["cfg"], False)

    def test_cli_reports_delay_loaded_graphics(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "game.exe"
            target.write_bytes(rich_pe())
            proc = subprocess.run([sys.executable, str(KIT / "pe_recon.py"), str(target)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["graphics_apis"], [{"dll": "d3d12.dll", "api": "Direct3D 12", "load": "delay-load"}])
            self.assertEqual(payload["tls_callbacks"], 2)
            self.assertEqual(payload["exports"]["names"], ["Alpha", "Beta"])

    def test_cli_reports_malformed_pe_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.exe"
            bad.write_bytes(make_pe(magic=0x999))
            proc = subprocess.run([sys.executable, str(KIT / "pe_recon.py"), str(bad)],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)
            payload = json.loads(proc.stdout)
            self.assertIn("error", payload)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
