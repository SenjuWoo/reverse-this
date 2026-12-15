#!/usr/bin/env python3
"""Static analysis for the kit's own source: ruff for Python, PSScriptAnalyzer for PowerShell.

    python scripts/lint.py python        # ruff check with ruff.toml
    python scripts/lint.py powershell    # Invoke-ScriptAnalyzer with PSScriptAnalyzerSettings.psd1

Exit 0 clean, 1 findings, 77 when the analyzer is not available on this machine (verify.py
reports that as skipped, with the reason). Set RT_LINT_REQUIRED=1 (CI does) to turn a missing
analyzer into a failure instead. ruff is looked up as `python -m ruff`, then `ruff`, then
`uvx ruff`; PSScriptAnalyzer must be an installed module of the PowerShell host (PSHOST, else
powershell.exe on Windows and pwsh elsewhere).

Standard library only. Source checkout only: it is not part of the product ZIP.
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
UNAVAILABLE = 77


def _missing(message: str) -> int:
    print("SKIP: " + message, flush=True)
    if os.environ.get("RT_LINT_REQUIRED") == "1":
        print("ERROR: RT_LINT_REQUIRED=1 and the analyzer is missing")
        return 1
    return UNAVAILABLE


def _tracked(*patterns: str) -> list[str]:
    done = subprocess.run(["git", "ls-files", *patterns], cwd=str(ROOT), capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError("git ls-files failed: " + done.stderr.strip())
    return [line for line in done.stdout.splitlines() if line.strip()]


def ruff_command() -> list[str] | None:
    probe = subprocess.run([sys.executable, "-m", "ruff", "--version"], capture_output=True, text=True)
    if probe.returncode == 0:
        return [sys.executable, "-m", "ruff"]
    for name in ("ruff", "uvx"):
        found = shutil.which(name)
        if found:
            return [found] if name == "ruff" else [found, "ruff"]
    return None


def lint_python() -> int:
    command = ruff_command()
    if not command:
        return _missing("ruff is not installed (pip install -r requirements-test.txt, or install uv)")
    version = subprocess.run([*command, "--version"], capture_output=True, text=True).stdout.strip()
    print("analyzer: " + version, flush=True)
    # --no-cache keeps a .ruff_cache folder out of the checkout; the config is the repo's own.
    done = subprocess.run([*command, "check", "--no-cache", "--config", str(ROOT / "ruff.toml"),
                           "--output-format", "concise", "."], cwd=str(ROOT))
    return 0 if done.returncode == 0 else 1


# One PowerShell process analyses every file (file|settings pairs, one per line, in
# RT_LINT_FILES); each finding is one line, and the exit code is 0 clean, 1 findings, 77 module
# missing. The script travels as -EncodedCommand so no quoting rule touches it.
PS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$module = Get-Module -ListAvailable PSScriptAnalyzer | Sort-Object Version -Descending | Select-Object -First 1
if (-not $module) { exit 77 }
Import-Module $module.Path
Write-Output ('analyzer: PSScriptAnalyzer ' + $module.Version + ' on PowerShell ' + $PSVersionTable.PSVersion)
$count = 0
foreach ($pair in ($env:RT_LINT_FILES -split "`n" | Where-Object { $_ })) {
    $file, $settings = $pair -split '\|', 2
    foreach ($finding in @(Invoke-ScriptAnalyzer -Path $file -Settings $settings)) {
        $count++
        Write-Output ('{0}:{1}:{2}: {3} {4}' -f $file, $finding.Line, $finding.Column, $finding.RuleName, ($finding.Message -replace '\s+', ' '))
    }
}
Write-Output ('{0} finding(s)' -f $count)
if ($count) { exit 1 }
exit 0
"""


def lint_powershell() -> int:
    name = os.environ.get("PSHOST") or ("powershell.exe" if os.name == "nt" else "pwsh")
    host = shutil.which(name)
    if not host:
        return _missing("no PowerShell host (%s) on this machine" % name)
    pairs = []
    for path in _tracked("*.ps1", "*.psm1"):
        settings = ROOT / ("tests/PSScriptAnalyzerSettings.psd1" if path.startswith("tests/") else "PSScriptAnalyzerSettings.psd1")
        pairs.append("%s|%s" % (ROOT / path, settings))
    encoded = base64.b64encode(PS_SCRIPT.encode("utf-16-le")).decode("ascii")
    environment = dict(os.environ, RT_LINT_FILES=chr(10).join(pairs))
    if PureWindowsPath(host).name.lower() == "powershell.exe":
        # Started from PowerShell 7, 5.1 inherits 7's module folders and misses its own
        # CurrentUser PSScriptAnalyzer; without the variable it rebuilds its default path.
        for key in [k for k in environment if k.upper() == "PSMODULEPATH"]:
            del environment[key]
    done = subprocess.run([host, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-EncodedCommand", encoded], cwd=str(ROOT), env=environment, stdin=subprocess.DEVNULL)
    if done.returncode == UNAVAILABLE:
        return _missing("PSScriptAnalyzer is not installed for %s (Install-Module PSScriptAnalyzer -Scope CurrentUser)" % name)
    return 0 if done.returncode == 0 else 1


def main(argv: list[str]) -> int:
    targets = {"python": lint_python, "powershell": lint_powershell}
    if len(argv) != 1 or argv[0] not in targets:
        print(__doc__.strip())
        return 2
    return targets[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
