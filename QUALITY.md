# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 1.30.3
Commit: e9d44ca6aff9
Date: 2026-12-31
Assessor: claude-opus-5-6
Verdict: usable-with-gaps
Bar: Mature single-purpose analysis CLIs (REA's own doctor and evidence envelopes, Detect It Easy for file identification, ruff/gh for JSON CLIs); no comparable all-in-one Windows analysis workbench was benchmarked

| Dimension | Score | Evidence |
|---|---|---|
| Reverse API Engineer 0.20.0 (1.30.3) | 4 | run: 0.19.0 and 0.20.0 side by side in clean environments (`--version`, help, `list`, `agent --dry-run`, the new `--limit 0` refusal); vendored guide equal to the tag; full gate 24 of 24. Not run: a capture with a model, so hiding credentials and the missing `./scripts` copy are taken from the release notes and help. |
| Frida sink recipe (1.30.2) | 4 | compare: the removed call, the wrong backtrace name and the counter were each reproduced on Frida 17.26.2 before the change. Not checked: the swap-chain snippet inside a game. |
| Works as asked (every requested feature, end to end) | 4 | run (1.30.0): ten tools installed on the live kit and nine of them run on a real file; `re-triage --deep` run on a native exe, a .NET game, a Go program, Python 3.12 bytecode, a JavaScript bundle, an Electron game and an IL2CPP game. Gap: me3 only started (no FromSoftware game here); de4dotEx was not tried on a file it recognises |
| Output quality (look, feel, sound, craft against the bar) | 4 | compare (1.30.0): triage over 68 installed game and app folders, before under half recognised, now all but 11, several of which are not games; every Unity game names its version. Gap: a few one-off engines (Noita, Darkest Dungeon, Castle Crashers) stay unknown |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | run (1.30.0): the handed-out commands match the installed tools' own help (47 checked); deep runs exposed and fixed three faults (Il2CppDumper writing into its own folder, REA's Ghidra deadline, failures without a reason); an independent check before release found ten more, one of them serious (a file name could run commands through cmd.exe, in every earlier version), and each now has a fix and, where it is code, a regression test. Gap: capa and FLOSS can hit the time limit on programs of a few MB |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: ruff and PSScriptAnalyzer 0 findings in the gate; formats and engines moved out of code into `kit/formats.json`; version facts kept in one page. Gap: `Install-Modkit.ps1` is about 2,500 lines in one script and `kit/triage.py` has passed 1,300 |
| Install, docs and packaging (a stranger can use it) | 4 | run (1.30.0): the delivery suite extracts the archive and runs its self-test; the documented install ran on the live kit. Gap: no install on a clean second machine |
| Evidence (what was really run or seen, not assumed) | 4 | run (1.30.1): games built with Godot 4.8, Unity 6000.7 and Unreal 5.9 given to GDRE, AssetRipper, UnityPy, repak and retoc; results in `docs/compatibility.md`; quick gate locally, full gate on CI. run (1.30.0): full gate, live template check, real-target runs above. Not run: a paid web-API capture, a real GhidraMCP bridge, the pcap reader (needs TShark) |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- Assets of a Unity 6000.7 game (AssetRipper) and containers of an Unreal 5.9 game (retoc) cannot be read with the installed tools yet.
- Several of the new decompilers have hard limits upstream: pycdc from Python 3.12 on, unluac on LuaJIT 2.0, ree-pak without a path list.
- Respawn VPKs (Titanfall 2 / Apex) are detected but not extractable with a kit tool.
- `unity-export` of a whole large game was not measured; it loads everything into memory.

## Not checked
- me3 launching a real game, de4dotEx cleaning a protected assembly.
- A real GhidraMCP bridge; offline fixtures only.
- REA's runtime observers and its firmware/UEFI readers on a real image.

## Next to raise the score
- A FromSoftware game and a protected .NET sample for the two unproven tools; a kit command for Respawn VPKs; a TShark-backed pcap fixture.
