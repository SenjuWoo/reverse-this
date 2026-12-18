# Reverse THIS! state (2026-12-18)

- Goal: one Windows binary-analysis and modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.28.2, released as v1.28.2 from a6f6c57 (https://github.com/SenjuWoo/reverse-this/releases/tag/v1.28.2). 98 catalog tools.
- Agent entry: `sandbox/bin/rethis.cmd plan|triage|doctor` (`kit/rethis.py`); JSON on stdout, `--json` everywhere, exit 0/1/2/3, listings under 8 KB. Opt-in MCP bridge `sandbox/bin/forge-mcp.cmd` (`kit/forge_mcp.py`).
- Verify: `python scripts/verify.py` (full gate, 26 checks, ends with a `failures` list) - `--quick` about 15 s; `--live` adds Doctor and tool smoke on the installed kit. Run it in the foreground. Windows PowerShell 5.1 and PowerShell 7.7 are both installed here; the gate is run from a PowerShell 7 parent and its children run under 5.1 with the inherited PowerShell 7 module path removed.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `rethis doctor`, `-Doctor` or `-Doctor -Json`. Logs: `sandbox/log/modkit.log`; last run: `sandbox/last-run.json`; release-lookup cache: `sandbox/cache/resolve.json` (12 h).
- Release: `docs/RELEASE.md` (bump, gate, push; release.yml tags after green CI; compare asset hash; reinstall changed ids; doctor).

## Last known-good: v1.28.2 (2026-12-18)

- Docs-only patch: `AGENTS.md` carries the learning loop (read `lesson-inbox/`, take each lesson on its merits, close it with the bundle's `lesson.py done`; findings about another owner's tool, forge or skill go to that owner with `lesson.py drop`). The fleet lesson that asked for it is closed.
- `python scripts/verify.py --quick` 15 passed; the full gate ran in CI. Commit a6f6c57: ci run 50405611034 and CodeQL run 50405611235 green; release run 50406353279 published v1.28.2. Open Dependabot, code-scanning and secret-scanning alerts: 0 each.
- `Reverse-This-1.28.2.zip` SHA-256 `355baa0e3d505ef5a4bd3c2a05e3a112f91d05221d3778e58cd8f0644b061fe4` (686,686 bytes) equals `SHA256SUMS.txt` and a local `python scripts/build_release.py <zip> --commit v1.28.2`.
- Live kit: `Install-Modkit.ps1 -Only rethis` under Windows PowerShell 5.1 ok=1 failed=0; `rethis doctor --json` ok, kit 1.28.2, 98 ok, 0 failed, no drift.

## Previous: v1.28.1 (2026-12-17)

- Pin update only: `rea` 7.1.0 -> 7.2.0 (exact npm pin + integrity) and test-only `ruff` 0.17.6 -> 0.17.8; `upstreams.json` records both. REA passed the documented gate in an isolated install first: `rea doctor --provider ghidra` healthy (Ghidra 12.2, JDK 25), read-only `notepad.exe` `list-procedures` 853 procedures, `rea mcp doctor` healthy (288 tools, 6 prompts). Under heavy load from other jobs on this machine the first analysis hit REA's default 330 s startup deadline; with `REA_GHIDRA_STARTUP_TIMEOUT_MS` raised it finished in 401 s.
- `python scripts/verify.py` 26 passed on 3258a58 (ruff 0.17.8). Commit 6addbb8 on `main`: ci run 50215623880 (catalog, installer under Windows PowerShell 5.1 and PowerShell 7) and CodeQL run 50215622493 (actions, python, c-cpp) green; release run 50216108873 built twice, attested and published v1.28.1. Open secret-scanning alerts: 0 (Dependabot and code-scanning counts not read: API rate limit).
- `Reverse-This-1.28.1.zip` SHA-256 `90af9dda0688a92057f63a57ef055f26750067ba39522723b1dd6bafe20af359` (686,484 bytes) equals `SHA256SUMS.txt`, a local `python scripts/build_release.py <zip> --commit v1.28.1` and the build attestation for 6addbb8.
- Live kit: the documented `Install-Modkit.ps1 -Only rea` under Windows PowerShell 5.1 ok=1 failed=0 (about 4 min on the hard disk, most of it the rollback copy of the 242 MB tree); `sandbox\bin\rea.cmd --version` 7.2.0, `rea doctor --provider ghidra` healthy, `rea-mcp.cmd doctor` healthy (7.2.0, 119 tools with the kit's default families). An `rea mcp` server an agent app started before the install keeps running the old code until that app restarts it.
- `rethis doctor --json`: ok, kit 1.28.1, 98 ok, 0 failed, 0 not installed, no script drift.

## Live kit on this machine (2026-12-17)

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`) on a hard disk.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.2.0 (exact npm pin); `reverse-api-engineer` 0.17.0; Craft Anything 0.7.0 (`deep_mode = true`, carried `CraftAnythingData`); `fmodel-mcp` 1.2.0.
- `maintain.cmd` dry run: 43 stale items, 1,465 MB, of which six aged rollbacks of tools that verify; applying it waits for the owner (PLAN.md O1).
- REA and Craft Anything MCP are registered at user scope in the owner's agent apps (owner's choice, 2026-12-03); each agent session starts its own `rea mcp` server. `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.

## Known limits

- REA 7.2.0 refuses Ghidra 12.1 (its bridge needs the 12.2 `PrototypeModel.getStorageLocations`); every admitted 12.2 build carries provider defects `ghidra-9996` and `ghidra-10154` (`encyclopedia/ERROR-REGISTRY.json`).
- REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`). REA prints TOON by default; pass `--json`. Past its 32 KB agent budget a result is a retained summary unless `--detail complete` or `--evidence_output` is used.
- Ghidra refuses project paths whose elements start with `.`; pass absolute paths to `analyzeHeadless`. `diec --version` hangs when started through cmd; analysis is unaffected.
- GhidraMCP probes are covered by offline fixtures only. Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.
- Respawn VPK extraction is a note and a manual route, not a kit command. The pcap route needs TShark, which is not installed here.
- Context7 has not indexed the repository; agents read `encyclopedia/` from disk.

Open work: `PLAN.md`. History: `CHANGELOG.md` and git log. This file holds the current state only.
