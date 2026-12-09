# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.26.1
Commit: c93cb50bbd23
Date: 2026-12-09
Assessor: Hermes builder session, from this release's gate @ 4d5855a, exact-SHA CI and release on c93cb50, live Doctor and a real re-triage run; commit c93cb50 has the same product files as 4d5855a (QUALITY.md is not a product file); product files unchanged from 1.26.0 except the README hero wording
Verdict: usable-with-gaps
Bar: Mature single-purpose RE CLIs (Detect It Easy / pefile for PE facts, vgmstream for audio, ruff/gh for JSON CLIs and lint discipline); no comparable all-in-one Windows RE workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run: live `-NoUpdate` 95 ok 0 failed; `-Doctor -Json` 97 ok 0 failed; real targets through installed shims: Titanfall 2 -> `respawn` + LZHAM note, Noita `.bank` -> fmod-bank with vgmstream exit 0, d3d12.dll -> 18 exports incl. D3D12CreateDevice, PDB key, mitigations; 16 real .bik/.bk2 detected (verifier). Gap: Respawn VPK still a note, not an extraction command |
| Output quality (look, feel, sound, craft against the bar) | 3 | seen: a 304 MB game executable lost its nProtect/Ricochet false hits (PunkBuster + Denuvo remain); notes name the exact route. Gap: Ren'Py RPA, NSIS-with-Godot and Total War packs checked on synthetic fixtures only; markers are string leads, not a protection detector like DIE |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: `python scripts/verify.py` 25 passed @ 4d5855a (1.26.1 tree); 1.26.0 evidence unchanged: verifier: 4,500 fuzzed PE mutations all returned JSON, 1,429 System32 files with no false NSIS/Godot hit, 31 real NSIS uninstallers detected; 6 reproducers for fixed bugs. Gap: pe-recon not cross-checked against pefile/dumpbin |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: ruff 0.17.6 and PSScriptAnalyzer 1.25.0 (5.1 and 7.6 in CI) 0 findings; one suite table in verify.py. Gap: `Install-Modkit.ps1` is one ~2,200-line script |
| Install, docs and packaging (a stranger can use it) | 4 | run: release v1.26.1 asset sha256 653bd664... = SHA256SUMS.txt = local rebuild from c93cb50; attestation verified (exit 0); CI 8/8 green on c93cb50; live `-NoUpdate` 95 ok, 0 failed, Doctor passed, installed `re-triage` reports kit 1.26.1. Docs-only patch: product files unchanged from 1.26.0 except the README hero |
| Evidence (what was really run or seen, not assumed) | 4 | run: 1.26.1 gate 25 passed @ 4d5855a, exact-SHA CI/release on c93cb50, live `-NoUpdate` + Doctor, real `re-triage` shim run; 1.26.0 evidence unchanged (tool-smoke, real targets, timing). Not run: PowerShell 7 locally, a real GhidraMCP bridge, live tool-smoke this pass (docs-only) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool.
- Several new triage formats (Ren'Py RPA, NSIS with embedded Godot, Total War, zstd/xz/ISO) are proven on synthetic files only.
- pe-recon's protection markers are whole-word string leads; all-caps runs without a separator (`USEDENUVO`) are now missed by design.

## Not checked
- A real GhidraMCP bridge (2025-11-25 or 2026-07-28); offline fixtures only.
- PowerShell 7 on this machine (CI runs it: installer (pwsh) green on ce34021).
- pe-recon field values against an independent PE parser.

## Next to raise the score
- A kit command around the game's own LZHAM-alpha decoder for Respawn VPKs; real-file checks for RPA, NSIS+Godot and Total War packs; a pefile cross-check fixture for pe-recon.
