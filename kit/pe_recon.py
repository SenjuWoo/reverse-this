#!/usr/bin/env python3
"""pe_recon.py — deterministic PE reconnaissance for the Reverse THIS! kit.

Outputs JSON: bitness, machine, subsystem, entry point, mitigation flags, sections,
imported and delay-loaded DLLs, exports, the PDB (CodeView) record, TLS callbacks,
graphics APIs, anti-cheat/DRM/protector string markers, RTTI strings and proxy DLL
candidates. Standard library only; the target is mapped read-only, never executed.

Usage:
    python pe_recon.py <file.exe> [--json]
"""

from __future__ import annotations

import json
import struct
import sys
import uuid
from pathlib import Path

GRAPHICS_DLLS = {
    "d3d9.dll": "Direct3D 9",
    "d3d10.dll": "Direct3D 10",
    "d3d11.dll": "Direct3D 11",
    "d3d12.dll": "Direct3D 12",
    "dxgi.dll": "DXGI",
    "opengl32.dll": "OpenGL",
    "vulkan-1.dll": "Vulkan",
    "ddraw.dll": "DirectDraw",
    "gdi32.dll": "GDI",
    "d2d1.dll": "Direct2D",
    "dwrite.dll": "DirectWrite",
}

SECURITY_MARKERS = {
    "anti-cheat": {
        "BattlEye": ["battleye", "beclient", "beservice"],
        "EasyAntiCheat": ["easyanticheat", "eac_launcher"],
        "EA AntiCheat": ["eaanticheat"],
        "Riot Vanguard": ["vgk.sys", "vgc.exe", "vgc.dll", "riot vanguard"],
        "PunkBuster": ["punkbuster", "pnkbstr"],
        # "ricochet" alone is a gameplay word (BF2042.exe: MissileProcessRicochet); randgrid.sys is
        # the Ricochet kernel driver's file name.
        "Ricochet": ["randgrid"],
        "nProtect": ["nprotect", "gameguard"],
    },
    "drm-anti-tamper": {
        "Denuvo": ["denuvo"],
        "Arxan": ["arxan"],
    },
    "protector-packer": {
        "VMProtect": ["vmprotect"],
        "Themida": ["themida", "winlicense"],
    },
}

# A needle counts only as its own word: it starts after a non-letter, or with a capital after a
# lower-case letter (a camelCase word such as "UseDenuvoProtection"; an all-caps run such as
# "SPAWNPROTECTION" is one word), and the next byte is not a lower-case letter.
# Measured on a real BF2042.exe (2026-12-08): plain substring search reported nProtect from
# "SpawnProtection" and "CryptUnprotectData", and Ricochet from "MissileProcessRicochets".
_NEEDLES = {needle: name for markers in SECURITY_MARKERS.values() for name, needles in markers.items() for needle in needles}
_LOWER = frozenset(range(0x61, 0x7B))
_LETTER = _LOWER | frozenset(range(0x41, 0x5B))


PROXY_CANDIDATES = [
    "dinput8.dll",
    "winmm.dll",
    "version.dll",
    "dxgi.dll",
    "d3d11.dll",
    "xinput1_4.dll",
    "xinput1_3.dll",
    "dwmapi.dll",
]

# IMAGE_DLLCHARACTERISTICS_* bits worth knowing before hooking or patching.
MITIGATIONS = {
    0x0020: "high_entropy_va",
    0x0040: "aslr",
    0x0080: "force_integrity",
    0x0100: "dep",
    0x0400: "no_seh",
    0x4000: "cfg",
}

EXPORT_NAME_LIMIT = 500
TLS_CALLBACK_LIMIT = 64


def u16(b, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o: int) -> int:
    return struct.unpack_from("<Q", b, o)[0]


def cstr(b, o: int, limit: int = 512) -> str:
    end = b.find(b"\0", o, o + limit)
    if end < 0:
        end = min(o + limit, len(b))
    return bytes(b[o:end]).decode("ascii", "replace")


class PE:
    def __init__(self, data):
        self.data = data
        if len(data) < 64 or data[:2] != b"MZ":
            raise ValueError("not a PE: missing or truncated MZ header")
        self.e_lfanew = u32(data, 0x3C)
        if self.e_lfanew < 64 or self.e_lfanew + 24 > len(data):
            raise ValueError("not a PE: e_lfanew is outside the file")
        if data[self.e_lfanew : self.e_lfanew + 4] != b"PE\0\0":
            raise ValueError("not a PE: missing PE signature")
        coff = self.e_lfanew + 4
        self.machine = u16(data, coff)
        self.section_count = u16(data, coff + 2)
        if self.section_count > 96:
            raise ValueError("unsupported PE: too many sections")
        self.timestamp = u32(data, coff + 4)
        self.opt_size = u16(data, coff + 16)
        self.characteristics = u16(data, coff + 18)
        opt = coff + 20
        self.opt = opt
        if opt + self.opt_size > len(data) or self.opt_size < 2:
            raise ValueError("not a PE: optional header is truncated")
        self.magic = u16(data, opt)
        if self.magic not in (0x10B, 0x20B):
            raise ValueError(f"unsupported PE optional-header magic: 0x{self.magic:X}")
        self.pe32_plus = self.magic == 0x20B
        minimum_opt = 112 if self.pe32_plus else 96
        if self.opt_size < minimum_opt:
            raise ValueError("not a PE: optional header is smaller than its fixed fields")
        self.entry_rva = u32(data, opt + 16)
        self.image_base = u64(data, opt + 24) if self.pe32_plus else u32(data, opt + 28)
        self.subsystem = u16(data, opt + 68)
        self.dll_characteristics = u16(data, opt + 70)
        self.dir_count = min(u32(data, opt + (108 if self.pe32_plus else 92)), 16)
        self.dirs_at = opt + (112 if self.pe32_plus else 96)
        if self.dirs_at + self.dir_count * 8 > opt + self.opt_size:
            raise ValueError("not a PE: data-directory table exceeds the optional header")
        sec = opt + self.opt_size
        if sec + self.section_count * 40 > len(data):
            raise ValueError("not a PE: section table is truncated")
        self.sections = []
        for i in range(self.section_count):
            base = sec + i * 40
            raw_size = u32(data, base + 16)
            raw_offset = u32(data, base + 20)
            if raw_size and raw_offset + raw_size > len(data):
                raise ValueError("not a PE: section raw data exceeds the file")
            name = bytes(data[base : base + 8]).rstrip(b"\0").decode("ascii", "replace")
            self.sections.append(
                {
                    "name": name,
                    "virtual_size": u32(data, base + 8),
                    "virtual_address": u32(data, base + 12),
                    "raw_size": raw_size,
                    "raw_offset": raw_offset,
                    "characteristics": u32(data, base + 36),
                }
            )

    def dir(self, index: int) -> tuple[int, int]:
        if index >= self.dir_count:
            return (0, 0)
        return (u32(self.data, self.dirs_at + index * 8), u32(self.data, self.dirs_at + index * 8 + 4))

    def rva_to_offset(self, rva: int) -> int | None:
        for s in self.sections:
            start = s["virtual_address"]
            size = max(s["virtual_size"], s["raw_size"])
            if start <= rva < start + size:
                delta = rva - start
                if delta < s["raw_size"] and s["raw_offset"] + delta < len(self.data):
                    return s["raw_offset"] + delta
        return None

    def _name_at(self, rva: int) -> str | None:
        offset = self.rva_to_offset(rva)
        return cstr(self.data, offset) if offset is not None else None

    def imports(self) -> list[str]:
        rva, size = self.dir(1)
        if not rva:
            return []
        off = self.rva_to_offset(rva)
        if off is None:
            return []
        names = []
        limit = min(4096 * 20, max(0, size))
        for i in range(0, limit, 20):
            base = off + i
            if base + 20 > len(self.data):
                break
            name_rva = u32(self.data, base + 12)
            if name_rva == 0:
                break
            name = self._name_at(name_rva)
            if name is not None:
                names.append(name)
            if len(names) >= 4096:
                break
        return sorted(set(n.lower() for n in names))

    def delay_imports(self) -> list[str]:
        """DLLs the image loads on first call (IMAGE_DELAYLOAD_DESCRIPTOR, 32 bytes each)."""
        rva, size = self.dir(13)
        off = self.rva_to_offset(rva) if rva else None
        if off is None:
            return []
        names = []
        for base in range(off, off + min(max(size, 32), 4096 * 32), 32):
            if base + 32 > len(self.data):
                break
            attributes, name_rva = u32(self.data, base), u32(self.data, base + 4)
            if not name_rva:
                break
            # Attribute bit 0 clear is the old Visual C++ 6 layout, which stores VAs, not RVAs.
            if not attributes & 1 and name_rva >= self.image_base:
                name_rva -= self.image_base
            name = self._name_at(name_rva)
            if name:
                names.append(name.lower())
        return sorted(set(names))

    def exports(self) -> dict | None:
        """The export table: the DLL's own name and its named exports (what a proxy DLL must forward)."""
        rva, _size = self.dir(0)
        off = self.rva_to_offset(rva) if rva else None
        if off is None or off + 40 > len(self.data):
            return None
        functions, count, names_rva = u32(self.data, off + 20), u32(self.data, off + 24), u32(self.data, off + 32)
        names_off = self.rva_to_offset(names_rva) if names_rva else None
        names = []
        if names_off is not None:
            for index in range(min(count, EXPORT_NAME_LIMIT)):
                entry = names_off + index * 4
                if entry + 4 > len(self.data):
                    break
                name = self._name_at(u32(self.data, entry))
                if name:
                    names.append(name)
        return {"dll_name": self._name_at(u32(self.data, off + 12)), "functions": functions, "named": count,
                "names": names, "truncated": count > len(names)}

    def pdb(self) -> dict | None:
        """The CodeView RSDS record: PDB path, GUID and age (the symbol-server key)."""
        rva, size = self.dir(6)
        off = self.rva_to_offset(rva) if rva else None
        if off is None:
            return None
        for base in range(off, off + min(size, 28 * 32), 28):
            if base + 28 > len(self.data):
                break
            kind, length, pointer = u32(self.data, base + 12), u32(self.data, base + 16), u32(self.data, base + 24)
            if kind != 2 or length < 24 or pointer + 24 > len(self.data) or self.data[pointer:pointer + 4] != b"RSDS":
                continue
            guid = uuid.UUID(bytes_le=bytes(self.data[pointer + 4:pointer + 20]))
            age = u32(self.data, pointer + 20)
            return {"path": cstr(self.data, pointer + 24, min(length - 24, 1024)), "guid": str(guid).upper(), "age": age,
                    "symbol_key": guid.hex.upper() + format(age, "X")}
        return None

    def tls_callbacks(self) -> int:
        """How many TLS callbacks run before the entry point (a common anti-debug and early-init spot)."""
        rva, _size = self.dir(9)
        off = self.rva_to_offset(rva) if rva else None
        width = 8 if self.pe32_plus else 4
        if off is None or off + 4 * width > len(self.data):
            return 0
        array_va = u64(self.data, off + 3 * width) if self.pe32_plus else u32(self.data, off + 12)
        if not array_va or array_va < self.image_base:
            return 0
        cursor = self.rva_to_offset(array_va - self.image_base)
        count = 0
        while cursor is not None and count < TLS_CALLBACK_LIMIT and cursor + width <= len(self.data):
            if not (u64(self.data, cursor) if self.pe32_plus else u32(self.data, cursor)):
                break
            count += 1
            cursor += width
        return count

    def mitigations(self) -> dict[str, bool]:
        return {name: bool(self.dll_characteristics & bit) for bit, name in MITIGATIONS.items()}

    def rtti_strings(self) -> list[str]:
        out: list[str] = []
        for s in self.sections:
            if s["name"] not in (".rdata", ".data"):
                continue
            start, end = s["raw_offset"], s["raw_offset"] + s["raw_size"]
            for marker in (b".?AV", b".?AU"):
                position = start
                while True:
                    idx = self.data.find(marker, position, end)
                    if idx < 0:
                        break
                    text = cstr(self.data, idx, min(256, end - idx))
                    if 4 <= len(text) <= 200 and text not in out:
                        out.append(text)
                    position = idx + 4
                    if len(out) >= 60:
                        return out
        return out


def _token_hits(data, lowered: bytes, needle: bytes, limit: int = 0):
    """Offsets where needle occurs as a token (see _NEEDLES); limit 0 means all of them."""
    hits = []
    position = lowered.find(needle)
    while position >= 0:
        before = data[position - 1] if position else 0
        after_at = position + len(needle)
        after = data[after_at] if after_at < len(data) else 0
        word_start = before not in _LETTER or (before in _LOWER and data[position] not in _LOWER)
        if word_start and after not in _LOWER:
            hits.append(position)
            if limit and len(hits) >= limit:
                break
        position = lowered.find(needle, position + 1)
    return hits


def security_indicators(data, lowered: bytes | None = None) -> dict[str, list[str]]:
    # bytes.lower() and bytes.find are C loops; a case-insensitive regex alternation over a
    # 300 MB image took minutes, this takes about as long as the old substring test.
    lowered = bytes(data).lower() if lowered is None else lowered
    found: set[str] = set()
    for needle, name in _NEEDLES.items():
        if name not in found and _token_hits(data, lowered, needle.encode("ascii"), 1):
            found.add(name)
    return {
        category: [name for name in markers if name in found]
        for category, markers in SECURITY_MARKERS.items()
    }


def graphics_dll_strings(data, lowered: bytes | None = None) -> list[str]:
    """Graphics DLL names stored as C strings: what LoadLibrary may load even when nothing imports it."""
    lowered = bytes(data).lower() if lowered is None else lowered
    # One pass for the shared ".dll\0" ending, then read the name back from each hit: one
    # find per DLL name cost 0.78 s on a 300 MB image, this costs about 0.1 s (2026-12-08).
    anchor = b".dll" + bytes(1)
    longest = max(len(name) for name in GRAPHICS_DLLS)
    names = set()
    position = lowered.find(anchor)
    while position >= 0:
        start = position
        while start > 0 and position - start < longest and (chr(lowered[start - 1]).isalnum() or lowered[start - 1] in (0x5F, 0x2D)):
            start -= 1
        name = lowered[start:position + 4].decode("ascii", "replace")
        if name in GRAPHICS_DLLS:
            names.add(name)
        position = lowered.find(anchor, position + 1)
    return sorted(names)


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print((__doc__ or "").strip())
        return 0 if len(argv) > 1 else 2  # asking for help succeeds; a missing target is a usage error
    path = Path(argv[1])
    try:
        # One sequential read beats a memory map here: every byte is scanned anyway, and
        # page faults made a mapped 300 MB image about 1.7x slower (measured 2026-12-08).
        data = path.read_bytes()
        pe = PE(data)
    except Exception as exc:  # noqa: BLE001 - report the parse failure as JSON
        print(json.dumps({"file": str(path), "error": str(exc)}, indent=2))
        return 2

    imports = pe.imports()
    delayed = pe.delay_imports()
    graphics = [
        {"dll": dll, "api": GRAPHICS_DLLS[dll], "load": "import" if dll in imports else "delay-load"}
        for dll in sorted(set(imports) | set(delayed))
        if dll in GRAPHICS_DLLS
    ]
    linked = {row["dll"] for row in graphics}
    lowered = data.lower()
    dynamic = [{"dll": dll, "api": GRAPHICS_DLLS[dll]} for dll in graphics_dll_strings(data, lowered) if dll not in linked]
    indicators = security_indicators(data, lowered)
    del lowered
    proxy = [
        {"name": name, "already_imported": name in imports or name in delayed}
        for name in PROXY_CANDIDATES
    ]
    result = {
        "file": str(path),
        "size": len(data),
        "sha256_note": "hash the file separately; this tool does not hash large targets",
        "bitness": 64 if pe.pe32_plus else 32,
        "machine": hex(pe.machine),
        "subsystem": pe.subsystem,
        "entry_rva": hex(pe.entry_rva),
        "image_base": hex(pe.image_base),
        "timestamp": pe.timestamp,
        "dll": bool(pe.characteristics & 0x2000),
        "mitigations": pe.mitigations(),
        "sections": pe.sections,
        "imports": imports,
        "delay_imports": delayed,
        "exports": pe.exports(),
        "pdb": pe.pdb(),
        "tls_callbacks": pe.tls_callbacks(),
        "graphics_apis": graphics,
        "graphics_dll_strings": dynamic,
        "graphics_note": "graphics_apis come from the import tables; graphics_dll_strings are names the image stores, "
                         "so it may load them with LoadLibrary",
        "anti_cheat_markers": indicators["anti-cheat"],
        "security_indicators": indicators,
        "anti_cheat_note": "string indicators grouped by purpose, not definitive detection",
        "rtti_strings": pe.rtti_strings(),
        "proxy_candidates": proxy,
        "proxy_note": "candidates only; loading a proxy DLL is never guaranteed safe",
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
