"""Catalog contract. Stdlib only. Run: python tests/test_catalog.py"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = {
    "github-release",
    "github-files",
    "renderdoc-stable-zip",
    "dotnet-tool",
    "pip-venv",
    "npm-tool",
    "github-archive",
    "virtualltek-portable",
    "local-script",
}
UNPACK = {None, "7z", "msi-admin", "nsis-app64", "raw"}


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def one_match(names, pattern):
    hits = [name for name in names if re.search(pattern, name)]
    return hits


DATED_RECORDS = {"CHANGELOG.md", "PLAN.md", "VALIDATION.md", "AUDIT.md"}


def current_docs():
    """Markdown an agent reads as current guidance. Dated records (changelog, plan,
    validation and audit evidence) quote old paths on purpose, and docs/superpowers
    holds local, ignored working plans; none of those is checked."""
    paths = list(ROOT.glob("*.md"))
    for folder in ("docs", "encyclopedia", "kit", "skills"):
        paths += (ROOT / folder).rglob("*.md")
    return [p for p in paths if p.name not in DATED_RECORDS and "superpowers" not in p.relative_to(ROOT).parts]


def doc_integrity_errors():
    """Renames and bulk rewrites must not leave dangling references or broken tables."""
    errors = []
    for path in current_docs():
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            if line.startswith("||"):
                errors.append("{0}:{1} table row starts with || (renders as a broken row)".format(rel, number))
        for match in re.finditer(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            target = match.group(1)
            if not target.startswith(("http://", "https://", "mailto:")) and not (path.parent / target).exists():
                errors.append("{0} links to missing {1}".format(rel, target))
        for match in re.finditer(r"`((?:docs|encyclopedia|kit|scripts|tests|skills)/[\w./-]+\.(?:md|py|ps1|json))`", text):
            if not (ROOT / match.group(1)).exists():
                errors.append("{0} names missing file {1}".format(rel, match.group(1)))
        # Model ids age faster than any other line here: name the way to list them, not the id.
        model = re.search(r"\b(?:claude-(?:opus|sonnet|haiku|fable)-\d|gpt-\d|gemini-\d|grok-\d)[\w.-]*", text)
        if model and path.name not in {"QUALITY.md", "STATE.md"} and "skills" not in path.relative_to(ROOT).parts:
            errors.append("{0} names the model id {1}".format(rel, model.group(0)))
        if "%LOCALAPPDATA%\\\\ReverseThis" in text:
            errors.append("{0} doubles the backslashes in the owner pointer path".format(rel))
    # docs/tools.md is the job-to-command table AGENTS.md points at: every shim the catalog
    # installs has a row, and AGENTS.md still routes to the table.
    tool_map = (ROOT / "docs/tools.md").read_text(encoding="utf-8")
    for tool in load("catalog/tools.json")["tools"]:
        for shim in tool.get("shims", []):
            if (shim["name"] + ".cmd") not in tool_map:
                errors.append("docs/tools.md has no row for the {0} shim ({1})".format(shim["name"], tool["id"]))
    if "`docs/tools.md`" not in (ROOT / "AGENTS.md").read_text(encoding="utf-8"):
        errors.append("AGENTS.md no longer points at docs/tools.md")
    upstream = (ROOT / "skills/reverse-api-engineer/UPSTREAM.md").read_text(encoding="utf-8")
    # The Starter Bundle's routing skill for this kit is `reverse-engineering`.
    if "`reverse-engineering`" not in upstream:
        errors.append("skills/reverse-api-engineer/UPSTREAM.md must name the bundle's `reverse-engineering` skill")
    try:
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "docs/superpowers", "docs/TERMINOLOGY_MAP.md"],
                                 capture_output=True, text=True)
    except OSError:
        tracked = None  # no git on this machine: the builder exclusion still guards the product
    if tracked and tracked.returncode == 0 and tracked.stdout.strip():
        errors.append("internal working plans are tracked: " + ", ".join(tracked.stdout.split()))
    return errors


def main():
    errors = []
    catalog = load("catalog/tools.json")
    fixture = load("catalog/asset-pattern-fixtures.json")
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    currency = (ROOT / "docs/currency.md").read_text(encoding="utf-8")

    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        errors.append("VERSION is not semver")
    if "## {0}".format(version) not in changelog:
        errors.append("CHANGELOG.md is missing heading {0}".format(version))

    ids = []
    for tool in catalog["tools"]:
        tid = tool["id"]
        ids.append(tid)
        if tid != tid.lower() or not re.fullmatch(r"[a-z0-9-]+", tid):
            errors.append("bad id {0}".format(tid))
        if tool["method"] not in METHODS:
            errors.append("{0} has unknown method".format(tid))
        if tool["method"] == "github-release":
            if tid not in fixture:
                errors.append("{0} has no asset fixture".format(tid))
            else:
                hits = one_match(fixture[tid]["assets"], tool["asset_pattern"])
                if hits != [fixture[tid]["expect"]]:
                    errors.append("{0} pattern matched {1}".format(tid, hits))
        if tool["method"] == "github-files":
            missing = [name for name in tool["files"] if name not in fixture[tid]["assets"]]
            if missing:
                errors.append("{0} files missing from fixture {1}".format(tid, missing))
            if any(name.endswith("_arm64.exe") for name in tool["files"]):
                errors.append("{0} selected an arm64 exe".format(tid))
        if tool["method"] in ("dotnet-tool", "pip-venv", "npm-tool") and not tool.get("package"):
            errors.append("{0} needs a package".format(tid))
        if "repo" in tool and tool["repo"].count("/") != 1:
            errors.append("{0} repo is not owner/name".format(tid))
        if tool.get("unpack") not in UNPACK:
            errors.append("{0} has unknown unpack".format(tid))
        if tool.get("unpack") == "msi-admin" and tid != "7zip":
            errors.append("{0} is not allowed to extract an MSI".format(tid))
        if tool.get("unpack") == "nsis-app64" and tid != "ldtk":
            errors.append("{0} is not allowed to unpack an app-64 installer".format(tid))
        if tool["method"] == "github-archive" and tool.get("ref") not in (None, "release"):
            errors.append("{0} archive ref must be release or omitted".format(tid))
        if tool["method"] == "virtualltek-portable" and tid != "fighter-factory":
            errors.append("{0} is not the Fighter Factory portable".format(tid))

    if len(ids) != len(set(ids)):
        errors.append("duplicate tool ids")

    skyrim = [tool["id"] for tool in catalog["tools"]
              if any(k in (tool["id"] + " " + tool["name"]).lower()
                     for k in ("skyrim", "xedit", "sseedit", "loot", "housecarl", "papyrus", "creation kit"))]
    if skyrim:
        errors.append("catalog must not install Forge-owned Skyrim tools: {0}".format(skyrim))

    installable = set(ids)
    for tool in catalog["tools"]:
        if tool["method"] == "local-script":
            script = tool.get("script")
            if not script or not (ROOT / script).is_file():
                errors.append("{0} has no local script".format(tool["id"]))
            for extra in tool.get("extra_scripts", []):
                if not (ROOT / extra).is_file():
                    errors.append("{0} has no extra script {1}".format(tool["id"], extra))
            python = tool.get("python")
            if python not in (["shared"] + ids):
                errors.append("{0} has unknown python {1}".format(tool["id"], python))
            for shim in tool.get("shims", []):
                if not shim.get("python_script"):
                    errors.append("{0} shim is not a python script".format(tool["id"]))
        for dependency in tool.get("requires", []):
            if dependency not in installable or dependency == tool["id"]:
                errors.append("{0} has invalid dependency {1}".format(tool["id"], dependency))
    for row in catalog["retired"]:
        if row["id"] in installable:
            errors.append("retired id is also installed: {0}".format(row["id"]))
        if row["id"] not in currency:
            errors.append("currency.md does not mention {0}".format(row["id"]))
        instead = row.get("instead")
        if instead is not None and instead not in installable:
            errors.append("retired {0} points at unknown {1}".format(row["id"], instead))

    ue = next(tool for tool in catalog["tools"] if tool["id"] == "ue4ss")
    if not ue.get("release"):
        errors.append("ue4ss must not track the stable latest release")

    # One shim name, one tool; `rae` is REA's alias, so the web-API tool never takes it.
    shims = [s["name"] for tool in catalog["tools"] for s in tool.get("shims", [])]
    for name in sorted({s for s in shims if shims.count(s) > 1} | ({"rae"} & set(shims))):
        errors.append("shim {0} is ambiguous".format(name))

    # The vendored agent skill comes from the same tag as the pinned CLI.
    pin = next(tool for tool in catalog["tools"] if tool["id"] == "reverse-api-engineer")["package_version"]
    if "Tag `v{0}`".format(pin) not in (ROOT / "skills/reverse-api-engineer/UPSTREAM.md").read_text(encoding="utf-8"):
        errors.append("skills/reverse-api-engineer/UPSTREAM.md is not at the pinned v{0}".format(pin))

    # The update watch reads `tested` in upstreams.json, so an exact pin and its row move in one commit.
    pins = {tool["package"]: tool["package_version"] for tool in catalog["tools"] if tool.get("package_version")}
    pins["kalil0321/reverse-api-engineer"] = "v" + pin
    tested = {row["source"]: row["tested"] for row in load("upstreams.json")["upstreams"]}
    for source, version_pin in sorted(pins.items()):
        if tested.get(source) != version_pin:
            errors.append("upstreams.json has {0} tested at {1}; the pin is {2}".format(source, tested.get(source), version_pin))

    # The offline knowledge base: Context7 and the error registry must parse and point at real files.
    context7 = load("context7.json")
    if context7.get("folders") != ["encyclopedia"] or not context7.get("rules"):
        errors.append("context7.json must index encyclopedia/ and carry its rules")
    for row in load("encyclopedia/ERROR-REGISTRY.json").get("errors", []):
        if not all(row.get(field) for field in ("id", "signature", "cause", "fix")):
            errors.append("ERROR-REGISTRY row {0} is incomplete".format(row.get("id", "?")))

    # Current-state docs must quote the real catalog size; dated history may not.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for count in re.findall(r"catalog/tools\.json<br/>(\d+) tools|catalog-(\d+)%20tools", readme):
        count = next(c for c in count if c)
        if int(count) != len(ids):
            errors.append("README says {0} tools; catalog has {1}".format(count, len(ids)))
    state_path = ROOT / "STATE.md"
    if state_path.is_file():
        for count in re.findall(r"(\d+) catalog tools", state_path.read_text(encoding="utf-8")):
            if int(count) != len(ids):
                errors.append("STATE.md says {0} catalog tools; catalog has {1}".format(count, len(ids)))

    errors += doc_integrity_errors()

    if errors:
        print("\n".join(errors))
        return 1
    print("catalog ok: {0} tools, version {1}".format(len(ids), version))
    return 0


if __name__ == "__main__":
    sys.exit(main())
