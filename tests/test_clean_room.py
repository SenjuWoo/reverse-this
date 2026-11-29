"""Contract tests for the optional Craft Anything clean-room integration."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CleanRoomTests(unittest.TestCase):
    def setUp(self):
        catalog = json.loads((ROOT / "catalog" / "tools.json").read_text(encoding="utf-8-sig"))
        self.catalog = catalog
        self.tool = next(t for t in catalog["tools"] if t["id"] == "craft-anything")
        self.guide = (ROOT / "docs" / "clean-room.md").read_text(encoding="utf-8")

    def test_catalog_installs_the_portable_windows_release(self):
        self.assertEqual(self.tool["method"], "github-release")
        self.assertEqual(self.tool["repo"], "storytold/craft-anything")
        self.assertNotIn("unpack", self.tool)
        pattern = re.compile(self.tool["asset_pattern"])
        self.assertTrue(pattern.search("craft-anything-0.6.1-windows-x64-portable.zip"))
        self.assertTrue(pattern.search("craft-anything-1.2.3-windows-x64-portable.zip"))
        for other in (
            "craft-anything-0.6.1-windows-arm64-portable.zip",
            "craft-anything-0.6.1-windows-x64.msi",
            "craft-anything-0.6.1-linux-x86_64.AppImage",
            "SHA256SUMS.txt",
        ):
            self.assertIsNone(pattern.search(other))

    def test_both_entrypoints_have_unique_shims(self):
        self.assertEqual(
            self.tool["shims"],
            [
                {"name": "craft-anything", "exe_glob": "craft-anything.exe"},
                {"name": "craft-anything-cli", "exe_glob": "craft-anything-cli.exe"},
            ],
        )
        names = [s["name"] for t in self.catalog["tools"] for s in t.get("shims", [])]
        for name in ("craft-anything", "craft-anything-cli"):
            self.assertEqual(names.count(name), 1, name)

    def test_fixture_pins_the_windows_x64_portable_asset(self):
        fixture = json.loads(
            (ROOT / "catalog" / "asset-pattern-fixtures.json").read_text(encoding="utf-8-sig")
        )["craft-anything"]
        hits = [name for name in fixture["assets"] if re.search(self.tool["asset_pattern"], name)]
        self.assertEqual(hits, [fixture["expect"]])

    def test_route_keeps_agents_and_registration_out_of_the_installer(self):
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        coverage = (ROOT / "docs" / "coverage.md").read_text(encoding="utf-8")
        self.assertIn("craft-anything-cli.cmd mcp", agents)
        self.assertIn("docs/clean-room.md", agents)
        self.assertIn("`craft-anything` (catalog, optional)", coverage)
        for needle in (
            "Install-Modkit.ps1 -Only craft-anything",
            "portable.txt",
            "CraftAnythingData",
            "2025-06-18",
            "tools/list",
            "108",
            "Clean room",
            "clean-room",
            "copy a target's code",
        ):
            self.assertIn(needle, self.guide)
        self.assertIn("registration is the user's call", self.guide.lower())

    def test_doc_does_not_promise_client_registration_at_install(self):
        job = self.tool["job"].lower()
        self.assertIn("no client registration at install time", job)
        self.assertNotIn("setup --client", job)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
