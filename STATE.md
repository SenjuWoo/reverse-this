# Reverse THIS! state (2026-12-25)

Latest change, 1.30.3 (2026-12-30): see the top of `CHANGELOG.md`; evidence in `QUALITY.md`. The open rows of the audit of that day are in the bundle's `PLAN.md` (T01).

- Goal: one Windows binary-analysis and modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: v1.30.3, published 2026-12-31 from 3cf4d04 (https://github.com/SenjuWoo/reverse-this/releases/tag/v1.30.3), SHA-256 `72ab245fd7f8bb7b4ac8a9f890abea165e14ef3d867c9e1ae7130f02b58d18dc`, equal to a local rebuild. CI run 52898555929 (attempt 2: on attempt 1 the `ghidra-mcp-up` tests passed and Python then crashed at exit on a server thread) and release run 52899216408 green; live kit doctor 108 ok, no drift. 108 catalog tools.
- NEXT ACTION: none pending; open work is in `PLAN.md`.
- Agent entry: `sandbox/bin/rethis.cmd plan|triage|run|unity-export|doctor` (`kit/rethis.py`; `sandbox/bin/rethis` from Git Bash); JSON on stdout, exit 0/1/2/3, listings under 8 KB. Opt-in MCP bridge `sandbox/bin/forge-mcp.cmd` (`kit/forge_mcp.py`).
- Knowledge is data: `kit/formats.json` (formats, engines, notes) plus the kit's own `sandbox/formats.local.json`, which wins and survives updates.
- Verify: `python scripts/verify.py` (full gate), `--quick` while iterating, `--live` adds Doctor, tool smoke and the handed-out commands on the installed kit. Upstreams: `python scripts/check_upstreams.py --catalog`.
- Run: `install.cmd`; health: `rethis doctor`, `-Doctor -Json`. Logs: `sandbox/log/modkit.log`, `sandbox/last-run.json`; release-lookup cache: `sandbox/cache/resolve.json` (12 h).
- Release: `docs/RELEASE.md` (bump, gate, push; release.yml tags after green CI; compare asset hash; reinstall changed ids; doctor).
- REA pin gate (repeat for the next pin): isolated install, `rea doctor --provider ghidra`, a read-only `list-procedures`, `rea mcp doctor`. On a busy machine raise `REA_GHIDRA_STARTUP_TIMEOUT_MS`.

## Live kit on this machine

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`) on a hard disk. Versions: `sandbox/installed.json`; accepted version pairs: `docs/compatibility.md`.
- Craft Anything runs with `deep_mode = true` and carried `CraftAnythingData`.
- REA and Craft Anything MCP are registered at user scope in the owner's agent apps (owner's choice, 2026-12-03); each agent session starts its own `rea mcp` server. `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.

## Known limits

- REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`). It prints TOON unless `--json` is passed, and a retained summary past 32 KB unless `--detail complete` is.
- Ghidra refuses project paths whose elements start with `.`; pass absolute paths to `analyzeHeadless`. `diec --version` hangs when started through cmd; analysis is unaffected.
- `unity-export` loads the whole source into memory: a full game needs several GB, one bundle about a second. Shared materials sit in other bundles, so export a folder that holds them too.
- pycdc is a draft decompiler from Python 3.12 on and reads no 3.14 file; unluac refused a LuaJIT 2.0 file; ree-pak needs the game's path list.
- capa and FLOSS can run past nine minutes on a 3 MB native program, and REA took 22 minutes to list a 48 MB IL2CPP library; `--deep` gives each analyzer 30 minutes.
- Not proven here: me3 with a real game (none installed), de4dotEx on a file it recognises, a real GhidraMCP bridge, REA's pcap reader (needs TShark). Respawn VPK extraction is a note, not a command.
- Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.

Open work: `PLAN.md`. History: `CHANGELOG.md` and git log. This file holds the current state only.
