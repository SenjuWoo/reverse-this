# Plan (2026-12-03 upgrade audit of 1.22.1; released as 1.23.0)

Baseline @ abd04a9 (v1.22.1): 13 Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites pass under Windows PowerShell 5.1; remote ci/release green on abd04a9; alerts 0/0/0; no open PRs or issues; every pinned upstream current (`check_upstreams`). No red baseline. PowerShell 7, ruff and PSScriptAnalyzer are not installed on this machine (CI covers PowerShell 7).

The previous plan (1.22.1 repair, all rows complete) is `git show abd04a9:PLAN.md`.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| U1 | Doctor passes a tool whose bound runtime (JDK, .NET, Node, Python, venv base) is gone | complete | - | cmd:python scripts/verify.py --only standalone | cmd:python scripts/verify.py --only standalone @ f34fd12 exit=0; live -Doctor -Json: 96 ok, 0 failed |
| U2 | Doctor failures carry cause group + fix command; `-Doctor -Json` is one document with `failures` | complete | U1 | cmd:python scripts/verify.py --only standalone | cmd:python scripts/verify.py --only standalone @ f34fd12 exit=0 (toolchain, healthy and early-failure JSON cases) |
| U3 | Rollback copies never pruned by the installer; Maintain kept two per tool and never grouped `source-<version>` | complete | - | cmd:python scripts/verify.py --only installer,maintain | cmd:python scripts/verify.py --only installer,maintain @ f34fd12 exit=0; real isolated install pruned 4 seeded items |
| U4 | Local-script installs leak an empty `sandbox/tmp/local-*` folder per run | complete | - | cmd:python scripts/verify.py --only installer | cmd:python scripts/verify.py --only installer @ f34fd12 exit=0; real isolated install left 0 entries in sandbox/tmp |
| U5 | No single verify command; CI, maintenance workflow and VALIDATION.md each kept their own suite list | complete | - | cmd:python scripts/verify.py | cmd:python scripts/verify.py @ f34fd12 exit=0 (23 passed); ci run 47225049545 success on Linux, powershell, pwsh |
| U6 | Doctor walks each tool tree up to three times with Get-ChildItem | complete | - | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1 -Doctor | cmd:Install-Modkit.ps1 -Doctor @ f34fd12 exit=0; warm 10.1 s -> 5.0 s, identical output |
| U7 | Release zip bytes differ between hosts (deflate depends on the Python build's zlib) | complete | - | cmd:python scripts/verify.py --only delivery | cmd:python scripts/verify.py --only delivery @ f34fd12 exit=0; local build sha256 f11fadb0...0e3a equals the published asset |
| U8 | AGENTS.md carries the 85-row tool table in every session; table missed 5 shims | complete | - | cmd:python scripts/verify.py --only catalog | cmd:python scripts/verify.py --only catalog @ f34fd12 exit=0; AGENTS.md 21,021 -> 14,401 bytes |
| U9 | `modkit.log` never rotates (26k lines) | complete | - | cmd:python scripts/verify.py --only installer | cmd:python scripts/verify.py --only installer @ f34fd12 exit=0; real isolated install rolled a 3 MB log to modkit.log.1 |
| U10 | `pe-recon --help` exits 2; `re-triage` has no `--version` | complete | - | cmd:python scripts/verify.py --only pe-recon,triage,kit-tools | cmd:python scripts/verify.py --only pe-recon,triage,kit-tools @ f34fd12 exit=0; shims: pe-recon --help exit 0, re-triage --version |
| U11 | Stale tracked files `AUDIT.md`, empty `CURRENT.txt`; STATE.md is 14.5 KB of history | complete | - | file:STATE.md | file:STATE.md @ f34fd12 (14,565 -> 4,3xx bytes); AUDIT.md and CURRENT.txt removed |
| R1 | VERSION 1.23.0, full gate, verifier, push, exact-SHA checks, release, asset hash equals a local rebuild | complete | all | file:VALIDATION.md | file:VALIDATION.md (1.23.0 section); release run on f34fd12 success; v1.23.0 -> f34fd12; asset sha256 f11fadb0...0e3a = SHA256SUMS = local rebuild; alerts 0/0/0 |
| R2 | Install 1.23.0 on the live kit + Doctor (first automatic prune: owner agrees first) | complete | R1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File Install-Modkit.ps1 -Doctor -Json | cmd:Install-Modkit.ps1 -NoUpdate @ 9514847 exit=0 (94 ok, 25 rollback items pruned); cmd:Install-Modkit.ps1 -Doctor -Json @ 9514847 exit=0 (96 ok, 0 failed); cmd:Maintain.ps1 -Apply exit=0 |
| L1 | Lesson: Il2CppDumper (last release v6.7.46, reads metadata v16-v31) rejects Unity 6000.3 metadata v39; route v39 to the pinned Cpp2IL preview, keep the string-table fallback | pending | - | cmd:python scripts/verify.py --only triage,catalog | - |
| L2 | Lesson: UnityPy fails every stripped-version bundle until `UnityPy.config.FALLBACK_UNITY_VERSION` is set; triage prints the version and the setting | pending | - | cmd:python scripts/verify.py --only triage | - |
| R3 | VERSION 1.24.0, full gate, push, exact-SHA checks, release, asset hash, live install + Doctor | pending | L1, L2 | cmd:python scripts/verify.py | - |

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
