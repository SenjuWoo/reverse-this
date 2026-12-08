# Plan (2026-12-08 upgrade audit of 1.25.0; target 1.26.0)

Baseline @ f895e9c (v1.25.0), measured this session: `python scripts/verify.py` 23 passed, 0 failed, 51.5 s; live `Install-Modkit.ps1 -Doctor -Json` ok, 97 ok / 0 failed, 108 s (hard disk, cold); `check_upstreams --json` every pinned component current (Ghidra 12.2, REA 7.0.0, ILSpy 11.2, ilspycmd 11.2.0.10050, capstone 5.0.9); repo inbox 0 issues, 0 PRs, alerts 0/0/0, ci/CodeQL/release green on f895e9c. No red baseline.

Previous plan (1.23.0/1.24.0 rows, all complete) is `git show f895e9c:PLAN.md`.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| F1 | Folder triage of a Respawn game (Titanfall 2) routes to Source tools and drops the LZHAM note | pending | - | cmd:python scripts/verify.py --only triage | - |
| F2 | ghidra-mcp-up misreports a 2026-07-28 MCP server (-32022, no initialize) as "missing result"; `--help` runs a network probe | pending | - | cmd:python scripts/verify.py --only ghidra-mcp-up | - |
| F3 | Maintain.ps1 prints only the first of several failures (Write-Error under ErrorActionPreference Stop) | pending | - | cmd:python scripts/verify.py --only maintain | - |
| F4 | README points the job table at AGENTS.md#which-tool; it moved to docs/tools.md in 1.23.0 | pending | - | file:README.md | - |
| F5 | Installer leaves the downloaded archive (and a `.sha256` sibling) in sandbox/tmp when extraction or hash check fails | pending | - | cmd:python scripts/verify.py --only installer | - |
| F6 | Test-SharedPython assigns the automatic `$args` variable | pending | - | cmd:python scripts/verify.py --only standalone | - |
| F7 | No static analysis in the gate: add ruff (Python) and PSScriptAnalyzer (PowerShell) checks to verify.py and CI | pending | F6 | cmd:python scripts/verify.py --only lint | - |
| F8 | triage has no route for game audio (Wwise BKHD/AKPK, FMOD FSB5, Bink), Total War packs, MSI/OLE, ISO, xz/bz2/zstd/lz4, NSIS/Inno installers, Godot PCK embedded in an exe; vgmstream/rpfm analyzers are unreachable | pending | F1 | cmd:python scripts/verify.py --only triage | - |
| F9 | pe-recon misses delay-load imports, exports, PDB (CodeView) path, mitigation flags and TLS callbacks; marker scan lowercases a full copy and makes ~20 passes | pending | - | cmd:python scripts/verify.py --only pe-recon,kit-tools | - |
| F10 | Two different folders with the same name share one triage workspace (`<name>-folder`) | pending | - | cmd:python scripts/verify.py --only triage | - |
| R1 | VERSION 1.26.0, docs, CHANGELOG, full gate, verifier, push, exact-SHA checks, release, asset hash, live install + Doctor | pending | all | file:VALIDATION.md | - |

## Decisions / findings

- F1: `kit/triage.py:419` matches `*/*_dir.vpk` as `source`; the Titanfall 2 primary target `vpk/englishclient_frontend.bsp.pak000_dir.vpk` identifies as `respawn-vpk`, but the LZHAM note (`triage.py:598`) only fires in file mode. Reproduced on the installed game: `format.id=source`, tools `source2viewer-cli, bspsrc, crowbar`, notes `[]`.
- F2: MCP spec 2026-07-28 removed the `initialize` handshake; a server that does not support the requested version returns JSON-RPC error -32022 listing its versions (researcher, modelcontextprotocol.io/specification/2026-07-28/basic/versioning). `_mcp_result` (`kit/ghidra_mcp_up.py:226`) reports any error object as "initialize response missing result". LaurieWired/GhidraMCP 2.0 (2026-10-10) is the project that serves `/health` and FastMCP `ghidra-mcp` on 8081; its envelope matches the probe.
- F3: `Maintain.ps1:327` `$failures | ForEach-Object { Write-Error $_ }` with `$ErrorActionPreference = 'Stop'` throws on the first item.
- F5: `Install-GitHubZipTool`, `Install-RenderDocTool`, `Install-GitHubArchive`, `Install-FighterFactory` remove `$zip` only after success; `Get-PublishedHash` never removes the `.sha256` file it downloads.
- F9: optimisation target: one case-insensitive compiled regex over the bytes instead of `data.lower()` plus one `in` pass per needle; before/after timed on a large real executable.
- Backroom second opinion (local Qwen3-14B, 2026-12-08): agreed with F1-F9 ranking, added nothing new beyond PDB/TLS/delay-import emphasis.
- Left deliberately: user-scope REA/Craft Anything MCP registrations (owner decision 2026-12-03); in-place npm/pip rebuild window (venvs embed absolute paths, so a staged venv cannot be moved into place; candidate for npm only).
- Cleanup report (dry run, owner approval pending): `maintain.cmd` lists the stale items; 4 `sandbox/tmp/local-*` folders from 2026-12-03 predate the U4 fix.

## Standing items (carried forward)

1. Track rea-agents releases; bump the exact pin only after an isolated install plus `rea doctor`, a real analysis and `rea mcp doctor` pass.
2. Track Craft Anything releases; bump the asset pattern when upstream changes the portable zip name, and re-run the `clean-room` check.
3. Keep sibling owners (`Ai tools` Forges, Unity MCPs, Blender, `Bundle-Splits`) as documented links, not copied toolchains.
4. Keep this file to open work only; finished work goes to CHANGELOG.md.
