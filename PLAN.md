# Plan (2026-12-03 audit of 1.22.0; target 1.22.1)

Baseline @ c187af6 (v1.22.0): 13 Python suites, `-SelfTest`, 7 PowerShell suites pass under Windows PowerShell 5.1; live `-Doctor` 96 OK exit 0 (live kit 1.21.0); remote ci/release green; alerts 0/0/0; ruff E9/F/B clean; every pinned upstream current. No red baseline. Owner decisions (2026-12-03): keep the 1.22.0 wording and fix what it broke; remove the internal plan docs from repo and product (local copy kept, history untouched); MCP scope change in docs only; ship as 1.22.1.

The previous audit (1.19.2-1.21.0) is complete; its original per-task evidence is `git show 0dccf3b:PLAN.md` (the 1.22.0 commits overwrote it with a uniform `@ 0dccf3b exit=0`, see B6).

| ID | Task | Status | Depends on | Verify | Evidence |
|---|---|---|---|---|---|
| F1 | Guards: doc refs resolve, no `\|\|` table rows, no doubled-backslash pointer path, internal plan docs never enter the product | complete | - | cmd:python tests/test_catalog.py && python tests/test_delivery.py | cmd:python tests/test_catalog.py && python tests/test_delivery.py @ 00cfad8 exit=0 (both failed first) |
| B1 | Remove `docs/superpowers/` and `docs/TERMINOLOGY_MAP.md` from the repo (local ignored copy kept); builder excludes `docs/superpowers/`; `.gitignore` it | complete | F1 | cmd:python tests/test_delivery.py | cmd:python tests/test_delivery.py @ 00cfad8 exit=0 (fixture failed first); verifier: built zip has no superpowers/TERMINOLOGY entries |
| B2 | `AGENTS.md:118` dangling `docs/reverse-engineering.md` -> `docs/binary-analysis.md` | complete | F1 | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 00cfad8 exit=0 (failed first) |
| B3 | Broken table rows `docs/coverage.md:118`, `encyclopedia/CLAIMS.md:23` | complete | F1 | cmd:python tests/test_catalog.py && python tests/test_encyclopedia.py | cmd:python tests/test_catalog.py && python tests/test_encyclopedia.py @ 00cfad8 exit=0 (failed first) |
| B4 | `skills/reverse-api-engineer/UPSTREAM.md:21` names a nonexistent bundle skill `binary-analysis`; the bundle skill is `reverse-engineering` | complete | F1 | cmd:python tests/test_web_api.py && python tests/test_catalog.py | cmd:python tests/test_web_api.py && python tests/test_catalog.py @ 00cfad8 exit=0 (failed first) |
| B6 | PLAN.md evidence falsified by 1.22.0; pointer to original evidence | complete | - | file:PLAN.md | file:PLAN.md (this header) |
| B7 | CHANGELOG 1.22.0 claims "All tests updated" (no test changed); correct it, add 1.22.1 | complete | all | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 00cfad8 exit=0 |
| B8 | STATE.md stale (1.21.0, stray `SHA:` line), CURRENT.txt 1.21.0, no VALIDATION 1.22.x record | complete | release | file:VALIDATION.md | file:VALIDATION.md (1.22.1 section); release run 47045527992 @ 4530f89 success; live Doctor exit=0 |
| B9 | Catalog `job` text for ilspy, ilspycmd, jadx, vineflower, crowbar, undertalemodtool, ghidra: accurate neutral wording (source recovery) consistent with AGENTS/triage | complete | - | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 00cfad8 exit=0; verifier diff check |
| B10 | `docs/binary-analysis.md:24` doubled backslashes; `:36` "resolve from PATH" contradicts the shim contract | complete | F1 | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 00cfad8 exit=0 (failed first) |
| B11 | README hero alt text describes a tagline the image does not show | complete | - | file:README.md | file:README.md @ 00cfad8 |
| B12 | re-triage Switch: `HEAD` checked at offset 0 (XCI has it at 0x100), NSP (`PFS0`) never detected | complete | - | cmd:python tests/test_triage.py | cmd:python tests/test_triage.py @ 00cfad8 exit=0 (failed first) |
| F2 | Field report: docs instruct user-scope REA/Craft Anything MCP; recommend on-demand (bundle toolbox or project `.mcp.json`); live `~/.claude.json` untouched | complete | - | cmd:python tests/test_catalog.py | cmd:python tests/test_catalog.py @ 00cfad8 exit=0 |
| F3 | `Update-ReverseThis.ps1:93,102` metadata/download calls have no timeout/stall limit (pwsh 7 can hang); use the installer's curl stall flags | complete | - | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_standalone.ps1 | cmd:powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_standalone.ps1 @ 00cfad8 exit=0; test_delivery UpdaterNetworkTests failed first |
| R1 | VERSION 1.22.1, full gate, push, exact-SHA checks, release, asset verify, local install + Doctor | complete | all | file:VALIDATION.md | file:VALIDATION.md (1.22.1 section); release run 47045527992 @ 4530f89 success; live Doctor exit=0 |

## Decisions / findings

- B1: `python scripts/build_release.py <zip> --commit HEAD` lists `Reverse-This-1.22.0/docs/TERMINOLOGY_MAP.md` and `docs/superpowers/plans/2026-12-02-stealth-reverse-engineering-terminology.md` (published asset manifest equal to the local build, 69 files). `build_release.py` ships every tracked `docs/*`; `Update-ReverseThis.ps1` deploys every manifest path. `TERMINOLOGY_MAP.md` also claims REA means "Runtime Engine Analysis"; upstream `morluto/rea` README: "REA: Reverse Engineer Anything".
- B2/B3/B10: ad-hoc link scan -> `AGENTS.md: ref -> docs/reverse-engineering.md`, `docs\coverage.md:118 table row starts with ||`, `encyclopedia\CLAIMS.md:23 table row starts with ||`.
- B6/B7: `git diff 0dccf3b c187af6 -- tests` is empty; PLAN rows rewritten from `@ c021c6e ... (failed first: ...)` to `@ 0dccf3b exit=0`.
- B12: XCI layout is a 0x100-byte RSA signature then `HEAD`; NSP is a PFS0 partition (`PFS0` at 0). `kit/triage.py:265` tests `head[:4] in (b"NSO0", b"NRO0", b"HEAD")`.
- F2: `FIELD-REPORTS.md` (2026-12-02); `docs/binary-analysis.md` gives `claude mcp add-json --scope user rea`. Owner chose docs only.
- F3: installer `Save-Url` uses curl `--speed-limit 1 --speed-time 120 --connect-timeout 30` (1.18.1); updater still `Invoke-WebRequest` with no limit.
- Release check: the v1.22.0 `release` run on 10c44bd (CI cancelled) was the decide-step no-op, as designed.
- Left deliberately: Python 3.14 vs CI 3.12 produce different ZIP container bytes with identical contents (zlib); `$args` reassignment at `Install-Modkit.ps1:104` and an indent at :181 are cosmetic; encyclopedia/context7 title wording is the owner's rebrand.
- Not covered locally: PowerShell 7 (CI only), PSScriptAnalyzer (not installed), `tests/test_tool_smoke.ps1`.

## Standing items (carried forward)

1. Track rea-agents releases; bump the exact pin only after an isolated install plus `rea doctor`, a real analysis and `rea mcp doctor` pass.
2. Track Craft Anything releases (catalog at 0.6.1); bump the asset pattern when upstream changes the portable zip name, and re-run `tests/test_clean_room.py`.
3. Keep sibling owners (`Ai tools` Forges, Unity MCPs, Blender, `Bundle-Splits`) as documented links, not copied toolchains.
4. Keep this file to open work only; finished work goes to CHANGELOG.md.
