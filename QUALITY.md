# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.27.0
Commit: 7a1f6df
Date: 2026-12-14
Assessor: Hermes builder session, from the full gate on this tree, the live kit install, REA 7.1.0 and Craft Anything 0.7.0 doctor runs, and real files through the new readers; CI and the published asset are recorded in STATE.md after the push
Verdict: usable-with-gaps
Bar: Mature single-purpose analysis CLIs (REA's own doctor and evidence envelopes, Detect It Easy / pefile for PE facts, ruff/gh for JSON CLIs and lint discipline); no comparable all-in-one Windows analysis workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 4 | run: live install 95 ok 0 failed at 1.27.0; `-Doctor -Json` ok, 97 tools, 0 failures; `rea` 7.1.0 `doctor --provider ghidra` healthy on Ghidra 12.2 + JDK 25, `list-procedures` 853 procedures on a `notepad.exe` copy, `rea mcp doctor` 285 tools / 6 prompts; real files through the routed readers (21 MB `.evtx`, `.lnk`, `.pyc`, `.nupkg`, `gh.exe`, `Microsoft.Build.dll`) all exit 0; `re-triage --run` on the evtx kept `rea.json` in 0.99 s and reported the budget note. Gap: Respawn VPK still a note, not an extraction command |
| Output quality (look, feel, sound, craft against the bar) | 3 | seen: triage now prints the subcommand that fits the format instead of one generic line, and every REA artifact parses (`--json`); REA's retained-summary envelope is surfaced as a note rather than passed off as a full record; `inspect-il2cpp-metadata` leads on v24/27/29/31/39 with Cpp2IL taking over above v31. Gap: each new format was proven on one real file; the pcap route depends on TShark, which is not installed here, so it is unexercised |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: `python scripts/verify.py` 26 passed @ 7a1f6df (foreground; a promoted background run picked a Python without capstone and failed aob-gen there only); 36 triage tests including the new format, ZIP-family, route and IL2CPP-version cases; 1.26.0 fuzz evidence unchanged (4,500 mutated PEs, 1,429 System32 files, 31 real NSIS installers). Gap: the pickle check is suffix-bounded on purpose, so a renamed `.pkl` stays unknown |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: ruff and PSScriptAnalyzer 0 findings in the gate; the per-format command lives in one table (`REA_COMMANDS`) with a test that every entry names a real format and carries `--json`; the installer's carry-over is one generic `portable_data` field rather than a tool special case. Gap: `Install-Modkit.ps1` is one ~2,260-line script |
| Install, docs and packaging (a stranger can use it) | 4 | run: live install 95 ok / 0 failed, Doctor clean, installed `re-triage` reports kit 1.27.0; `rea` and `craft-anything` replaced in place with rollbacks kept; Craft Anything's `CraftAnythingData` survived the 0.7.0 replacement (restored by hand this pass, automatic from now on) and 0.7.0 reads the old config unchanged. Docs: AGENTS, binary-analysis, clean-room, tools, compatibility, coverage, companions, standalone, kit/README all carry the 1.27.0 pins and the REA-first policy |
| Evidence (what was really run or seen, not assumed) | 4 | run: gate 26/26, live install, live Doctor, REA doctor + real analysis + MCP doctor, six real files through six readers, one `--run` artifact inspected, Craft Anything doctor with four AI backends answering and 40 MCP tools in deep mode. Not run: PowerShell 7 locally, a real GhidraMCP bridge, TShark-backed pcap, live tool-smoke this pass |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool.
- One real file per new format: `.evtx`, `.lnk`, `.pyc`, `.nupkg`, Go and .NET were exercised, but SWF, Android sparse/super, `ar`, GB/GBA and MetaTrader routes exist only as documented REA commands.
- The pcap route needs TShark, which is not installed here, so triage reports it unavailable and the reader was never run.
- Craft Anything's engine store is only proven to survive a bump by this pass's manual restore plus the new code path; no bump has run through `Restore-PortableData` yet.

## Not checked
- A real GhidraMCP bridge (2025-11-25 or 2026-07-28); offline fixtures only.
- PowerShell 7 on this machine (CI runs it).
- REA's runtime observers (`sample-windows-process`, `observe-native-ui`) and the firmware/UEFI readers.

## Next to raise the score
- A kit command around the game's own LZHAM-alpha decoder for Respawn VPKs; a second real file for each new reader; an install-bump rehearsal that proves `Restore-PortableData` end to end; a TShark-backed pcap fixture.
