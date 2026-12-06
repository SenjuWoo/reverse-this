# Reverse THIS! state (2026-12-04)

- Goal: one Windows RE/modding workbench with stable `sandbox/bin` shims, one owner kit and preserved private targets.
- Version: 1.25.0 (re-triage detects Respawn VPK 2.3 and notes the LZHAM-alpha route; checked on a real Titanfall 2 `_dir.vpk`). Previous: v1.24.0 (0377f4e). 97 catalog tools.
- Verify: `python scripts/verify.py` (full gate, ends with a `failures` list); `--quick` about 5 s; `--live` adds Doctor and tool smoke on the installed kit. This is the only suite list; CI calls it under Windows PowerShell 5.1 and PowerShell 7.
- Run: `install.cmd` or `powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1`; health: `-Doctor` (text) or `-Doctor -Json`. Logs: `sandbox/log/modkit.log` (rolls to `.1` past 2 MB); last run: `sandbox/last-run.json`.
- Build/release: bump VERSION + CHANGELOG on main; the release workflow publishes after green CI (two identical builds, attestation, byte re-check). Manual build: `python scripts/build_release.py <zip> --commit <sha>`; since 1.23.0 its SHA-256 equals the published asset on any host.
- Live kit: 1.24.0 installed 2026-12-04 (`-NoUpdate` 95 ok, 0 failed); `-Doctor -Json` ok, 97 ok, 0 failed.
- NEXT ACTION: none open. Candidates: add ruff and PSScriptAnalyzer to `scripts/verify.py`; run `python scripts/verify.py --live` once; move the `cpp2il` pin when a newer Cpp2IL preview publishes binaries.

## What 1.24.0 changed (details in CHANGELOG.md)

`cpp2il` (pinned Cpp2IL preview) reads IL2CPP metadata v23-v39; `re-triage` reads the metadata version, the Unity version from `globalgamemanagers` and a bundle's engine revision, routes v32+ to `cpp2il` and names `UnityPy.config.FALLBACK_UNITY_VERSION` for stripped bundles. Checked on a real Unity 6000.3.12f1 game (metadata v39): Cpp2IL exit 0, 159 DLLs in 17 s; a real stripped bundle fails in UnityPy without the setting and loads with it.

## What 1.23.0 changed

Doctor checks bound runtimes, names cause group and fix, has `-Json`, and reads each tool tree once; the newest rollback of each tool is kept and older ones are pruned by the installer; `scripts/verify.py`; host-independent release zip; `AGENTS.md` routes to `docs/tools.md`.

## Live kit on this machine

- This checkout is the owner kit (`%LOCALAPPDATA%\ReverseThis\kit.json`). Installed at 1.24.0 (2026-12-04), 97 tools, Doctor 97 OK. The kit sits on a hard disk: a cold Doctor run takes minutes, a warm one about 5 s.
- Ghidra 12.2 on Microsoft JDK 25; `rea` 7.0.0 (exact npm pin) uses the kit Ghidra and JDK; `reverse-api-engineer` 0.17.0; Craft Anything 0.6.1 with `deep_mode = true`, reusing the kit Ghidra; `fmodel-mcp` 1.2.0.
- REA and Craft Anything MCP are registered at user scope in Claude Code, Codex, Gemini CLI, Copilot CLI, Antigravity, Grok Build, Kimi Code, VS Code and Hermes (owner's choice, 2026-12-03; docs recommend project scope or the bundle toolbox). Every agent session therefore starts its own `rea mcp` server. VS Code and Hermes configs were written from a terminal because the desktop app's MSIX package redirects `AppData` writes.
- `%USERPROFILE%\.local\bin` holds `craft-anything-cli` / `craft-anything` stubs that forward to the kit shims.
- An update replaces a package tool in place (old copy moved to a rollback, npm/pip rebuild 2-3 min), so a companion probing during that window sees no `node_modules`; a failed rebuild restores the rollback.

## Open items

- Candidates: stage npm/pip tool updates beside the live folder and swap at the end; a recorded real GhidraMCP bridge handshake; a first real Craft Anything rebuild through the kit shim; Claude Desktop and LM Studio have neither MCP registered.
- Not covered locally: PowerShell 7, ruff, PSScriptAnalyzer (not installed; CI runs PowerShell 7).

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
