# Reverse THIS! state (2026-12-22)

- Goal: one Windows binary-analysis and modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.29.0 prepared locally, not pushed. Last published: v1.28.2 (https://github.com/SenjuWoo/reverse-this/releases/tag/v1.28.2). 98 catalog tools.
- NEXT ACTION: release 1.29.0 by `docs/RELEASE.md`, then on the live kit `Install-Modkit.ps1 -Only rethis,triage,reverse-api-engineer` and `rethis doctor` (until then doctor reports the drift of `rethis` and `triage`).
- Agent entry: `sandbox/bin/rethis.cmd plan|triage|unity-export|doctor` (`kit/rethis.py`); JSON on stdout, `--json` everywhere, exit 0/1/2/3, listings under 8 KB. Opt-in MCP bridge `sandbox/bin/forge-mcp.cmd` (`kit/forge_mcp.py`).
- Verify: `python scripts/verify.py` (full gate, about a minute, ends with a `failures` list) - `--quick` about 15 s; `--live` adds Doctor, tool smoke and the handed-out commands on the installed kit. Run it in the foreground. Windows PowerShell 5.1 and PowerShell 7.7 are both installed here; the gate is run from a PowerShell 7 parent and its children run under 5.1 with the inherited PowerShell 7 module path removed.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `rethis doctor`, `-Doctor` or `-Doctor -Json`. Logs: `sandbox/log/modkit.log`; last run: `sandbox/last-run.json`; release-lookup cache: `sandbox/cache/resolve.json` (12 h).
- Release: `docs/RELEASE.md` (bump, gate, push; release.yml tags after green CI; compare asset hash; reinstall changed ids; doctor).

## Last known-good release: v1.28.2 (2026-12-18)

- Commit a6f6c57, CI, CodeQL and the release run green. `Reverse-This-1.28.2.zip` SHA-256 `355baa0e3d505ef5a4bd3c2a05e3a112f91d05221d3778e58cd8f0644b061fe4`, equal to `SHA256SUMS.txt` and a local rebuild. Live kit doctor: 98 ok, 0 failed, no drift.
- REA pin gate (repeat for the next pin): isolated install, `rea doctor --provider ghidra`, a read-only `list-procedures`, `rea mcp doctor`. On a busy machine raise `REA_GHIDRA_STARTUP_TIMEOUT_MS`: the default 330 s startup deadline can expire.

## Live kit on this machine (2026-12-17)

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`) on a hard disk.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.2.0 (exact npm pin); `reverse-api-engineer` 0.17.0 (0.18.0 pinned in 1.29.0); Craft Anything 0.7.0 (`deep_mode = true`, carried `CraftAnythingData`); `fmodel-mcp` 1.2.0.
- `maintain.cmd` dry run: 43 stale items, 1,465 MB, of which six aged rollbacks of tools that verify; applying it waits for the owner (PLAN.md O1).
- REA and Craft Anything MCP are registered at user scope in the owner's agent apps (owner's choice, 2026-12-03); each agent session starts its own `rea mcp` server. `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.

## Known limits

- REA 7.2.0 refuses Ghidra 12.1 (its bridge needs the 12.2 `PrototypeModel.getStorageLocations`); every admitted 12.2 build carries provider defects `ghidra-9996` and `ghidra-10154` (`encyclopedia/ERROR-REGISTRY.json`).
- REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`). REA prints TOON by default; pass `--json`. Past its 32 KB agent budget a result is a retained summary unless `--detail complete` or `--evidence_output` is used.
- Ghidra refuses project paths whose elements start with `.`; pass absolute paths to `analyzeHeadless`. `diec --version` hangs when started through cmd; analysis is unaffected.
- `unity-export` loads the whole source into memory: a full game needs several GB, one bundle about a second. Shared materials sit in other bundles, so export a folder that holds them too.
- The catalog has no tool for compiled Lua, Flash or Bethesda archives; `plan` answers those with an empty list or a weak catalog match.
- GhidraMCP probes are covered by offline fixtures only. Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.
- Respawn VPK extraction is a note and a manual route, not a kit command. The pcap route needs TShark, which is not installed here.
- Context7 has not indexed the repository; agents read `encyclopedia/` from disk.

Open work: `PLAN.md`. History: `CHANGELOG.md` and git log. This file holds the current state only.
