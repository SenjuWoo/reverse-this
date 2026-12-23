# Offline tests for the read-only upstream currency report.
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_upstreams


class CurrencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "sandbox" / "installed.json"
        self.catalog = self.root / "catalog" / "tools.json"
        self.pin = self.root / "requirements-test.txt"
        self.patches = [
            mock.patch.object(check_upstreams, "ROOT", self.root),
            mock.patch.object(check_upstreams, "STATE", self.state),
            mock.patch.object(check_upstreams, "CATALOG", self.catalog),
            mock.patch.object(check_upstreams, "TEST_PIN", self.pin),
            mock.patch.object(check_upstreams, "_observed_dotnet_sdks", return_value=[]),
            mock.patch.object(check_upstreams, "_observed_java", return_value=None),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def write_state(self, tools, kit_root=None, schema=1):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text(json.dumps({
            "schema": schema,
            "kit_root": str(kit_root if kit_root is not None else self.root),
            "tools": tools,
        }), encoding="utf-8")

    def receipt_tool(self, relative="sandbox/tools/rea/bin/rea", version="6.8.0"):
        payload = self.root / relative
        payload.parent.mkdir(parents=True, exist_ok=True)
        payload.write_bytes(b"probe")
        digest = hashlib.sha256(payload.read_bytes()).hexdigest()
        return {
            "version": version,
            "dir": "sandbox/tools/rea",
            "files": {"bin/rea": digest},
        }

    def test_missing_state_does_not_claim_installed_tools(self):
        values, evidence = check_upstreams.probe_installed()
        self.assertNotIn("rea", values)
        self.assertEqual(evidence["rea"]["status"], "missing")

    def test_empty_or_malformed_state_is_not_installed(self):
        self.state.parent.mkdir(parents=True)
        self.state.write_text("{", encoding="utf-8")
        values, evidence = check_upstreams.probe_installed()
        self.assertNotIn("rea", values)
        self.assertEqual(evidence["rea"]["status"], "malformed")

    def test_valid_receipt_is_observed(self):
        self.write_state({"rea": self.receipt_tool()})
        values, evidence = check_upstreams.probe_installed()
        self.assertEqual(values["rea"], "6.8.0")
        self.assertEqual(evidence["rea"]["status"], "valid")


    def test_selected_java_prefers_the_kit_recorded_jdk_over_caller_java_home(self):
        # The Ghidra and REA shims hard-set the JDK recorded in installed.json, so
        # the report must describe that JDK, not the caller's JAVA_HOME.
        with tempfile.TemporaryDirectory() as td:
            kit_jdk, caller_jdk = Path(td) / "kit-jdk", Path(td) / "caller-jdk"
            for home in (kit_jdk, caller_jdk):
                exe = home / "bin" / ("java.exe" if os.name == "nt" else "java")
                exe.parent.mkdir(parents=True)
                exe.write_text("", encoding="utf-8")
            self.state.parent.mkdir(parents=True, exist_ok=True)
            self.state.write_text(json.dumps({"schema": 1, "kit_root": str(self.root), "java_home": str(kit_jdk), "tools": {}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"JAVA_HOME": str(caller_jdk)}):
                selected, source = check_upstreams._selected_java()
                self.assertEqual((Path(selected).parent.parent, source), (kit_jdk, "installed.json"))
            self.state.write_text(json.dumps({"schema": 1, "java_home": str(Path(td) / "gone"), "tools": {}}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"JAVA_HOME": str(caller_jdk)}):
                self.assertEqual(check_upstreams._selected_java()[1], "JAVA_HOME")

    def test_selected_java_prefers_a_valid_java_home_over_mismatched_path(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            java = home / "bin" / ("java.exe" if os.name == "nt" else "java")
            java.parent.mkdir()
            java.write_text("", encoding="utf-8")
            with mock.patch.dict(os.environ, {"JAVA_HOME": str(home)}),                  mock.patch.object(shutil, "which", return_value="C:/other/java.exe"),                  mock.patch.object(check_upstreams, "_java_version_at", side_effect=lambda p: "21" if str(p) == str(java) else "25"):
                self.assertEqual(check_upstreams._selected_java(), (str(java), "JAVA_HOME"))
                evidence = check_upstreams._java_evidence()
                self.assertEqual(evidence["path_version"], "25")
                self.assertEqual(evidence["home_version"], "21")
                self.assertEqual(evidence["selected_source"], "JAVA_HOME")

    def test_empty_malformed_and_escaping_digests_are_never_valid(self):
        for bad in ("", "abc", "0" * 63, "g" * 64):
            tool = self.receipt_tool()
            tool["files"]["bin/rea"] = bad
            self.write_state({"rea": tool})
            values, evidence = check_upstreams.probe_installed()
            self.assertNotIn("rea", values, bad)
            self.assertEqual(evidence["rea"]["status"], "malformed", bad)

        tool = self.receipt_tool()
        tool["files"] = {"../outside": "0" * 64}
        self.write_state({"rea": tool})
        values, evidence = check_upstreams.probe_installed()
        self.assertNotIn("rea", values)
        self.assertEqual(evidence["rea"]["status"], "malformed")

    def test_stale_executable_and_moved_root_are_not_installed(self):
        self.write_state({"rea": self.receipt_tool(relative="sandbox/tools/rea/bin/missing")})
        values, evidence = check_upstreams.probe_installed()
        self.assertNotIn("rea", values)
        self.assertEqual(evidence["rea"]["status"], "stale")

        self.write_state({"rea": self.receipt_tool()}, kit_root=self.root / "elsewhere")
        values, evidence = check_upstreams.probe_installed()
        self.assertNotIn("rea", values)
        self.assertEqual(evidence["rea"]["status"], "moved")

    def test_catalog_and_test_pins_are_not_installed(self):
        self.catalog.parent.mkdir(parents=True)
        self.catalog.write_text(
            json.dumps({"tools": [{"id": "rea", "package_version": "6.8.0"}]}),
            encoding="utf-8",
        )
        self.pin.write_text("capstone==5.0.9\n", encoding="utf-8")
        rows = check_upstreams.report(offline=True)
        rea = next(row for row in rows if row["component"] == "rea")
        capstone = next(row for row in rows if row["component"] == "capstone")
        self.assertIsNone(rea["installed"])
        self.assertEqual(rea["catalog_pin"], "6.8.0")
        self.assertIsNone(capstone["installed"])
        self.assertEqual(capstone["catalog_pin"], "5.0.9")

    def test_dotnet_parser_handles_all_sdk_lines_and_highest_wins(self):
        self.assertEqual(check_upstreams._parse_dotnet_sdks("8.0.100 [C:\\sdk]\n"), ["8.0.100"])
        self.assertEqual(check_upstreams._parse_dotnet_sdks("10.0.100 [C:\\sdk]\n"), ["10.0.100"])
        self.assertEqual(
            check_upstreams._parse_dotnet_sdks("8.0.100 [C:\\sdk]\n10.0.100 [C:\\sdk]\n"),
            ["10.0.100", "8.0.100"],
        )
        self.assertEqual(check_upstreams._parse_dotnet_sdks("malformed output"), [])

    def test_dotnet_probe_reports_highest_sdk_not_first_line(self):
        with mock.patch.object(check_upstreams, "_observed_dotnet_sdks", return_value=["10.0.100", "8.0.100"]):
            values, evidence = check_upstreams.probe_installed()
        self.assertEqual(values["dotnet"], "10.0.100")
        self.assertEqual(evidence["dotnet"]["sdk_versions"], ["10.0.100", "8.0.100"])

    def test_the_catalog_report_lists_only_what_needs_a_look(self):
        self.catalog.parent.mkdir(parents=True, exist_ok=True)
        gh = {"method": "github-release"}
        self.catalog.write_text(json.dumps({"tools": [
            {"id": "same", "repo": "a/same", **gh}, {"id": "newer", "repo": "a/newer", **gh}, {"id": "old", "repo": "a/old", **gh},
            {"id": "gone", "repo": "a/gone", **gh}, {"id": "moved", "repo": "a/moved", **gh},
            {"id": "pinned", "repo": "a/pinned", "release": "v1", **gh}, {"id": "rolling", "repo": "a/rolling", "release": "nightly", **gh},
            {"id": "held", "method": "pip-venv", "package": "held", "package_version": "1.0"},
            {"id": "broken", "method": "npm-tool", "package": "broken"}]}), encoding="utf-8")
        self.write_state({"same": {"version": "v1"}, "newer": {"version": "v1"}, "old": {"version": "v1"}})

        def repo(name, tag="v1", archived=False):
            return {"nameWithOwner": name, "isArchived": archived, "latestRelease": {"tagName": tag}, "releases": {"nodes": [{"tagName": tag}]}}

        def package(tool):
            if tool["id"] == "broken":
                raise OSError("no route")
            return "1.1"
        found = check_upstreams.catalog_report(lambda _repos: {
            "a/same": repo("a/same"), "a/newer": repo("a/newer", "v2"), "a/old": repo("a/old", archived=True),
            "a/gone": None, "a/moved": repo("b/moved"), "a/rolling": repo("a/rolling", "v9"),
            "a/pinned": {**repo("a/pinned"), "releases": {"nodes": [{"tagName": "v2"}, {"tagName": "v1"}]}}}, package)
        self.assertEqual({r["id"]: r["status"] for r in found["attention"]},
                         {"newer": "outdated", "old": "archived-upstream", "gone": "repository-gone", "moved": "repository-moved", "held": "pin-behind",
                          "pinned": "pin-behind"})
        self.assertEqual((found["checked"], len(found["unverified"])), (8, 1))

        def offline(_repos):
            raise RuntimeError("no GitHub token")
        self.assertIn("no GitHub token", check_upstreams.catalog_report(offline, package)["unverified"][0])

    def test_offline_has_its_own_state(self):
        rows = check_upstreams.report(offline=True)
        self.assertTrue(all(row["update"] == "offline" for row in rows))
        self.assertTrue(all(row["latest"] is None for row in rows))

    def test_network_failure_is_not_offline(self):
        def broken(*_args):
            raise OSError("offline")
        rows = check_upstreams.report(fetcher=broken)
        checked = [row for row in rows if check_upstreams.ENDPOINTS[row["component"]]]
        self.assertTrue(all(row["update"] == "network-unavailable" for row in checked))
        self.assertTrue(all(row["error"] for row in checked))

    def test_malformed_response_is_explicit(self):
        def malformed(*_args):
            raise ValueError("bad json")
        rows = check_upstreams.report(fetcher=malformed)
        checked = [row for row in rows if check_upstreams.ENDPOINTS[row["component"]]]
        self.assertTrue(all(row["update"] == "malformed-response" for row in checked))

    def test_compatibility_uses_published_stable_range(self):
        cases = [
            # REA 7.2.0 admits Ghidra 12.x >= 12.2; 12.1 is refused outright.
            ({"rea": "7.2.0", "ghidra": "12.2"}, "compatible"),
            ({"rea": "7.2.0", "ghidra": "12.3"}, "compatible"),
            ({"rea": "7.2.0", "ghidra": "12.1.4"}, "incompatible"),
            ({"rea": "7.2.0", "ghidra": "12.0.3"}, "incompatible"),
            ({"rea": "7.2.0", "ghidra": None}, "missing-ghidra"),
            ({"rea": "7.2.0", "ghidra": "11.4"}, "unknown-ghidra"),
            ({"rea": "6.8.0", "ghidra": "12.2"}, "unknown-version"),
            ({"rea": "7.1.0", "ghidra": "12.2"}, "unknown-version"),
            ({"rea": "7.3.0", "ghidra": "12.2"}, "unknown-version"),
            ({"rea": None, "ghidra": "12.1"}, "not-evaluated"),
        ]
        for observed, expected in cases:
            self.assertEqual(check_upstreams.compatibility_status("rea", observed), expected, observed)
        self.assertEqual(check_upstreams.java_compatibility(
            {"rea": "7.2.0", "java": "21"}, {"min": 21, "max": None}), "within-ghidra-bounds")
        self.assertEqual(check_upstreams.java_compatibility(
            {"rea": "7.2.0", "java": "25"}, {"min": 21, "max": None}), "within-ghidra-bounds")
        self.assertEqual(check_upstreams.java_compatibility(
            {"rea": "7.2.0", "java": "17"}, {"min": 21, "max": None}), "outside-ghidra-bounds")
        self.assertEqual(check_upstreams.java_compatibility(
            {"rea": "7.2.0", "java": "25"}, {"min": 21, "max": 25}), "within-ghidra-bounds")
        self.assertEqual(check_upstreams.java_compatibility(
            {"rea": "7.2.0", "java": "21"}), "unverified-bounds")
        self.assertEqual(check_upstreams.java_compatibility({"rea": "7.2.0"}), "missing-java")


if __name__ == "__main__":
    unittest.main()
