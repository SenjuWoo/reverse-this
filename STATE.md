# Reverse THIS! state (2026-12-14)

- Released v1.27.0 (2026-12-14) from d469be6: REA 7.1.0 (Ghidra 12.2 floor, per-format readers), Craft Anything 0.7.0 (portable data carried forward), REA-first routing. CI: ci SUCCESS https://github.com/SenjuWoo/reverse-this/actions/runs/49225195971. Release: https://github.com/SenjuWoo/reverse-this/releases/tag/v1.27.0 (workflow run 49225446129). Assets: Reverse-This-1.27.0.zip sha256 daf5a0ca0d37c34e97eb7517b7c2450eddec362c1e7f73b3ff614abeb6494ceb, 654,059 bytes, 71 files, equal to a local `build_release.py --commit d469be6` rebuild; SHA256SUMS.txt published alongside. Open Dependabot, code-scanning and secret-scanning alerts: 0.
- Goal: one Windows binary-analysis and modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.27.0 (REA 7.1.0, Craft Anything 0.7.0, triage routes REA's format readers) - previous release 1.26.3 from db81ea3. 98 catalog tools.
- Verify: `python scripts/verify.py` (full gate, ends with a `failures` list; 26 checks) - `--quick` about 5 s; `--live` adds Doctor and tool smoke on the installed kit. `lint-python` is ruff, `lint-powershell` is PSScriptAnalyzer (a missing analyzer exits 77 and shows as skipped); CI runs the gate under Windows PowerShell 5.1 and PowerShell 7. Run the gate in the foreground: a promoted background run on this machine picked a Python without `capstone`, and `aob-gen` failed only there.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `-Doctor` (text) or `-Doctor -Json`. Logs: `sandbox/log/modkit.log` (rolls to `.1` past 2 MB); last run: `sandbox/last-run.json`.
- Build/release: bump VERSION + CHANGELOG on main; the release workflow publishes after green CI (two identical builds, attestation, byte re-check). Manual build: `python scripts/build_release.py <zip> --commit <sha>`; its SHA-256 equals the published asset on any host.
- Live kit: reinstalled 2026-12-14 with `-Only rea,triage`; `rea` 7.1.0, `craft-anything` v0.7.0, Ghidra 12.2, JDK 25.

## What 1.27.0 changed (details in CHANGELOG.md)

REA pin 7.0.0 -> 7.1.0 with npm integrity; REA 7.1.0 admits Ghidra 12.x >= 12.2 only, so the kit's 12.2 is now the supported build and the "drop a 12.1.4 in" escape hatch is gone (`check_upstreams` reports 12.1 as incompatible). `re-triage` names the REA subcommand that reads the file it identified (Go, .NET, IL2CPP metadata, WebAssembly, compiled Python, event logs, shortcuts, SQLite, model weights, NuGet/VSIX, ISO, pcap), runs the bounded ones under `--run`, and always passes `--json`. New format ids: `evtx`, `lnk`, `sqlite`, `model-artifact`, `nupkg`, `vsix`, `pcap`. Craft Anything fixture 0.7.0 and a generic `portable_data` carry-over in the installer, so a portable tool keeps its settings and engine store across a version bump. Policy: REA leads every binary route and Craft Anything fills the gaps it does not cover.

## Verified on this machine (2026-12-14)

- `rea doctor --provider ghidra`: healthy, Ghidra 12.2, JDK 25, native decompiler `win_x86_64`.
- `rea list-procedures` on a `notepad.exe` copy: 853 procedures, Ghidra 12.2, x86_64 (2m47s cold CLI; the warm MCP session is the fast path).
- `rea mcp doctor`: healthy, 285 tools, 6 prompts, protocol 2025-11-25. Kit families: `direct,native,session` 117 tools / 173 KB, `native,session` 74 / 127 KB.
- REA readers on real files: `.evtx` (21 MB System log export, 200 records), `.lnk`, `.pyc`, `.nupkg`, `gh.exe` (Go), `Microsoft.Build.dll` (.NET) - all exit 0; the larger ones return the documented retained summary.
- `re-triage --run` on the evtx: REA exit 0 in 0.99 s, artifact `rea.json`, and the budget note fires.
- Craft Anything 0.7.0 `doctor`: healthy; Ghidra found through the carried-forward settings, JDK 25, MCP self-test 40 tools (deep mode on), Claude Code / Copilot / Grok Build / Hermes answering.
- Full gate: 26 passed, 0 failed (foreground, 45 s).

## Live kit on this machine

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`). 98 catalog tools; Doctor passed at 1.26.x and the 1.27.0 install replaced `rea` and `triage` only.
- The kit sits on a hard disk: a cold Doctor run takes minutes, a warm one about 5 s.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.1.0 (exact npm pin) uses the kit Ghidra and JDK; `reverse-api-engineer` 0.17.0; Craft Anything 0.7.0 with `deep_mode = true`, reusing the kit Ghidra; `fmodel-mcp` 1.2.0.
- Craft Anything's `CraftAnythingData` was restored from `sandbox/backups/craft-anything-ac1e98b1c29247d2bca171137ba53072/` after the 0.7.0 replacement dropped it; 0.7.0 reads that 0.6.1 config (`version = 3`) unchanged, and the next bump carries it forward automatically.
- REA and Craft Anything MCP are registered at user scope in Claude Code, Codex, Gemini CLI, Copilot CLI, Antigravity, Grok Build, Kimi Code, VS Code and Hermes (owner's choice, 2026-12-03; docs recommend project scope or the bundle toolbox). Every agent session therefore starts its own `rea mcp` server.
- `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.
- An update replaces a package tool in place (old copy moved to a rollback, npm/pip rebuild 2-3 min), so a companion probing during that window sees no `node_modules`; a failed rebuild restores the rollback.

## Open items

- Candidates: stage npm/pip tool updates beside the live folder and swap at the end; a recorded real GhidraMCP bridge handshake; Claude Desktop and LM Studio have neither MCP registered.
- Not covered locally: PowerShell 7 (not installed; CI runs it). ruff runs through uvx or the pinned test requirement; PSScriptAnalyzer 1.25.0 is installed for Windows PowerShell (CurrentUser).
- Respawn VPK extraction: still a note and a manual route (the game's own LZHAM-alpha decoder), not a kit command.

## Known limits

- REA 7.1.0 refuses Ghidra 12.1 outright (its bridge calls the four-argument `PrototypeModel.getStorageLocations` added in 12.2); the kit's 12.2 is the only accepted build here. Every admitted 12.2 build carries known provider defects `ghidra-9996` and `ghidra-10154` (see `encyclopedia/ERROR-REGISTRY.json`).
- REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`).
- REA prints TOON by default; without `--json` an artifact is not machine-readable. A result over its 32 KB agent budget is a retained summary unless `--detail complete` or `--evidence_output` is used.
- Ghidra refuses project paths whose elements start with `.`: pass absolute paths to `analyzeHeadless`.
- `diec --version` hangs when started through cmd; analysis is unaffected.
- GhidraMCP probes are covered by offline fixtures only; no real bridge handshake on this machine.
- Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.
- Context7 has not indexed the repository; agents read `encyclopedia/` from disk.
- Marvel Rivals tools belong to a Rivals forge; Skyrim work belongs to Skyrim Forge.
- Field report (2026-12-02) that rea/craft-anything at user scope put ~155 tool names in every Claude request: cleared 2026-12-06 as superseded - the owner's 2026-12-03 choice (above) keeps user-scope registration with that cost accepted; verified still present in `~/.claude.json`.

History: CHANGELOG.md and git log. This file holds the current state only.
