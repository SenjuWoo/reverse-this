# Plan

Open work only. Finished work is in `CHANGELOG.md`; the current state is in `STATE.md`. The last plan with finished rows (the 1.26.0 audit) is `git show 12e5c71:PLAN.md`.

| ID | Task | Status | Owner | Verify | Notes |
|---|---|---|---|---|---|
| O1 | Prune the live kit's aged rollbacks with the 1.28.0 rule: `maintain.cmd -Apply` (dry run 2026-12-15: 43 items, 1,465 MB, six rollbacks older than 14 days whose tool verifies, 37 stale `sandbox/log/audit-*` files) | open | owner approval | cmd:maintain.cmd (dry run lists 0 aged rollbacks afterwards) | Deletes data on the owner's disk, so it waits for the owner; rollbacks of tools that do not verify and the only copy of carried portable data are kept by the rule |
| O2 | Respawn VPK (Titanfall 2 / Apex) extraction as a kit command around the game's own LZHAM-alpha decoder | deferred | kit | cmd:python scripts/verify.py --only triage | Detected and noted by triage today; needs a real game install to prove |
| O3 | Stage npm/pip tool updates beside the live folder and swap at the end, so a companion never sees a tool without `node_modules` during a 2-3 min rebuild | deferred | kit | cmd:python scripts/verify.py --only installer | venvs embed absolute paths; npm only is the candidate |
| O4 | Record a real GhidraMCP bridge handshake (2025-11-25 or 2026-07-28) | deferred | kit | cmd:sandbox\bin\ghidra-mcp-up.cmd --launch | Offline fixtures only today; needs a configured bridge |
| O5 | Rehearse an install bump through `Restore-PortableData` end to end (Craft Anything carried data) | deferred | kit | cmd:Install-Modkit.ps1 -Only craft-anything (on a version bump) | Only proven by the 1.27.0 manual restore plus tests |
| O6 | A cold-disk no-op reinstall still re-hashes about 1.5 GB of receipt-bound files (minutes on this hard disk; 8 s warm) | deferred | kit | cmd:Install-Modkit.ps1 -NoUpdate (timed) | Faster cold runs need trusting size+mtime instead of SHA-256, which weakens the integrity check; not done without an owner decision |
| O7 | Starter Bundle: `Install-ReverseThis.ps1` runs this installer without `-NoUpdate` and a second Doctor, and it and `TOOLS/Test-Installed-State.ps1` pass a PowerShell 7 module path to Windows PowerShell 5.1 | open | Starter Bundle | cmd:bundle install of the reverse pack under pwsh 7 | Other owner; this kit now strips the inherited path itself, so the failure is gone on this side |

## Standing items

1. Track rea-agents releases; bump the exact pin only after an isolated install plus `rea doctor`, a real analysis and `rea mcp doctor` pass.
2. Track Craft Anything releases; bump the asset pattern when upstream changes the portable zip name, and re-run the `clean-room` check.
3. Keep sibling owners (`Ai tools` Forges, Unity MCPs, Blender, `Bundle-Splits`) as documented links, not copied toolchains.
4. Keep this file to open work only; finished work goes to `CHANGELOG.md`.
