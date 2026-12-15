"""The verify command is the single gate: its table covers every suite and it reports failures."""
import importlib.util, json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("verify", ROOT / "scripts/verify.py")
verify = importlib.util.module_from_spec(spec); spec.loader.exec_module(verify)


class VerifyTests(unittest.TestCase):
    def test_table_covers_every_suite_and_names_real_files(self):
        listed = {suite[2] for suite in verify.SUITES}
        on_disk = {"tests/" + path.name for path in (ROOT / "tests").glob("test_*.p*") if path.suffix in (".py", ".ps1")}
        self.assertEqual(on_disk - listed, set(), "suite files missing from scripts/verify.py SUITES")
        for path in listed:
            self.assertTrue((ROOT / path).is_file(), path)
        names = [suite[0] for suite in verify.SUITES]
        self.assertEqual(len(names), len(set(names)))

    def test_ci_runs_the_table_not_its_own_list(self):
        for workflow in ("ci.yml", "maintenance.yml"):
            text = (ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
            self.assertIn("scripts/verify.py", text, workflow)
            self.assertNotRegex(text, r"(?m)^\s*(?:run: )?(?:python|\./)\s*tests/test_", workflow + " lists a suite by hand")

    def test_failure_is_reported_with_check_file_and_cause(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.py"
            bad.write_text("import sys\nprint('setup fine')\nprint('AssertionError: 2 != 3')\nprint('-' * 70)\nsys.exit(1)\n", encoding="utf-8")
            good = Path(folder) / "good.py"
            good.write_text("print('ok')\n", encoding="utf-8")
            saved = verify.SUITES
            verify.SUITES = [("bad", "py", str(bad), [], {"quick"}), ("good", "py", str(good), [], {"quick"})]
            try:
                report = verify.verify(quick=True)
            finally:
                verify.SUITES = saved
        self.assertFalse(report["ok"])
        self.assertEqual(report["passed"], 1)
        self.assertEqual([failure["check"] for failure in report["failures"]], ["bad"])
        self.assertEqual(report["failures"][0]["cause"], "AssertionError: 2 != 3")
        self.assertIn("setup fine", Path(report["failures"][0]["log"]).read_text(encoding="utf-8"))

    def test_a_missing_tool_is_skipped_with_its_reason_not_passed(self):
        with tempfile.TemporaryDirectory() as folder:
            absent = Path(folder) / "absent.py"
            absent.write_text("import sys\nprint('SKIP: analyzer is not installed')\nsys.exit(77)\n", encoding="utf-8")
            saved = verify.SUITES
            verify.SUITES = [("absent", "py", str(absent), [], {"quick"})]
            try:
                report = verify.verify(quick=True)
            finally:
                verify.SUITES = saved
        self.assertTrue(report["ok"])
        self.assertEqual((report["passed"], report["skipped"]), (0, ["absent"]))
        self.assertEqual(report["checks"][0]["cause"], "SKIP: analyzer is not installed")

    def test_ci_prints_the_failed_output_because_its_temp_folder_is_lost(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.py"
            bad.write_text("import sys\nprint('only-in-the-full-log')\nsys.exit(1)\n", encoding="utf-8")
            code = ("import importlib.util,sys;s=importlib.util.spec_from_file_location('v',r'%s');v=importlib.util.module_from_spec(s);"
                    "s.loader.exec_module(v);v.SUITES=[('bad','py',r'%s',[],{'quick'})];sys.exit(v.main(['--quick']))" % (ROOT / "scripts/verify.py", bad))
            import os
            done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ, CI="true"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("only-in-the-full-log", done.stdout)

    def test_unknown_check_is_a_usage_error_that_lists_the_checks(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts/verify.py"), "--only", "nope"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("unknown check nope", done.stderr)
        self.assertIn("triage", done.stderr)

    def test_windows_powershell_children_do_not_inherit_a_powershell_7_module_path(self):
        parent = {"PATH": "x", "PSModulePath": r"C:\Users\u\Documents\PowerShell\Modules;C:\WINDOWS\system32\WindowsPowerShell\v1.0\Modules"}
        self.assertNotIn("PSModulePath", verify.child_environment(r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe", parent))
        self.assertEqual(verify.child_environment(r"C:\Program Files\PowerShell\7\pwsh.exe", parent)["PSModulePath"], parent["PSModulePath"])
        self.assertEqual(verify.child_environment(None, parent), parent)
        lint = (ROOT / "scripts/lint.py").read_text(encoding="utf-8")
        self.assertIn("PSMODULEPATH", lint, "lint.py must drop the inherited module path for powershell.exe too")

    def test_json_mode_is_one_document(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts/verify.py"), "--only", "encyclopedia", "--json"], capture_output=True, text=True)
        report = json.loads(done.stdout)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual((report["ok"], report["failures"], report["passed"]), (True, [], 1))


if __name__ == "__main__":
    unittest.main()
