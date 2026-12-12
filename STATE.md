- Released v1.26.3 (2026-12-11) from db81ea3: AI-first contract (every command takes --json; capabilities and plan everywhere; opt-in MCP bridge). CI: ci SUCCESS https://github.com/SenjuWoo/reverse-this/actions/runs/48923451973. Assets: Reverse-This-1.26.3.zip.
- Released v1.26.2 (2026-12-11) from d96b077: AI-first contract (every command takes --json; capabilities and plan everywhere; opt-in MCP bridge). CI: ci SUCCESS https://github.com/SenjuWoo/reverse-this/actions/runs/48922950823. Assets: .
# Reverse THIS! state (2026-12-09)

- Goal: one Windows RE/modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.26.2 (agent contract, current) - previous release 1.26.1 from c93cb50 (docs-only: plainer README hero wording; name, paths and tools unchanged). Previous: v1.26.0 (ce34021). 98 catalog tools.
- Verify: `python scripts/verify.py` (full gate, ends with a `failures` list); `--quick` about 5 s; `--live` adds Doctor and tool smoke on the installed kit. This is the only suite list (25 checks, including `lint-python` = ruff and `lint-powershell` = PSScriptAnalyzer; a missing analyzer exits 77 and shows as skipped); CI calls it under Windows PowerShell 5.1 and PowerShell 7 and requires both linters there.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `-Doctor` (text) or `-Doctor -Json`. Logs: `sandbox/log/modkit.log` (rolls to `.1` past 2 MB); last run: `sandbox/last-run.json`.
- Build/release: bump VERSION + CHANGELOG on main; the release workflow publishes after green CI (two identical builds, attestation, byte re-check). Manual build: `python scripts/build_release.py <zip> --commit <sha>`; since 1.23.0 its SHA-256 equals the published asset on any host.
- Live kit: 1.26.1 installed 2026-12-09 (`-NoUpdate` 95 ok, 0 failed, 5 old rollbacks pruned); Doctor passed after the update; installed `re-triage` reports kit 1.26.1.
- NEXT ACTION: none. 2026-12-09 wording pass over the named agent-facing surfaces found no checked terms to change (keep-list terms unchanged); a rename was considered and declined by the owner, so the name, folder and paths stay as they are. First cleanup applied with the owner's OK (2026-12-08, `Maintain.ps1 -Apply`): 3 old pointer backups, 4 leaked `sandbox/tmp/local-*` folders, 1 old smoke run, `kit/__pycache__`; re-scan 0 stale; Doctor 97 ok.

## What 1.26.0 changed (details in CHANGELOG.md)

`re-triage` names Respawn game folders and a dozen more container/audio/installer formats (output schema unchanged), routes audio to `vgmstream` (quick) and AKPK packages to QuickBMS, and keys folder workspaces by path. `pe-recon` reads delay imports, exports, PDB key, TLS callbacks and mitigations, and matches protection markers as whole words (a real 304 MB executable lost its nProtect/Ricochet false hits). `ghidra-mcp-up` names a -32022 server as a newer MCP revision. Installer temp leaks, Maintain's first-failure-only report and `-NoUpdate` keeping the previous kit's own scripts are fixed; Doctor reports a stale kit script. ruff 0.17.6 and PSScriptAnalyzer 1.25.0 run in the gate.

## What 1.24.0 changed

`cpp2il` (pinned Cpp2IL preview) reads IL2CPP metadata v23-v39; `re-triage` reads the metadata version, the Unity version from `globalgamemanagers` and a bundle's engine revision, routes v32+ to `cpp2il` and names `UnityPy.config.FALLBACK_UNITY_VERSION` for stripped bundles. Checked on a real Unity 6000.3.12f1 game (metadata v39): Cpp2IL exit 0, 159 DLLs in 17 s; a real stripped bundle fails in UnityPy without the setting and loads with it.

## Live kit on this machine

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`). Installed at 1.26.1 (2026-12-09), 97 tools, Doctor passed. The kit sits on a hard disk: a cold Doctor run takes minutes, a warm one about 5 s.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.0.0 (exact npm pin) uses the kit Ghidra and JDK; `reverse-api-engineer` 0.17.0; Craft Anything 0.6.1 with `deep_mode = true`, reusing the kit Ghidra; `fmodel-mcp` 1.2.0.
- REA and Craft Anything MCP are registered at user scope in Claude Code, Codex, Gemini CLI, Copilot CLI, Antigravity, Grok Build, Kimi Code, VS Code and Hermes (owner's choice, 2026-12-03; docs recommend project scope or the bundle toolbox). Every agent session therefore starts its own `rea mcp` server. VS Code and Hermes configs were written from a terminal because the desktop app's MSIX package redirects `AppData` writes.
- `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.
- An update replaces a package tool in place (old copy moved to a rollback, npm/pip rebuild 2-3 min), so a companion probing during that window sees no `node_modules`; a failed rebuild restores the rollback.

## Open items

- Candidates: stage npm/pip tool updates beside the live folder and swap at the end; a recorded real GhidraMCP bridge handshake; a first real Craft Anything rebuild through the kit shim; Claude Desktop and LM Studio have neither MCP registered.
- Not covered locally: PowerShell 7 (not installed; CI runs it). ruff runs through uvx or the pinned test requirement; PSScriptAnalyzer 1.25.0 is installed for Windows PowerShell (CurrentUser).
- Respawn VPK extraction: still a note and a manual route (the game's own LZHAM-alpha decoder), not a kit command.

## Known limits

- REA reports Ghidra 12.2 as compatible with an unverified-build note (its tested build is 12.1.4; drop one into `sandbox/tools/ghidra-12.1.4` and the shim prefers it). REA refuses a kit path with cmd metacharacters (`!`, `(`, `)`, `&`, `%`).
- Ghidra refuses project paths whose elements start with `.`: pass absolute paths to `analyzeHeadless`.
- `diec --version` hangs when started through cmd; analysis is unaffected.
- GhidraMCP probes are covered by offline fixtures only; no real bridge handshake on this machine.
- Doctor proves files, receipts, shims and bound runtimes, not that every GUI or target works.
- Context7 has not indexed the repository; agents read `encyclopedia/` from disk.
- Marvel Rivals tools belong to a Rivals forge; Skyrim work belongs to Skyrim Forge.
- Field report (2026-12-02) that rea/craft-anything at user scope put ~155 tool names in every Claude request: cleared 2026-12-06 as superseded - the owner's 2026-12-03 choice (above) keeps user-scope registration with that cost accepted; verified still present in `~/.claude.json`.

History: CHANGELOG.md and git log. This file holds the current state only.
