#!/usr/bin/env python3
"""Run every source check with one command and end with a `failures` list.

    python scripts/verify.py            # full gate: every suite CI runs
    python scripts/verify.py --quick    # seconds: the Python suites plus -SelfTest
    python scripts/verify.py --live     # full gate, then the installed kit (Doctor, tool smoke)
    python scripts/verify.py --only triage,catalog
    python scripts/verify.py --json     # one JSON document on stdout

Exit 0 when nothing failed, 1 when a check failed, 2 for a usage error. Each
failure names the check, its file and a one-line cause; the full output of a
failed check is kept under the system temp folder and its path is reported.
The suite table below is the single list; CI and VALIDATION.md call this file.

Standard library only. Source checkout only: it is not part of the product ZIP.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]

# name, kind (py | ps), file, extra arguments, groups
# quick = fast and offline; full = what CI requires; live = needs the installed kit.
SUITES = [
    ("catalog", "py", "tests/test_catalog.py", [], {"quick", "full"}),
    ("encyclopedia", "py", "tests/test_encyclopedia.py", [], {"quick", "full"}),
    ("triage", "py", "tests/test_triage.py", [], {"quick", "full"}),
    ("pe-recon", "py", "tests/test_pe_recon.py", [], {"quick", "full"}),
    ("aob-gen", "py", "tests/test_aob_gen.py", [], {"quick", "full"}),
    ("ghidra-mcp-up", "py", "tests/test_ghidra_mcp_up.py", [], {"quick", "full"}),
    ("upstreams", "py", "tests/test_upstreams.py", [], {"quick", "full"}),
    ("companions", "py", "tests/test_companions.py", [], {"quick", "full"}),
    ("web-api", "py", "tests/test_web_api.py", [], {"quick", "full"}),
    ("unreal-mcp", "py", "tests/test_unreal_mcp.py", [], {"quick", "full"}),
    ("clean-room", "py", "tests/test_clean_room.py", [], {"quick", "full"}),
    ("verify", "py", "tests/test_verify.py", [], {"quick", "full"}),
    ("agent-contract", "py", "tests/test_agent_contract.py", [], {"quick", "full"}),
    ("lint-python", "py", "scripts/lint.py", ["python"], {"quick", "full"}),
    ("lint-powershell", "py", "scripts/lint.py", ["powershell"], {"full"}),
    ("selftest", "ps", "Install-Modkit.ps1", ["-SelfTest"], {"quick", "full"}),
    ("plan", "ps", "Install-Modkit.ps1", ["-Plan"], {"full"}),
    ("kit-tools", "py", "tests/test_kit_tools.py", [], {"full"}),
    ("delivery", "py", "tests/test_delivery.py", [], {"full"}),
    ("installer", "ps", "tests/test_installer.ps1", [], {"full"}),
    ("isolation", "ps", "tests/test_isolation.ps1", [], {"full"}),
    ("entrypoint", "ps", "tests/test_entrypoint.ps1", [], {"full"}),
    ("dotnet", "ps", "tests/test_dotnet_prerequisite.ps1", [], {"full"}),
    ("standalone", "ps", "tests/test_standalone.ps1", [], {"full"}),
    ("maintain", "ps", "tests/test_maintain.ps1", [], {"full"}),
    ("register-maintenance", "ps", "tests/test_register_maintenance.ps1", [], {"full"}),
    ("doctor", "ps", "Install-Modkit.ps1", ["-Doctor"], {"live"}),
    ("tool-smoke", "ps", "tests/test_tool_smoke.ps1", [], {"live"}),
]

# A check exits with this code when its tool is missing on this machine (scripts/lint.py does):
# the row is reported as skipped with the check's own reason, never as passed.
UNAVAILABLE = 77

# Compiles Windows harnesses and reads System32 samples; CI has always run it on Windows only.
WINDOWS_ONLY = {"kit-tools"}

CAUSE = re.compile(r"(?i)^(?:FAIL|FAILED|ERROR)\b|\b(?:AssertionError|Error|Exception)\b[:(]|^\s*\+ CategoryInfo|not ok\b")
NOISE = re.compile(r"^\s*(?:-{5,}|={5,}|Ran \d+ tests?|FAILED \(|Traceback|File \"|At .+:\d+ char:\d+|\+ |~+\s*$)")


def one_line_cause(output: str, exit_code: int | None) -> str:
    """The most specific line a reader needs: the last error-looking line, else the last line."""
    lines = [line.rstrip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if CAUSE.search(line) and not NOISE.search(line):
            return line.strip()[:300]
    for line in reversed(lines):
        if not NOISE.search(line):
            return line.strip()[:300]
    return "exit %s with no output" % exit_code


def powershell_host(explicit: str | None) -> str | None:
    host = explicit or os.environ.get("PSHOST") or ("powershell.exe" if os.name == "nt" else "pwsh")
    return shutil.which(host)


def child_environment(host: str | None, base: dict | None = None) -> dict:
    """The environment for a check. Windows PowerShell 5.1 started from a PowerShell 7 parent
    inherits PSModulePath with 7's module folders first, and then cannot load Get-FileHash or
    find PSScriptAnalyzer. Dropping the variable lets 5.1 rebuild its own default; pwsh keeps it."""
    environment = dict(os.environ if base is None else base)
    # PureWindowsPath splits on both separators, so a Windows host path reads the same on any OS.
    if host and PureWindowsPath(host).name.lower() == "powershell.exe":
        for key in [k for k in environment if k.upper() == "PSMODULEPATH"]:
            del environment[key]
    return environment


def command_for(kind: str, path: str, extra: list[str], host: str | None) -> list[str] | None:
    if kind == "py":
        return [sys.executable, str(ROOT / path), *extra]
    if os.name != "nt" or not host:
        return None  # the installer and its suites are Windows-only
    return [host, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / path), *extra]


def run_suite(suite: tuple, host: str | None, logs: Path, timeout: float) -> dict:
    name, kind, path, extra, _ = suite
    command = None if (name in WINDOWS_ONLY and os.name != "nt") else command_for(kind, path, extra, host)
    row = {"check": name, "file": path, "status": "skipped", "exit": None, "seconds": 0.0}
    if command is None:
        row["cause"] = "Windows-only check; not runnable on this host"
        return row
    environment = dict(child_environment(host), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    if host:
        environment["PSHOST"] = host
    started = time.monotonic()
    try:
        done = subprocess.run(command, cwd=str(ROOT), env=environment, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        output, code = done.stdout.decode("utf-8", "replace"), done.returncode
    except subprocess.TimeoutExpired as exc:
        output, code = (exc.stdout or b"").decode("utf-8", "replace") + "\nERROR: timed out after %d s" % timeout, None
    except OSError as exc:
        output, code = "ERROR: could not start: %s" % exc, None
    row.update(exit=code, seconds=round(time.monotonic() - started, 2), status="passed" if code == 0 else "failed")
    if code == UNAVAILABLE:
        row.update(status="skipped", cause=one_line_cause(output, code))
    elif code != 0:
        log = logs / (name + ".log")
        log.write_text(output, encoding="utf-8")
        row.update(cause=one_line_cause(output, code), log=str(log))
    return row


def select(only: str | None, quick: bool, live: bool) -> list[tuple]:
    if only:
        wanted = [item.strip().lower() for item in only.split(",") if item.strip()]
        known = {suite[0] for suite in SUITES}
        unknown = [item for item in wanted if item not in known]
        if unknown:
            raise ValueError("unknown check %s. Checks: %s. Example: python scripts/verify.py --only triage,catalog"
                             % (", ".join(unknown), ", ".join(sorted(known))))
        return [suite for suite in SUITES if suite[0] in wanted]
    groups = {"quick"} if quick else {"quick", "full"}
    if live:
        groups.add("live")
    return [suite for suite in SUITES if suite[4] & groups]


def verify(only: str | None = None, quick: bool = False, live: bool = False, pshost: str | None = None,
           jobs: int = 4, timeout: float = 900, progress=None) -> dict:
    suites = select(only, quick, live)
    host = powershell_host(pshost)
    logs = Path(tempfile.gettempdir()) / "reverse-this-verify"
    logs.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    rows: dict[str, dict] = {}

    def finish(suite: tuple) -> None:
        row = run_suite(suite, host, logs, timeout)
        rows[suite[0]] = row
        if progress:
            progress(row)

    # Python suites are independent processes on temp folders; the PowerShell suites
    # share installer fixtures and the live kit lock, so they run one after another.
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        list(pool.map(finish, [suite for suite in suites if suite[1] == "py"]))
    for suite in suites:
        if suite[1] != "py":
            finish(suite)
    ordered = [rows[suite[0]] for suite in suites]
    failures = [{"check": row["check"], "file": row["file"], "cause": row["cause"], "log": row.get("log")}
                for row in ordered if row["status"] == "failed"]
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), text=True,
                                         stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    return {
        "schema": 1,
        "version": (ROOT / "VERSION").read_text(encoding="utf-8-sig").strip(),
        "commit": commit,
        "mode": "only" if only else "quick" if quick else "live" if live else "full",
        "powershell": host,
        "ok": not failures,
        "seconds": round(time.monotonic() - started, 2),
        "passed": sum(row["status"] == "passed" for row in ordered),
        "skipped": [row["check"] for row in ordered if row["status"] == "skipped"],
        "checks": ordered,
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verify", description=__doc__.split("\n\n")[0])
    parser.add_argument("--quick", action="store_true", help="fast offline subset for iterating")
    parser.add_argument("--live", action="store_true", help="also check the installed kit (Doctor, tool smoke)")
    parser.add_argument("--only", help="comma-separated check names")
    parser.add_argument("--list", action="store_true", help="print the check names and exit")
    parser.add_argument("--json", action="store_true", help="one JSON document on stdout")
    parser.add_argument("--verbose", action="store_true", help="print the full output of each failed check (always on when CI is set)")
    parser.add_argument("--pshost", help="PowerShell host for the Windows suites (default: PSHOST, then powershell.exe)")
    parser.add_argument("--jobs", type=int, default=4, help="parallel Python suites (default 4)")
    parser.add_argument("--timeout", type=float, default=900, help="seconds allowed per check (default 900)")
    args = parser.parse_args(argv)
    if args.list:
        for name, _kind, path, extra, groups in SUITES:
            print("%-22s %-5s %s %s" % (name, ",".join(sorted(groups)), path, " ".join(extra)))
        return 0

    def progress(row: dict) -> None:
        if not args.json:
            reason = "  " + row["cause"] if row["status"] == "skipped" and row.get("cause") else ""
            print("%-7s %-22s %6.1fs%s" % (row["status"].upper(), row["check"], row["seconds"], reason), flush=True)

    try:
        report = verify(args.only, args.quick, args.live, args.pshost, args.jobs, args.timeout, progress)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("%s: %d passed, %d failed, %d skipped in %.1fs" % (
            "OK" if report["ok"] else "FAILED", report["passed"], len(report["failures"]), len(report["skipped"]), report["seconds"]))
        print("failures: %s" % ("none" if report["ok"] else ""))
        for failure in report["failures"]:
            print("  %s (%s): %s\n    log: %s" % (failure["check"], failure["file"], failure["cause"], failure["log"]))
        if args.verbose or os.environ.get("CI"):
            # A CI runner's temp folder is gone after the job, so the evidence goes in the job log.
            for failure in report["failures"]:
                print("\n===== %s =====\n%s" % (failure["check"], Path(failure["log"]).read_text(encoding="utf-8")), flush=True)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
