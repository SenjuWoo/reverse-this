# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.29.0
Commit: 5b574c6388d7
Date: 2026-12-22
Assessor: claude-opus-5-6
Verdict: usable-with-gaps
Bar: Mature single-purpose analysis CLIs (REA's own doctor and evidence envelopes, Detect It Easy / pefile for PE facts, ruff/gh for JSON CLIs and lint discipline); no comparable all-in-one Windows analysis workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run (1.29.0): `rethis unity-export` on a copied 2.6 MB game bundle: 239 files (11 GLB, 4 PNG) in 1.4 s, `--project` 176 files, a non-bundle and a filled output folder both refused with exit 1; live `rethis doctor` 98 ok, 0 failed. Gap: Respawn VPK is still a note, not an extraction command |
| Output quality (look, feel, sound, craft against the bar) | 4 | compare (1.29.0): 30 everyday requests before and after: before, "extract music from a wem bank" listed pyinstxtractor first and "unlock the fps cap" eight unrelated tools; now 25 of them are pinned to the right first tool by a test and two to an empty list; `next` carries the real arguments. Gap: routes are keywords, so an unusual phrasing still falls back to catalog words |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: `python tests/test_live_templates.py` 40 handed-out commands match the installed tools' own help (it found GoReSym `-f`, and a manual check found the AssetRipper, UndertaleModCli and WolvenKit commands wrong). Gap: diec, GUI tools and quickbms are not covered by that check |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: ruff and PSScriptAnalyzer 0 findings in the gate; four prose-pinning suites removed, their real checks live in `tests/test_catalog.py`. Gap: `Install-Modkit.ps1` is about 2,530 lines in one script |
| Install, docs and packaging (a stranger can use it) | 4 | run (1.28.x): documented install under Windows PowerShell 5.1, published asset equal to a local rebuild; run (1.29.0): the delivery suite extracts the archive and runs its self-test. Gap: 1.29.0 is not yet installed on a live kit; a cold-disk reinstall re-hashes 1.5 GB |
| Evidence (what was really run or seen, not assumed) | 4 | run (1.29.0): full gate on the final tree, the live template check, real exports, Reverse API Engineer 0.18.0 in an isolated venv (`--version`, `list --json`, `agent --dry-run --headless` all checks ok). Not run: a paid capture with it, a real GhidraMCP bridge, TShark-backed pcap |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool.
- `unity-export` of a whole large game was not measured; it loads everything into memory.
- The pcap route needs TShark, which is not installed here, so the reader was never run.
- `Restore-PortableData` has not yet run through a real version bump.

## Not checked
- Live tool smoke for the catalog tools this release did not touch.
- A real GhidraMCP bridge (2025-11-25 or 2026-07-28); offline fixtures only.
- REA's runtime observers (`sample-windows-process`, `observe-native-ui`) and its firmware/UEFI readers on a real image.

## Next to raise the score
- A kit command around the game's own LZHAM-alpha decoder for Respawn VPKs; an install-bump rehearsal through `Restore-PortableData`; a TShark-backed pcap fixture.
