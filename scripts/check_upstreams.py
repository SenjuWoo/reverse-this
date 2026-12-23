#!/usr/bin/env python3
"""Read-only currency report for the critical compatibility boundary.

It queries official release endpoints, reports only observed installation
evidence in ``installed``, and keeps catalog/test pins, update status and
compatibility status in separate fields. It exits 0 even when upstream has
moved; this is intelligence, not a release gate.

``--catalog`` checks every tool the catalog installs instead: a newer release or
package, a repository that was archived, moved or deleted, and pins that hold a
tool back. GitHub needs a token for that many lookups: GH_TOKEN, GITHUB_TOKEN or
a signed-in gh.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "sandbox" / "installed.json"
CATALOG = ROOT / "catalog" / "tools.json"
TEST_PIN = ROOT / "requirements-test.txt"

BASELINES = {"dotnet": "10", "capstone": "5.0.9", "rea": "7.2.0", "java": "25"}
ENDPOINTS = {
    "ghidra": "https://api.github.com/repos/NationalSecurityAgency/ghidra/releases/latest",
    "ghidra-mcp": "https://api.github.com/repos/LaurieWired/GhidraMCP/releases/latest",
    "rea": "https://registry.npmjs.org/rea-agents/latest",
    "ilspy": "https://api.github.com/repos/icsharpcode/ILSpy/releases/latest",
    "ilspycmd": "https://api.nuget.org/v3-flatcontainer/ilspycmd/index.json",
    "dotnet": "https://dotnetcli.blob.core.windows.net/dotnet/release-metadata/10.0/releases.json",
    "capstone": "https://pypi.org/pypi/capstone/json",
    "java": None,
}
# REA 7.2.0 admits Ghidra 12.x >= 12.2 only: its bridge calls the four-argument
# PrototypeModel.getStorageLocations added in 12.2, and 12.1 is refused. The kit
# Ghidra 12.2 declares JDK 25 as its minimum, so 25 is the verified major.
REA_STABLE = (7, 2, 0)
REA_GHIDRA_LINE = (12, 2)
REA_JAVA_MAJOR = 25


def version_tuple(value: str | None):
    if not value:
        return None
    match = re.search(r"(\d+(?:\.\d+){0,3})", str(value))
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def compare(left: str | None, right: str | None) -> int | None:
    a, b = version_tuple(left), version_tuple(right)
    if a is None or b is None:
        return None
    width = max(len(a), len(b))
    a += (0,) * (width - len(a))
    b += (0,) * (width - len(b))
    return (a > b) - (a < b)


def update_status(current: str | None, latest: str | None) -> str:
    if not current or not latest:
        return "unverified"
    comparison = compare(current, latest)
    if comparison is None:
        return "unverified" if current != latest else "current"
    return "outdated" if comparison < 0 else "current"


def compatibility_status(component: str, observed: dict[str, str | None]) -> str:
    if component == "rea":
        rea = version_tuple(observed.get("rea"))
        ghidra = version_tuple(observed.get("ghidra"))
        if not rea:
            return "not-evaluated"
        if rea != REA_STABLE:
            # A newer published REA needs its own release notes and a real
            # bridge check; do not promote it because a number moved.
            return "unknown-version"
        if not ghidra:
            return "missing-ghidra"
        if ghidra[0] == REA_GHIDRA_LINE[0]:
            return "compatible" if ghidra[1:2] >= REA_GHIDRA_LINE[1:2] else "incompatible"
        return "unknown-ghidra"
    baseline = BASELINES.get(component)
    current = observed.get(component)
    comparison = compare(current, baseline)
    if comparison is not None and comparison < 0:
        return "below-baseline"
    return "not-evaluated"


def java_compatibility(observed: dict[str, str | None], bounds: dict[str, int | None] | None = None) -> str:
    """Report Java evidence separately from REA's authoritative doctor.

    This is not a replacement for `rea doctor`. It only checks the selected
    JDK against the bounds declared by the selected Ghidra installation.
    """
    rea = version_tuple(observed.get("rea"))
    java = version_tuple(observed.get("java"))
    if not rea or rea != REA_STABLE:
        return "not-evaluated"
    if not java:
        return "missing-java"
    if not bounds or (bounds.get("min") is None and bounds.get("max") is None):
        return "unverified-bounds"
    minimum = bounds.get("min")
    maximum = bounds.get("max")
    if minimum is not None and java[0] < minimum:
        return "outside-ghidra-bounds"
    if maximum is not None and java[0] > maximum:
        return "outside-ghidra-bounds"
    return "within-ghidra-bounds"


def _ghidra_java_bounds(root: Path) -> dict[str, int | None]:
    properties = root / "Ghidra" / "application.properties"
    if not properties.is_file():
        properties = root / "support" / "application.properties"
    bounds: dict[str, int | None] = {"min": None, "max": None}
    if not properties.is_file():
        return bounds
    try:
        text = properties.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return bounds
    for line in text.splitlines():
        match = re.match(r"^application\.java\.(min|max)\s*=\s*(\d+)", line.strip())
        if match:
            bounds[match.group(1)] = int(match.group(2))
    return bounds


def _parse_dotnet_sdks(text: str) -> list[str]:
    versions = []
    for line in text.splitlines():
        match = re.match(r"^\s*(\d+\.\d+\.\d+)\s*\[", line)
        if match:
            versions.append(match.group(1))
    return sorted(set(versions), key=lambda value: version_tuple(value) or (), reverse=True)


def _observed_dotnet_sdks() -> list[str]:
    if not shutil.which("dotnet"):
        return []
    try:
        result = subprocess.run(["dotnet", "--list-sdks"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    return _parse_dotnet_sdks(result.stdout)


def _observed_dotnet() -> str | None:
    sdks = _observed_dotnet_sdks()
    return sdks[0] if sdks else None


def _parse_java_major(text: str) -> str | None:
    match = re.search(r'version\s+"([^"]+)"', text, re.I)
    if not match:
        return None
    value = match.group(1)
    if value.startswith("1."):
        value = value[2:]
    parsed = version_tuple(value)
    return str(parsed[0]) if parsed else None


def _java_version_at(path: str) -> str | None:
    try:
        result = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if not result.stdout and not result.stderr:
        return None
    return _parse_java_major((result.stdout or "") + "\n" + (result.stderr or ""))


def _recorded_java_home() -> str | None:
    """The JDK the installer recorded; Ghidra and REA shims hard-set it."""
    if not STATE.is_file():
        return None
    try:
        home = json.loads(STATE.read_text(encoding="utf-8-sig")).get("java_home")
    except (OSError, ValueError, AttributeError):
        return None
    return home if isinstance(home, str) and home else None


def _selected_java() -> tuple[str | None, str | None]:
    """The JDK REA/Ghidra actually use: the kit-recorded JDK, else a valid JAVA_HOME, else PATH."""
    recorded = _recorded_java_home()
    if recorded:
        candidate = Path(recorded) / "bin" / ("java.exe" if os.name == "nt" else "java")
        if candidate.is_file():
            return str(candidate), "installed.json"
    home = os.environ.get("JAVA_HOME")
    if home:
        candidate = Path(home) / "bin" / ("java.exe" if os.name == "nt" else "java")
        if candidate.is_file():
            return str(candidate), "JAVA_HOME"
    path = shutil.which("java")
    return (path, "PATH") if path else (None, None)


def _java_home_version() -> str | None:
    home = os.environ.get("JAVA_HOME")
    if not home:
        return None
    candidate = Path(home) / "bin" / ("java.exe" if os.name == "nt" else "java")
    return _java_version_at(str(candidate)) if candidate.is_file() else None


def _java_evidence() -> dict[str, str | None]:
    path = shutil.which("java")
    selected, source = _selected_java()
    return {
        "path": path,
        "path_version": _java_version_at(path) if path else None,
        "home": os.environ.get("JAVA_HOME"),
        "home_version": _java_home_version(),
        "selected": selected,
        "selected_source": source,
    }


def _observed_java() -> str | None:
    selected, _ = _selected_java()
    return _java_version_at(selected) if selected else None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tool_evidence(root: Path, row: dict, state_root: str | None) -> dict[str, str]:
    """Validate one installed-tool receipt, not just its JSON version string."""
    version = str(row.get("version") or "").strip()
    if not version:
        return {"status": "malformed", "reason": "tool row has no version"}
    if state_root is not None and os.path.normcase(os.path.normpath(state_root)) != os.path.normcase(os.path.normpath(str(root))):
        return {"status": "moved", "reason": "installed.json kit_root does not match this checkout"}
    directory = row.get("dir")
    if not isinstance(directory, str) or not directory:
        return {"status": "malformed", "reason": "tool row has no dir"}
    tool_dir = (root / directory).resolve()
    try:
        tool_dir.relative_to(root.resolve())
    except ValueError:
        return {"status": "malformed", "reason": "tool dir escapes the kit root"}
    if not tool_dir.is_dir():
        return {"status": "stale", "reason": "tool dir is missing"}
    files = row.get("files")
    if not isinstance(files, dict) or not files:
        return {"status": "unverified", "reason": "tool row has no file receipt"}
    for relative, expected in files.items():
        if not isinstance(relative, str) or not isinstance(expected, str):
            return {"status": "malformed", "reason": "file receipt is malformed"}
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            return {"status": "malformed", "reason": f"receipt hash is not a complete SHA-256: {relative}"}
        candidate = (tool_dir / relative.replace("\\", "/")).resolve()
        try:
            candidate.relative_to(tool_dir)
        except ValueError:
            return {"status": "malformed", "reason": "file receipt escapes the tool dir"}
        if not candidate.is_file():
            return {"status": "stale", "reason": f"receipt file is missing: {relative}"}
        if _sha256(candidate) != expected.lower():
            return {"status": "changed", "reason": f"receipt hash differs: {relative}"}
    return {"status": "valid", "version": version, "dir": str(tool_dir)}


def probe_installed():
    """Return observed versions plus per-component evidence.

    Values are populated only from a valid installed-state receipt or a live
    runtime probe. Catalog versions and test pins are never installation proof.
    """
    values: dict[str, str | None] = {}
    evidence: dict[str, dict] = {}
    state_root = None
    state_tools: dict = {}
    if STATE.is_file():
        try:
            state = json.loads(STATE.read_text(encoding="utf-8-sig"))
            if state.get("schema") == 1 and isinstance(state.get("tools"), dict):
                state_tools = state["tools"]
                state_root = str(state.get("kit_root") or "")
            else:
                for component in ("ghidra", "rea", "ilspy", "ilspycmd", "capstone"):
                    evidence[component] = {"status": "malformed", "reason": "installed.json schema is not 1"}
        except (OSError, ValueError) as exc:
            for component in ("ghidra", "rea", "ilspy", "ilspycmd", "capstone"):
                evidence[component] = {"status": "malformed", "reason": str(exc)}
    else:
        for component in ("ghidra", "rea", "ilspy", "ilspycmd", "capstone"):
            evidence[component] = {"status": "missing", "reason": "sandbox/installed.json is absent"}
    for component in ("ghidra", "rea", "ilspy", "ilspycmd", "capstone"):
        row = state_tools.get(component)
        if row is None:
            evidence.setdefault(component, {"status": "missing", "reason": "no installed tool row"})
            continue
        if not isinstance(row, dict):
            evidence[component] = {"status": "malformed", "reason": "tool row is not an object"}
            continue
        result = _tool_evidence(ROOT, row, state_root)
        evidence[component] = result
        if result["status"] == "valid":
            values[component] = result["version"]

    if evidence.get("ghidra", {}).get("status") == "valid":
        ghidra_dir = Path(evidence["ghidra"]["dir"])
        evidence["ghidra"]["java_bounds"] = _ghidra_java_bounds(ghidra_dir)

    sdks = _observed_dotnet_sdks()
    if sdks:
        values["dotnet"] = sdks[0]
        evidence["dotnet"] = {"status": "probed", "sdk_versions": sdks}
    else:
        evidence["dotnet"] = {"status": "missing", "reason": "dotnet --list-sdks unavailable"}
    java = _observed_java()
    java_evidence = _java_evidence()
    if java:
        values["java"] = java
        evidence["java"] = {"status": "probed", **java_evidence}
    else:
        evidence["java"] = {"status": "missing", "reason": "java -version unavailable", **java_evidence}
    return values, evidence


def load_current():
    return probe_installed()[0]


def _catalog_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    if CATALOG.is_file():
        try:
            catalog = json.loads(CATALOG.read_text(encoding="utf-8-sig"))
            for row in catalog.get("tools", []):
                if row.get("id") == "rea" and row.get("package_version"):
                    pins["rea"] = str(row["package_version"])
        except (OSError, ValueError):
            pass
    if TEST_PIN.is_file():
        match = re.search(r"^capstone==([^\s]+)", TEST_PIN.read_text(encoding="utf-8-sig"), re.M)
        if match:
            pins["capstone"] = match.group(1)
    return pins


def fetch_latest(component: str, timeout: float = 8.0) -> str | None:
    endpoint = ENDPOINTS.get(component)
    if not endpoint:
        return None
    request = urllib.request.Request(endpoint, headers={"User-Agent": "reverse-this-currency"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if component in {"ghidra", "ghidra-mcp", "ilspy"}:
        return str(payload.get("tag_name") or "")
    if component == "rea":
        return str(payload.get("version") or "")
    if component == "ilspycmd":
        versions = payload.get("versions") or []
        return str(versions[-1]) if versions else ""
    if component == "dotnet":
        releases = payload.get("releases") or []
        return str(releases[0].get("release-version") or "") if releases else ""
    if component == "capstone":
        return str((payload.get("info") or {}).get("version") or "")
    return None


def _github_token() -> str | None:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token or not shutil.which("gh"):
        return token
    found = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20)
    return found.stdout.strip() or None


def fetch_repositories(repos: list[str], timeout: float = 30.0) -> dict[str, dict | None]:
    """Archived state, current name and releases of many repositories in one GraphQL request each 40."""
    token = _github_token()
    if not token:
        raise RuntimeError("no GitHub token (GH_TOKEN, GITHUB_TOKEN or gh auth login)")
    found: dict[str, dict | None] = {}
    for at in range(0, len(repos), 40):
        batch = repos[at:at + 40]
        fields = "nameWithOwner isArchived latestRelease{tagName} releases(first:5,orderBy:{field:CREATED_AT,direction:DESC}){nodes{tagName}}"
        query = "{" + " ".join(
            "r%d:repository(owner:%s,name:%s){%s}" % (i, *(json.dumps(p) for p in repo.split("/", 1)), fields)
            for i, repo in enumerate(batch)) + "}"
        request = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": query}).encode("utf-8"),
                                         {"Authorization": "bearer " + token, "User-Agent": "reverse-this-currency"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8")).get("data") or {}
        found.update({repo: data.get("r%d" % i) for i, repo in enumerate(batch)})
    return found


def fetch_package(tool: dict, timeout: float = 20.0) -> str | None:
    name, method = tool["package"], tool["method"]
    url = {"pip-venv": f"https://pypi.org/pypi/{name}/json", "npm-tool": f"https://registry.npmjs.org/{name}/latest",
           "dotnet-tool": f"https://api.nuget.org/v3-flatcontainer/{name.lower()}/index.json"}[method]
    request = urllib.request.Request(url, headers={"User-Agent": "reverse-this-currency"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        doc = json.loads(response.read().decode("utf-8"))
    if method == "dotnet-tool":
        return next((v for v in reversed(doc["versions"]) if "-" not in v), None)
    return doc["info"]["version"] if method == "pip-venv" else doc["version"]


def catalog_report(repositories=fetch_repositories, package=fetch_package) -> dict:
    """What moved upstream under every catalog entry; only rows that need a look are listed."""
    tools = json.loads(CATALOG.read_text(encoding="utf-8-sig")).get("tools", [])
    try:
        installed = json.loads(STATE.read_text(encoding="utf-8-sig")).get("tools") or {}
    except (OSError, ValueError):
        installed = {}
    rows, unverified = [], []

    def add(tool, status, **more):
        rows.append({"id": tool["id"], "status": status, **more})

    try:
        repos = repositories(sorted({t["repo"] for t in tools if t.get("repo")}))
    except Exception as exc:  # noqa: BLE001 - network failure is a reported state
        repos, unverified = {}, [f"github: {type(exc).__name__}: {exc}"]
    packages = [t for t in tools if t["method"] in ("pip-venv", "npm-tool", "dotnet-tool")]
    with ThreadPoolExecutor(8) as pool:
        futures = {t["id"]: pool.submit(package, t) for t in packages}
    checked = 0
    for tool in tools:
        have = (installed.get(tool["id"]) or {}).get("version") if isinstance(installed.get(tool["id"]), dict) else None
        if tool["id"] in futures:
            try:
                latest = futures[tool["id"]].result()
            except Exception as exc:  # noqa: BLE001
                unverified.append(f"{tool['id']}: {type(exc).__name__}: {exc}")
                continue
            checked += 1
            pin = tool.get("package_version")
            if pin and update_status(pin, latest) == "outdated":
                add(tool, "pin-behind", pin=pin, latest=latest, installed=have)
            elif have and update_status(have, latest) == "outdated":
                add(tool, "outdated", installed=have, latest=latest)
        elif tool.get("repo") and tool["repo"] in repos:
            checked += 1
            repo = repos[tool["repo"]]
            if repo is None:
                add(tool, "repository-gone", repo=tool["repo"])
                continue
            if repo["nameWithOwner"].lower() != tool["repo"].lower():
                add(tool, "repository-moved", repo=tool["repo"], now=repo["nameWithOwner"])
            if repo["isArchived"]:
                add(tool, "archived-upstream", repo=tool["repo"])
            latest = (repo.get("latestRelease") or {}).get("tagName")
            newest = [n["tagName"] for n in (repo.get("releases") or {}).get("nodes") or []]
            pin = tool.get("release")
            # A tag without a version in it (experimental-latest) moves by itself and is never behind.
            if pin and newest and pin != newest[0] and re.search(r"\d", pin):
                add(tool, "pin-behind", pin=pin, latest=newest[0], installed=have)
            elif not pin and have and latest and tool["method"] != "github-archive" and have.lstrip("v") != latest.lstrip("v"):
                add(tool, "outdated", installed=have, latest=latest)
    return {"checked": checked, "of": len(tools), "attention": rows, "unverified": unverified,
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def report(timeout: float = 8.0, fetcher=fetch_latest, offline: bool = False):
    current, evidence = probe_installed()
    pins = _catalog_pins()
    rows = []
    for component in ENDPOINTS:
        error = None
        malformed = False
        if ENDPOINTS[component] is None:
            latest = None
        elif offline:
            latest, error = None, "offline mode"
        else:
            try:
                latest = fetcher(component, timeout)
            except (ValueError, KeyError, TypeError) as exc:
                latest, error, malformed = None, str(exc), True
            except Exception as exc:  # noqa: BLE001 - network failure is a reported state
                latest, error = None, str(exc)
        if offline:
            update = "offline"
        elif malformed:
            update = "malformed-response"
        elif error:
            update = "network-unavailable"
        elif ENDPOINTS[component] is None:
            update = "not-checked"
        else:
            update = update_status(current.get(component), latest)
        rows.append({
            "component": component,
            "installed": current.get(component),
            "baseline": BASELINES.get(component),
            "catalog_pin": pins.get(component),
            "latest": latest,
            "update": update,
            "compatibility": compatibility_status(component, current),
            "install_evidence": evidence.get(component),
            "java_compatibility": java_compatibility(current, evidence.get("ghidra", {}).get("java_bounds")) if component == "rea" else None,
            "java_evidence": evidence.get("java"),
            "ghidra_java_bounds": evidence.get("ghidra", {}).get("java_bounds"),
            "dotnet_sdks": evidence.get("dotnet", {}).get("sdk_versions"),
            "evidence": "official release endpoint" if latest else "unavailable",
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "error": error,
        })
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--catalog", action="store_true", help="check every tool in the catalog for newer, archived or moved upstreams")
    parser.add_argument("--timeout", type=float, default=8.0)
    args = parser.parse_args(argv)
    if args.catalog:
        doc = catalog_report()
        if args.json:
            print(json.dumps(doc, indent=2))
        else:
            print(f"checked {doc['checked']} of {doc['of']} catalog tools; {len(doc['attention'])} need a look")
            for row in doc["attention"]:
                print("  " + "  ".join(f"{k}={v}" if k not in ("id", "status") else str(v) for k, v in row.items() if v is not None))
            for line in doc["unverified"]:
                print("  not checked: " + line)
        return 0
    rows = report(args.timeout, offline=args.offline)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"{'component':12} {'installed':12} {'baseline':10} {'latest':12} {'update':14} compatibility")
        for row in rows:
            print(f"{row['component']:12} {row['installed'] or '-'!s:12} {row['baseline'] or '-'!s:10} "
                  f"{row['latest'] or '-'!s:12} {row['update']:14} {row['compatibility']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
