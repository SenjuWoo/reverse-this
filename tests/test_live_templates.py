"""Live check: every command triage and plan hand out uses flags the installed tool really has.

Needs an installed kit (scripts/verify.py --live). A flag a tool dropped or never had is the one
break no offline fixture sees: the agent runs the command it was given and gets a usage text.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
import rethis

# Tools whose help lives behind the subcommand the template names.
SUBCOMMAND_HELP = {"wolvenkit-cli", "utmt-cli", "repak", "retoc", "wadtools", "ritobin-tools", "lol2gltf",
                   "wasm-tools", "rea", "reverse-api-engineer", "ree-pak", "yr", "me3", "redress"}
HELP = {"rz-bin": ["-h"], "rz-asm": ["-h"], "gore-sym": ["-h"], "vgmstream": ["-h"], "gdre": ["--headless", "--help"]}
# GUI programs, diec (its help hangs under cmd; triage --run exercises it), tools that print no
# option list, and rethis itself (covered by the agent contract).
SKIP = {"diec", "imhex", "x64dbg", "dnspy", "uassetgui", "craft-anything-cli", "quickbms", "analyzeHeadless", "assetripper"}


def main() -> int:
    tri = rethis._triage()
    kit = tri.find_kit(None, rethis.HERE)
    if kit is None:
        print("no installed kit was found: nothing to check")
        return 77
    rows = [(name, argv) for name, (_why, argv, _quick) in tri.ANALYZERS.items()]
    rows += [("rea", argv) for argv in tri.REA_COMMANDS.values()] + list(rethis.USAGE.items())
    problems, helps, checked = [], {}, 0
    for name, argv in rows:
        name = name.partition(":")[0]
        flags = [a.split("=")[0] for a in argv if re.match(r"--?[A-Za-z]", a)]
        shim = tri.shim_path(kit, name)
        if name in SKIP or not flags or shim is None:
            continue
        ask = [argv[0], "--help"] if name in SUBCOMMAND_HELP else HELP.get(name, ["--help"])
        key = (name, *ask)
        if key not in helps:
            r = tri.launch(shim, ask, 120)
            helps[key] = re.sub(r"\x1b\[[0-9;]*m", "", (r["stdout"] + r["stderr"]).decode("utf-8", "replace"))
        checked += 1
        for flag in flags:
            if not re.search(r"(?<![\w-])" + re.escape(flag) + r"(?![\w-])", helps[key]):
                problems.append(f"FAIL {name}: {flag} is not in `{' '.join(key)}`")
    print("\n".join(problems) or f"live templates ok: {checked} commands")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
