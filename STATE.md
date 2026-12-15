# Reverse THIS! state (2026-12-15)

- Goal: one Windows binary-analysis and modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.28.0, released as v1.28.0 from 33610b4 (https://github.com/SenjuWoo/reverse-this/releases/tag/v1.28.0). 98 catalog tools.
- Agent entry: `sandbox/bin/rethis.cmd plan|triage|doctor` (`kit/rethis.py`); JSON on stdout, `--json` everywhere, exit 0/1/2/3, listings under 8 KB. Opt-in MCP bridge `sandbox/bin/forge-mcp.cmd` (`kit/forge_mcp.py`).
- Verify: `python scripts/verify.py` (full gate, 26 checks, ends with a `failures` list) - `--quick` about 15 s; `--live` adds Doctor and tool smoke on the installed kit. Run it in the foreground. Windows PowerShell 5.1 and PowerShell 7.7 are both installed here; the gate is run from a PowerShell 7 parent and its children run under 5.1 with the inherited PowerShell 7 module path removed.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `rethis doctor`, `-Doctor` or `-Doctor -Json`. Logs: `sandbox/log/modkit.log`; last run: `sandbox/last-run.json`; release-lookup cache: `sandbox/cache/resolve.json` (12 h).
- Release: `docs/RELEASE.md` (bump, gate, push; release.yml tags after green CI; compare asset hash; reinstall changed ids; doctor).

## Last known-good: v1.28.0 (2026-12-15)

- Commit 33610b4 on `main`: ci run 49648017926 (catalog, installer under Windows PowerShell 5.1 and PowerShell 7) and CodeQL (actions, python, c-cpp) green; release run 49648485375 built twice, attested and published. Open Dependabot, code-scanning and secret-scanning alerts: 0.
- `Reverse-This-1.28.0.zip` SHA-256 `76a3abf48281e5ee79c50f68568d7892ce6f68d9695d6e325b112f85d0fc764f` (686,484 bytes) equals `SHA256SUMS.txt`, a local `python scripts/build_release.py <zip> --commit v1.28.0` and the build attestation for 33610b4.
- Live kit: the documented `Install-Modkit.ps1 -Only rethis,triage` under Windows PowerShell 5.1 ok=2; a full no-op reinstall of every installed id took 6.8 s ("94 cached, 0 fetched", ok=96 failed=0). A cold-disk run re-hashes about 1.5 GB and takes minutes.
- `rethis doctor --json`: ok, 98 ok, 0 failed, 0 not installed, no script drift (5 s); every installed kit script equals its `kit/` source by SHA-256.

## Live kit on this machine (2026-12-15)

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`) on a hard disk.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.1.0 (exact npm pin); `reverse-api-engineer` 0.17.0; Craft Anything 0.7.0 (`deep_mode = true`, carried `CraftAnythingData`); `fmodel-mcp` 1.2.0.
- `maintain.cmd` dry run: 43 stale items, 1,465 MB, of which six aged rollbacks of tools that verify; applying it waits for the owner (PLAN.md O1).
- REA and Craft Anything MCP are registered at user scope in the owner's agent apps (owner's choice, 2026-12-03); each agent session starts its own `rea mcp` server. `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.

## Known limits

- REA 7.1.0 refuses Ghidra 12.1 (its bridge needs the 12.2 `PrototypeModel.getStorageLocations`); every admitted 12.2 build carries provider defects `ghidra-9996` and `ghidra-10154` (`encyclopedia/ERROR-REGISTRY.json`).
- REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`). REA prints TOON by default; pass `--json`. Past its 32 KB agent budget a result is a retained summary unless `--detail complete` or `--evidence_output` is used.
- Ghidra refuses project paths whose elements start with `.`; pass absolute paths to `analyzeHeadless`. `diec --version` hangs when started through cmd; analysis is unaffected.
- GhidraMCP probes are covered by offline fixtures only. Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.
- Respawn VPK extraction is a note and a manual route, not a kit command. The pcap route needs TShark, which is not installed here.
- Context7 has not indexed the repository; agents read `encyclopedia/` from disk.

Open work: `PLAN.md`. History: `CHANGELOG.md` and git log. This file holds the current state only.
