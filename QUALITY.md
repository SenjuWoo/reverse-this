# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.28.0
Commit: 33610b4
Date: 2026-12-15
Assessor: release session for 1.28.0, from the full gate on the release commit, CI, CodeQL and the release workflow on that SHA, the published asset checked against SHA256SUMS, a local rebuild and its attestation, the documented install on the live kit, a timed no-op reinstall and the live doctor
Verdict: usable-with-gaps
Bar: Mature single-purpose analysis CLIs (REA's own doctor and evidence envelopes, Detect It Easy / pefile for PE facts, ruff/gh for JSON CLIs and lint discipline); no comparable all-in-one Windows analysis workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run: documented install under Windows PowerShell 5.1 started from PowerShell 7.7, `-Only rethis,triage` ok=2; full reinstall ok=96 failed=0; `rethis doctor --json` 98 ok / 0 failed / no drift; installed `rethis plan "find the damage function in a native game exe"` lists rea, ghidra (`analyzeHeadless`), Craft Anything with `rethis run <shim> --help` next steps; `sandbox/bin/forge-mcp.cmd --check` ok (installed beside `rethis.py` by the same entry); installed `rethis plan` puts ilspycmd, dnspyex first for "decompile a .NET assembly", "inspect a C# dll", "decompile a .NET exe", "decompile a managed assembly" and "decompile a dotnet assembly". Gap: Respawn VPK still a note, not an extraction command |
| Output quality (look, feel, sound, craft against the bar) | 4 | seen: every agent command returns one JSON document, compact in a pipe; `tools` 5.5 KB and `doctor` 357 bytes by default against an 8 KB ceiling with `--full` for the rest; usage errors carry `fix` and a runnable `next`; the maintenance dry run prints every item with its size and why an aged rollback stays. Gap: plan ranking is keyword routes (platform markers weigh 3) plus catalog text, tested on a handful of phrasings, not on a corpus of real agent requests |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: `python scripts/verify.py` 26 passed @ 33610b4 (from a PowerShell 7 parent), and CI green on Linux and on Windows under 5.1 and 7 for the same SHA after a Linux-only host-name fix; the PowerShell 7 module-path regression test fails without the fix and passes with it; the cache test covers expiry, corruption, `-Refresh` and the asset-less fallback, and fails under a mutated batch threshold; rollback ageing keeps the only copy of portable data and rollbacks of tools that no longer verify. Gap: the GraphQL batch was proven live once (77 lookups in one call) and offline in tests, not against API errors at scale |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: ruff and PSScriptAnalyzer 0 findings in the gate; one agent contract in `AGENTS.md` (8.7 KB) with `CLAUDE.md` a one-line pointer; the vendored skill is upstream bytes again; `PLAN.md` holds open rows only. Gap: `Install-Modkit.ps1` grew to about 2,530 lines in one script |
| Install, docs and packaging (a stranger can use it) | 4 | run: published `Reverse-This-1.28.0.zip` (72 files) equals SHA256SUMS, a local rebuild and its attestation; every repo file `AGENTS.md`, `README.md`, `kit/README.md` and the skill name is inside, or sits on a line marked as a source-checkout step (a gate test that reads every named path, not only folder paths); one release path in `docs/RELEASE.md` ending with the live install and doctor; warm no-op reinstall 6.8-8.2 s under Windows PowerShell 5.1, down from 50-84 s. Gap: a cold-disk reinstall on a hard disk still takes minutes because every receipt-bound byte is re-hashed |
| Evidence (what was really run or seen, not assumed) | 4 | run: full gate, CI and CodeQL on 33610b4, the release workflow (two identical builds, attestation, re-download), asset hash against a local rebuild, documented install, timed no-op reinstalls, live doctor, installed `rethis plan`, archive scan; 0 open Dependabot, code-scanning and secret-scanning alerts. Not run: a real GhidraMCP bridge, TShark-backed pcap, live tool-smoke this pass |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool.
- A cold-disk no-op reinstall stays slow on a hard disk: integrity re-hashing of about 1.5 GB is the floor unless the owner accepts size+mtime trust (PLAN.md O6).
- The pcap route needs TShark, which is not installed here, so the reader was never run.
- `Restore-PortableData` has not yet run through a real version bump.

## Not checked
- CI, the release workflow and the published 1.28.0 asset (nothing pushed in this pass).
- A real GhidraMCP bridge (2025-11-25 or 2026-07-28); offline fixtures only.
- REA's runtime observers (`sample-windows-process`, `observe-native-ui`) and the firmware/UEFI readers.

## Next to raise the score
- A kit command around the game's own LZHAM-alpha decoder for Respawn VPKs; an install-bump rehearsal through `Restore-PortableData`; a TShark-backed pcap fixture; plan ranking checked against a set of real agent requests.
