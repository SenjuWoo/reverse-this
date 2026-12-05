# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.25.0
Commit: 47021001680b
Date: 2026-12-04
Assessor: claude-opus-5-5, from this release's gate, live install, Doctor JSON and real-target runs (builder session, not an independent reviewer)
Verdict: usable-with-gaps
Bar: Mature single-purpose RE CLIs (ruff/uv for cold start and JSON output, gh --json, Cpp2IL and Il2CppDumper themselves); no comparable all-in-one Windows RE workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run: live `Install-Modkit.ps1 -NoUpdate` 95 ok 0 failed; `-Doctor -Json` 97 ok 0 failed; real targets: Unity 6000.3 v39 game -> cpp2il exit 0, 159 DLLs; Titanfall 2 `_dir.vpk` -> respawn-vpk. Gap: no Respawn VPK extractor in the kit |
| Output quality (look, feel, sound, craft against the bar) | 3 | seen: triage notes name the exact setting/route; Doctor names cause and fix. Gap: Respawn VPKs and v39 metadata get a note and a manual route, not a one-command extraction |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: `python scripts/verify.py` 23 passed @ 4702100 (truncated/garbage headers, junction-safe retention, early Doctor failure JSON); verifier probes on 1.24.0 found one revision-regex defect, fixed. Gap: PSScriptAnalyzer and ruff not run |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: one suite table in `scripts/verify.py`, CI calls it; file: catalog guard tests keep docs/tools.md and the catalog in step. Gap: `Install-Modkit.ps1` is one large script |
| Install, docs and packaging (a stranger can use it) | 4 | run: CI and release green @ 4702100; release zip sha256 193ab905... equals a local rebuild and SHA256SUMS; file: README, docs/tools.md, CHANGELOG 1.25.0 |
| Evidence (what was really run or seen, not assumed) | 3 | run: real installs, Doctor and real targets as above. Not run for 1.25.0: independent verifier pass, `verify.py --live` tool smoke, Cpp2IL on metadata v32-v38 |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool; the user must script the game's own LZHAM decoder.
- Il2CppDumper stays first for metadata v31 and below; Cpp2IL is a preview build pinned by hand.

## Not checked
- Independent verifier pass for 1.25.0 (skipped: owner near usage limit).
- `python scripts/verify.py --live` tool smoke, PSScriptAnalyzer and ruff (not installed locally).
- Cpp2IL on metadata v32-v38 (no such game installed).

## Next to raise the score
- Run the live tool smoke and an independent verifier once, and add a Respawn VPK extractor (or a kit script around the game's decoder) so the note becomes a command.
