# Plan (2026-12-01 audit; 1.19.2 released, 1.20.0 routing; 1.21.0 released 2026-12-02)

Baseline @ 96c8389: 13 Python suites, 7 PowerShell suites and `-SelfTest` pass under Windows PowerShell 5.1; remote ci/CodeQL/release green; open alerts 0/0/0; live kit 1.19.1, `-Doctor` 96 OK exit 0. No red baseline.

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| A1 | Bump `rea` pin 6.9.0 -> 7.0.0 (npm latest; own currency report says `outdated`); update compat logic, tests, docs; prove `rea doctor` + analysis on kit Ghidra 12.2 | complete | - | cmd:python tests/test_upstreams.py && python tests/test_catalog.py | cmd:python tests/test_upstreams.py && python tests/test_catalog.py @ 0dccf3b exit=0 |
| A2 | Bump `reverse-api-engineer` 0.16.0 -> 0.17.0 (OTel >=1.45.2 DoS floor); resync vendored skill at tag v0.17.0; prove `--version`, `list --json`, `agent --dry-run --headless` | complete | - | cmd:python tests/test_web_api.py | cmd:python tests/test_web_api.py @ 0dccf3b exit=0 |
| A3 | Correct untrue docs: README diagram "95 tools" (catalog has 96); STATE "local kit at 1.18.1" (installed.json 1.19.1, Doctor 96 OK); STATE triage "20 fixture tests" (22) | complete | A1,A2 | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 0dccf3b exit=0 |
| B1 | Remove overlap: `companions.yml` runs `check_companions.py`, which `maintenance.yml` already runs every Monday | complete | - | cmd:python tests/test_delivery.py | cmd:python tests/test_delivery.py @ 0dccf3b exit=0 |
| B2 | Remove dead duplicate JDK block in `Install-GitHubZipTool` (second `needs_jdk` check can never fire) | complete | - | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 @ 0dccf3b exit=0 |
| A0 | REA shim took caller JAVA_HOME (JDK 21); kit Ghidra 12.2 needs 25 -> rea doctor unhealthy. needs_jdk 25 on rea, npm path provisions JDK, shim uses kit JDK | complete | - | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 @ 0dccf3b exit=0 |
| A4 | check_upstreams java row read caller JAVA_HOME (21), not the kit-recorded JDK the shims use (25) | complete | - | cmd:python tests/test_upstreams.py | cmd:python tests/test_upstreams.py @ 0dccf3b exit=0 |
| C1 | Version 1.19.2, CHANGELOG, VALIDATION, STATE; full gate; push; exact-SHA checks; release; local install + Doctor | complete | A1,A2,A3,B1,B2 | file:VALIDATION.md | VALIDATION.md |
| D1 | Native route: Craft Anything built-in inventory as the fast first look in `re-triage --run`, REA first deep step; REA MCP (native families) registered in Claude Code via the kit shim; precedence documented | complete | - | cmd:python tests/test_triage.py | cmd:python tests/test_triage.py @ 0dccf3b exit=0 |
| D2 | `rea-mcp` launcher (native families by default) registered in every agent client; external-REA path writes it too | complete | D1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_installer.ps1 @ 0dccf3b exit=0 |

## Decisions / findings

- A0: live `sandbox/bin/rea.cmd doctor --provider ghidra` -> `healthy: false`, `ghidra-java` config_drift "21.0.13 ... accepted a 64-bit full JDK 25 or newer". Cause `Install-Modkit.ps1` `Write-Shim`: `if ($Name -eq 'rea' -and -not $JavaHome) { $JavaHome = Find-JdkHome 21 }`, and `Find-JdkHome` returns the caller JAVA_HOME first.
- A4: `check_upstreams.py` `_selected_java` used JAVA_HOME (21) though shims hard-set `installed.json` `java_home` (25); report showed `java 21 below-baseline`.
- Verifier (Sonnet) FAIL round 1: README badge `catalog-95%20tools`, `docs/standalone.md:5,7` stale REA 6.9.0 / JDK 21; fixed and guard extended to the badge.
- A1: `python scripts/check_upstreams.py` -> `rea 6.9.0 baseline 6.9.0 latest 7.0.0 outdated`. `catalog/tools.json:1105` pins 6.9.0; `scripts/check_upstreams.py:27,38-41` hard-code 6.9.0. 7.0.0 published 2026-11-30, engines `node ^22.23.4 || ^24.22.1 || >=26.12.1` (same as 6.9.0).
- A2: PyPI 0.17.0 (2026-11-29); only dependency change `opentelemetry-api>=1.45.2` (security). `catalog/tools.json:1121`, `skills/reverse-api-engineer/UPSTREAM.md` tag v0.16.0.
- A3: `README.md:147` "95 tools"; `test_catalog.py` prints "96 tools". `STATE.md:5` "installed kit at 1.18.1"; `sandbox/installed.json` `kit_version` 1.19.1.
- B1: `.github/workflows/companions.yml` (cron Mon 06:00) and `maintenance.yml` step "catalog, encyclopedia and bundle contract" (cron Mon 06:17) both run `python scripts/check_companions.py`. Prior STATE already listed it as left.
- B2: `Install-Modkit.ps1:1190` sets `$script:JavaHome` when `needs_jdk`; `:1197-1200` repeats the identical condition after the cache check, so it is unreachable; keep its log line on the first.
- Left deliberately: `Get-Normalized` exists in both `Maintain.ps1` and `Register-Maintenance.ps1` (standalone scripts, no shared module; not worth coupling). Doctor speed (~80k files walked). The unused Craft Anything 0.6.1 portable copy at `Tools/Github/` was sent to the Recycle Bin on the user's go-ahead (2026-12-01). CI runs the cross-platform Python suites on both Ubuntu and Windows on purpose (OS coverage, not overlap).
- D1/D2: 1.20.0 introduced the native route (Craft Anything fast first look, REA for depth). 1.21.0 added `rea-mcp` launcher registered in all agent clients via the kit shim. Both verified by full gate (13 Py + 7 PS + SelfTest) at respective commits.

## Standing items (carried forward)

1. Track rea-agents releases; bump the exact pin only after an isolated install plus `rea doctor`, a real analysis and `rea mcp doctor` pass.
2. Track Craft Anything releases (catalog at 0.6.1); bump the asset pattern when upstream changes the portable zip name, and re-run `tests/test_clean_room.py`.
3. Keep sibling owners (`Ai tools` Forges, Unity MCPs, Blender, `Bundle-Splits`) as documented links, not copied toolchains.
4. Keep this file to open work only; finished work goes to CHANGELOG.md.

## Plan status: COMPLETE / ARCHIVED

All tasks complete. Version 1.21.0 released from commit 22b5502 (tag v1.21.0). Full gate: 13 Python suites + 7 PowerShell suites + SelfTest all pass. Remote CI (CodeQL, release workflow) green. GitHub alerts 0/0/0. Live kit 1.21.0, `Doctor` 96 OK exit 0.

Next work candidates (from STATE.md, not queued):
- Stage npm/pip tool updates beside the live folder and swap at the end
- Register REA and Craft Anything in Claude Desktop and LM Studio
- Record a real GhidraMCP bridge handshake
- Execute a first real Craft Anything study run through the kit shim
