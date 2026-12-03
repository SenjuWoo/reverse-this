# Plan (2026-12-03 upgrade audit of 1.22.1; target 1.23.0)

Baseline @ abd04a9 (v1.22.1): 13 Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites pass under Windows PowerShell 5.1; remote ci/release green on abd04a9; alerts 0/0/0; no open PRs or issues; every pinned upstream current (`check_upstreams`). No red baseline. PowerShell 7, ruff and PSScriptAnalyzer are not installed on this machine (CI covers PowerShell 7).

The previous plan (1.22.1 repair, all rows complete) is `git show abd04a9:PLAN.md`.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| U1 | Doctor passes a tool whose bound runtime (JDK, .NET, Node, Python, venv base) is gone | pending | - | cmd:python scripts/verify.py --only standalone | - |
| U2 | Doctor failures carry cause group + fix command; `-Doctor -Json` is one document with `failures` | pending | U1 | cmd:python scripts/verify.py --only standalone | - |
| U3 | Rollback copies never pruned by the installer; Maintain kept two per tool and never grouped `source-<version>` | pending | - | cmd:python scripts/verify.py --only installer,maintain | - |
| U4 | Local-script installs leak an empty `sandbox/tmp/local-*` folder per run | pending | - | cmd:python scripts/verify.py --only installer | - |
| U5 | No single verify command; CI, maintenance workflow and VALIDATION.md each kept their own suite list | pending | - | cmd:python scripts/verify.py | - |
| U6 | Doctor walks each tool tree up to three times with Get-ChildItem | pending | - | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1 -Doctor | - |
| U7 | Release zip bytes differ between hosts (deflate depends on the Python build's zlib) | pending | - | cmd:python scripts/verify.py --only delivery | - |
| U8 | AGENTS.md carries the 85-row tool table in every session; table missed 5 shims | pending | - | cmd:python scripts/verify.py --only catalog | - |
| U9 | `modkit.log` never rotates (26k lines) | pending | - | cmd:python scripts/verify.py --only installer | - |
| U10 | `pe-recon --help` exits 2; `re-triage` has no `--version` | pending | - | cmd:python scripts/verify.py --only pe-recon,triage,kit-tools | - |
| U11 | Stale tracked files `AUDIT.md`, empty `CURRENT.txt`; STATE.md is 14.5 KB of history | pending | - | file:STATE.md | - |
| R1 | VERSION 1.23.0, full gate, verifier, push, exact-SHA checks, release, asset hash equals a local rebuild | pending | all | file:VALIDATION.md | - |
| R2 | Install 1.23.0 on the live kit + Doctor (first automatic prune: owner agrees first) | pending | R1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1 -Doctor -Json | - |

## Decisions / findings

- U1: live shims bind `C:\Program Files\Microsoft\jdk-25.0.5.21-hotspot` (11 shims), `C:\Program Files\nodejs` (3), `C:\Program Files\dotnet` (1) and an absolute `python.exe` (4); `Install-Modkit.ps1` Doctor block checked receipts, payload and shim hashes only. A JDK patch update renames that folder. A plain `-Only <id>` run rewrites shims (`Test-AlreadyInstalled` calls `Install-Shims`), so that is the fix command; a venv on a missing base needs `-Force`.
- U3: `Install-Modkit.ps1` wrote `sandbox/backups/<id>-<guid>` on every replaced payload (`Move-FlattenedStage`, `Install-One`) and never removed one: 33 copies, 1,837,296,457 bytes on the live kit. `Maintain.ps1` kept two per tool and grouped `source-1.22.1-<guid>` by version, so source rollbacks were never stale. A moved folder keeps its old timestamps, so rollbacks are now stamped when set aside. Rule chosen: newest copy per tool kept unconditionally (a 14-day expiry was drafted and dropped in review: it could delete the only rollback), one manifest snapshot; a failed tool keeps all; a copy containing a link is refused (Windows PowerShell 5.1 deletes through nested junctions). Resolves the lesson `keep one rollback, prune older releases and backups`.
- U6: warm-cache Doctor on the live kit (96 tools, 82,472 files, hard disk): 10.1 s at abd04a9, 5.0 s after, identical output (`Compare-Object` empty). Cold runs measured 92-295 s for either build: disk-bound, and other sessions' `rea-mcp` servers were reading the same disk. No cold-run claim is made.
- U7: Python 3.14 on Windows ships zlib-ng 1.3.1; CI's 3.12 on Linux ships zlib. Stored entries remove the compressor: 205,005 -> 565,792 bytes at abd04a9. Proven on the check branch at 068c6ef: Linux Python 3.12, Windows Python 3.14 under both PowerShell hosts and the local build all gave sha256 `380590ba...e654` (ci run 47224365299).
- U8: AGENTS.md 21,021 -> 14,401 bytes; table moved verbatim to `docs/tools.md` (ships in the product: `docs/` is packaged). Guard found shims with no row: `ilspy`, `texdiag`, `texassemble`, `qrenderdoc`, `peview`.
- Left deliberately: the live user-scope REA/Craft Anything MCP registrations (owner decision 2026-12-03; 12 idle `rea mcp` servers were running during this audit, one per agent session); `$args` reassignment in `Test-SharedPython`; installer tests still write fixtures under the checkout's `sandbox/tmp`.
- Cleanup report (dry run, not applied): `maintain.cmd` lists about 45 stale items (19 old rollbacks, 5 manifest snapshots, 4 pointer backups, 12 leaked temp folders, 3 smoke runs, 1 cache). 32 `audit-*` scratch files (45 KB) from earlier sessions sit in `sandbox/log`; they are not installer-owned.

## Standing items (carried forward)

1. Track rea-agents releases; bump the exact pin only after an isolated install plus `rea doctor`, a real analysis and `rea mcp doctor` pass.
2. Track Craft Anything releases (catalog at 0.6.1); bump the asset pattern when upstream changes the portable zip name, and re-run the `clean-room` check.
3. Keep sibling owners (`Ai tools` Forges, Unity MCPs, Blender, `Bundle-Splits`) as documented links, not copied toolchains.
4. Keep this file to open work only; finished work goes to CHANGELOG.md.
