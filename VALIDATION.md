# Validation gates

One command runs every check and ends with a `failures` list (check, file, one-line cause; the full output of a failed check is kept under the temp folder and printed in CI):

| Gate | Command |
|---|---|
| Everything CI requires (14 Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites, ruff and PSScriptAnalyzer lint) | `python scripts/verify.py` |
| Lint alone (exit 77, reported as skipped, when the analyzer is missing; `RT_LINT_REQUIRED=1` makes that a failure, as CI's Windows jobs do) | `python scripts/lint.py python`, `python scripts/lint.py powershell` |
| Fast offline subset while iterating (about 5 s) | `python scripts/verify.py --quick` |
| Full gate plus the installed kit (Doctor, tool smoke) | `python scripts/verify.py --live` |
| Named checks, or the table itself | `python scripts/verify.py --only triage,catalog`, `--list` |
| Machine-readable result | `python scripts/verify.py --json` |
| Under PowerShell 7 | `python scripts/verify.py --pshost pwsh` (CI runs both hosts) |
| Companion live contract | `python scripts/check_companions.py` (scheduled/manual) |
| Critical upstream currency | `python scripts/check_upstreams.py` (read-only report) |
| Live kit, machine-readable | `Install-Modkit.ps1 -Doctor -Json` |

`scripts/verify.py` holds the only suite list; CI and the weekly maintenance workflow call it, and `tests/test_verify.py` fails when a `tests/test_*` file is missing from it. `test_delivery.py` needs a committed VERSION; the AOB fixtures need the pinned Capstone test dependency (`requirements-test.txt`).

## Comparing a local build with a release

`build_release.py` pins `core.autocrlf=false` and `core.eol=lf` and, since 1.23.0, stores entries uncompressed, so `python scripts/build_release.py <zip> --commit <tag>` produces the published bytes on any host and Python version: compare the SHA-256 with `SHA256SUMS.txt`. Releases up to 1.22.1 were deflated, and deflate output differs between the zlib builds Python ships (zlib-ng on Windows 3.14, zlib on Linux 3.12); for those compare extracted contents or `RELEASE.json`.

## 1.26.1 wording pass (2026-12-09)

- Checked-terms scan (`rg`, case-insensitive) over `AGENTS.md`, `CLAUDE.md`, `.claude/` (present but empty), `kit/README.md`, `sandbox/work/msix-repair-prompts.md` (private, git-ignored), `skills/reverse-api-engineer/SKILL.md` and the README hero: 0 hits, so no wording fixes were needed there. A broader per-term scan found only keep-list terms, unchanged: `-ExecutionPolicy Bypass` flags, a detection tool's verdict (`kit/README.md`), and an env override / install-root override. All RE vocabulary (Ghidra, x64dbg, Frida, hooks, patch, RVA, sandbox/shim terms) is unchanged.
- A rename was considered and declined by the owner (2026-12-09); the product name, repo, folder and kit paths are unchanged.
- Gate: `python scripts/verify.py` 25 passed, 0 failed, 0 skipped in 48.5 s on the 1.26.1 tree at 4d5855a. The same tree plus this record's predecessor (c93cb50, QUALITY only, not a product file) is the release commit. The pre-commit run failed only the `delivery` check, as expected: it builds from HEAD while VERSION in the working tree was already bumped; it passed after the commit.
- Release: v1.26.1 from c93cb50 after all 8 checks on that SHA passed (ci catalog and installer under Windows PowerShell 5.1 and PowerShell 7, the installer aggregate, Publish release, CodeQL actions/c-cpp/python); asset 613,054 bytes, sha256 `653bd6643299df4920ac9cab3e08606f8f2c4b5aac7a9183e6ccd8b56a4920c5` = SHA256SUMS.txt = local `build_release.py --commit c93cb50`; `gh attestation verify` exit 0; alerts 0/0/0, 0 issues, 0 PRs. Tag v1.26.1 resolves to c93cb50.
- Live kit: `Install-Modkit.ps1 -NoUpdate` ok=95 failed=0 (5 old rollbacks pruned); `python scripts/verify.py --only doctor` passed after the update; installed `re-triage` on `notepad.exe` reports kit version 1.26.1 and format pe-native (high confidence).
- Not run: the live tool-smoke suite this pass (docs-only change; Doctor plus a real shim run instead); PowerShell 7 locally (CI runs it).

## 1.26.0 audit and upgrade (2026-12-08)

- Baseline @ f895e9c: `python scripts/verify.py` 23 passed in 51.5 s; Doctor 97 ok.
- Gate @ 20fcdcb: `python scripts/verify.py` 25 passed, 0 failed (the two new checks are `lint-python`, ruff 0.17.6, and `lint-powershell`, PSScriptAnalyzer 1.25.0 under Windows PowerShell 5.1; both 0 findings).
- Reproducers that failed before their fix: Maintain with two linked targets reported one; a hash-mismatch install left `probe_2.jar` in `sandbox\tmp`; `-NoUpdate` kept a changed kit script; `BIKE rules` identified as Bink; `SPAWNPROTECTION` reported nProtect; a 200 answer carrying -32022 still sent `notifications/initialized`.
- Independent verifier (Sonnet) on 201119d and dded724: FAIL with four defects (the last three above plus a CHANGELOG schema claim); fixed in 20fcdcb.
- Real targets through the installed shims: Titanfall 2 folder -> `respawn` with the LZHAM note; Noita `ambience.bank` -> `fmod-bank`, `--run` ran vgmstream with no failure; `d3d12.dll` -> 18 named exports including `D3D12CreateDevice`, PDB symbol key, ASLR/DEP/CFG; a 304 MB game executable reports PunkBuster and Denuvo only (was also nProtect and Ricochet). Five real `.bik` files have a size field equal to the file size minus 8.
- pe-recon timing, best of 3 back to back: 1.56 s -> 1.92 s (304 MB), 0.38 s -> 0.49 s (55 MB); the extra fields cost the time.
- CI on 0789d25 failed in the pwsh job: PSScriptAnalyzer under PowerShell 7.6 flagged `Write-Log`; renamed to `Write-KitLog` and the settings now check both hosts' cmdlet lists (ce34021).
- Release: v1.26.0 from ce34021 after all 8 checks on that SHA passed (ci Linux + Windows 5.1 + pwsh 7.6, release, CodeQL); asset 613,091 bytes, sha256 `5747e035632d070883129cf0024aa4ae43d7cd4b7ac66fc8443c0f4323830c7b` = SHA256SUMS = local `build_release.py --commit ce34021`; `gh attestation verify` 1 SLSA provenance; alerts 0/0/0, 0 issues, 0 PRs. Live kit: `Install-Modkit.ps1 -NoUpdate` ok=95 failed=0; `verify.py --only doctor,tool-smoke` 2 passed (Doctor 520 s cold, tool smoke 219 s); `-Doctor -Json` ok, 97 ok, 0 failed.
- Not run: PowerShell 7 locally (CI runs it); a real GhidraMCP bridge (offline fixtures only); a real NSIS-with-Godot or Ren'Py game (synthetic fixtures; 31 real NSIS uninstallers were detected by the verifier, none of 1,429 System32 files misdetected).

## 1.24.0 Unity 6 IL2CPP and UnityPy lessons (2026-12-04)

- Source check: Il2CppDumper's `Metadata.cs` rejects versions outside 16-31, and its last release is v6.7.46 (2024-07). Cpp2IL `2022.1.0-pre-release.21` handles v38/v39 index widths.
- Real target, an installed Unity 6000.3.12f1 IL2CPP game with metadata v39: `cpp2il --game-path <game> --output-as dummydll` exit 0 in 17 s, 159 DLLs including `Assembly-CSharp.dll`. The installed `re-triage` reports metadata 39 and Unity 6000.3.12f1 and lists `cpp2il` first; on a v31 game it keeps `il2cppdumper` first.
- Real stripped bundle from the same game: UnityPy 1.25.4 raises `UnityVersionFallbackError` without the setting and loads 6 objects with `FALLBACK_UNITY_VERSION = "6000.3.12f1"`. `re-triage` reads its revision as `0.0.0` and prints the setting.
- Gate @ 0377f4e: `python scripts/verify.py` 23 passed. The independent verifier found that Unity 3.x-5.x revisions were taken as stripped; fixed in 0377f4e with a test.
- Release: ci and release success on 0377f4e. `Reverse-This-1.24.0.zip` (589,947 bytes) has sha256 `305dde85...a5cdd`, equal to `SHA256SUMS.txt` and a local `build_release.py --commit 0377f4e`. Attestation verified. Alerts 0/0/0.
- Live kit: `-NoUpdate` 95 ok, 0 failed; `-Doctor -Json` 97 ok, 0 failed.

## 1.23.0 upgrade audit (2026-12-03)

- Baseline @ abd04a9: 13 Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites green under Windows PowerShell 5.1; Doctor 96 OK (270 s cold, 10.2 s warm on a hard disk); archive 205,005 bytes; `AGENTS.md` 21,021 bytes.
- Gate @ f34fd12: `python scripts/verify.py` 23 passed, 0 failed (51.5 s locally). CI on the same commit: Linux Python 3.12 (13 passed, 10 Windows-only skipped), Windows Python 3.14 under Windows PowerShell 5.1 and PowerShell 7 (23 passed each).
- Reproducibility: on the check branch at 068c6ef the Linux job, both Windows jobs and a local Windows build printed the same archive sha256 (`380590ba...e654`). For the release, a local `build_release.py --commit f34fd12` gave `f11fadb0...0e3a`, equal to the published `Reverse-This-1.23.0.zip` (583,199 bytes) and `SHA256SUMS.txt`.
- Real run: an isolated `-InstallRoot` kit installed `triage` and `pe-recon`, was seeded with two old rollbacks, two manifest snapshots and a 3 MB log, then reinstalled with `-Force`: 4 items pruned, log rolled to `modkit.log.1`, `sandbox/tmp` empty, new rollbacks dated now, `-Doctor -Json` ok with 2 tools, both shims ran, the shared owner pointer unchanged.
- Independent verifier on e096588: found no JSON on an early Doctor failure and `verify.py --verbose`/CI output unread; both fixed with tests in f34fd12. Its fixture probes confirmed the JDK, .NET, Node, Python and venv-base gaps fail as `toolchain` and a healthy `%JAVA_HOME%` PATH line is not flagged.
- Live kit: `-Doctor -Json` with the 1.23.0 source against the 1.22.1 install: 96 ok, 0 failed. The 1.23.0 install itself (which prunes old rollbacks for the first time) waits for the owner.
- Not run: PSScriptAnalyzer and ruff (not installed here); `tests/test_tool_smoke.ps1` (`--live`); the `Get-ToolTree` provider fallback path.

## 1.22.1 repair of the 1.22.0 wording pass (2026-12-03)

- Baseline @ c187af6: 13 Python suites, `-SelfTest`, 7 PowerShell suites, live `-Doctor` 96 OK; all green.
- New guards failed first: `test_catalog.py` (dangling `docs/reverse-engineering.md`, two `||` rows, doubled pointer backslashes, wrong bundle skill name, tracked internal plans), `test_delivery.py` (internal plan packaged; unbounded updater download), `test_triage.py` (Switch NSP/XCI).
- Full gate @ 00cfad8 under Windows PowerShell 5.1: 13 Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites and `test_tool_smoke.ps1` exit 0; ruff E9/F/B clean; independent verifier PASS (git-less guard crash fixed in 4530f89).
- Release v1.22.1 from 4530f89: ci, CodeQL (3), installer (powershell, pwsh), catalog and Publish release succeeded; `Reverse-This-1.22.1.zip` 204,647 bytes, sha256 `b36e65fe83b9071284bf9f72c2bbd20b49bbd0f0ebf87e492621d0afd1511d9f`, re-downloaded `sha256sum -c` OK, `gh attestation verify` exit 0, 68 files with no `docs/superpowers` or `TERMINOLOGY_MAP`. Alerts 0/0/0.
- Live kit: `Install-Modkit.ps1 -NoUpdate` ok=94 failed=0, `installed.json` kit_version 1.22.1, `-Doctor` 96 OK exit 0.
- Not covered: PowerShell 7 locally (CI only); the updater's curl download path (static test only; `-Archive` end-to-end passes).

## 1.21.0 rea-mcp in every agent (2026-12-01)

- `sandbox/bin/rea-mcp.cmd` through a stdio probe: `initialize` 0.7 s, `tools/list` 111 tools / 138,590 B (native families defaulted).
- Registered with `rea mcp add` in Codex, Gemini CLI, GitHub Copilot CLI, Antigravity, Grok Build and Kimi Code (from this session) and VS Code and Hermes (from the Terminal panel; the desktop app's MSIX package made `mcp add` refuse `AppData` writes, and no redirected copy exists under the package's LocalCache). Each config read back: `rea` -> `<kit>\sandbox\bin\rea-mcp.cmd`, no args; `craft-anything` still present. Claude Code: `claude mcp get rea` Connected.
- First attempt from Windows PowerShell 5.1 split the launcher path at its spaces (inner quotes dropped); re-registered through Python and verified.
- Release: v1.21.0 from 22b5502 after all 8 checks passed; asset 203,886 bytes, sha256 `4ff77e3287198c5688577ad806e9fd5d1dae1756acb6fcc78d9ee980a1c8b81b` matches SHA256SUMS; attestation verified; alerts 0/0/0. Live kit `-Only rea,...` ok=5, receipt lists both shims, Doctor 96 OK (`OK rea 7.0.0 (verified 2 file(s))`).

## 1.20.0 REA vs Craft Anything (2026-12-01)

Single runs on a busy machine, copies of `notepad.exe` (360 KB) and `curl.exe` (830 KB), kit shims, REA 7.0.0 and Craft Anything 0.6.1 (deep mode), both on the kit Ghidra 12.2 / JDK 25. Read the timings as orders of magnitude.

| Measure | notepad | curl |
|---|---|---|
| Function bodies (imports and thunks removed): REA / Craft / shared | 474 / 423 / 414 | 1,781 / 1,744 / 1,730 |
| Craft `native-functions-list` (built-in engine) | 0.5 s | 0.9 s |
| Craft `native-function-pseudocode` (hands off to Ghidra) | 99 s entry | 52 s entry; 16 s for a 4 KB function |
| REA CLI per call (`analyze`, `list-procedures`, `function`; Ghidra relaunch each time, `--snapshot` did not help) | 176-240 s | 72-177 s |
| REA MCP session (`direct,native,session`) on curl | - | `open_binary` 2.5 s; first `procedure_pseudo_code` 47.6 s (738 lines); next 0.2 s (796 lines) |

- Same 4 KB curl function (`0x14000f334`): Craft-via-Ghidra 724 lines, REA 738 lines, same Ghidra output modulo REA's analysis options. REA's dossier lists 311 referenced names to Craft's built-in study's 11; Craft's study is register-level and untyped.
- MCP `tools/list`: REA all families 274 tools / 412,684 B; `direct,native,session` 111 / 138,590 B; `native,session` 69 / 98,567 B. Craft default 39 / 40,382 B.
- Concurrency: REA `function` and Craft `native-function-pseudocode` on the same target at the same time, both exit 0 (160 s and 10 s). No clash at runtime; the clash was routing: Craft Anything registered in 8 clients with its skill, REA in none.
- `re-triage --run curl.exe` with the new route: pe-recon 0.12 s, diec 11.4 s, rz-bin 1.6 s, craft-anything-cli 0.21 s (1,772 functions); first next step `rea list-procedures`.
- Release: v1.20.0 from 2f20cf8 after all 8 checks on that SHA passed; asset 202,986 bytes, sha256 `0205da959178525439a95076d6330b5d5c19f50a1d8515a1ced5e9c2048577c5` matches SHA256SUMS on re-download; attestation verified; alerts 0/0/0. Live kit: `-Only triage,pe-recon,aob-gen,ghidra-mcp-up` ok=4, `re-triage --run notepad.exe` ran pe-recon, diec, rz-bin, craft-anything-cli with no failures and suggested `rea list-procedures` first; Doctor 96 OK.
- Craft Anything without `--project` wrote no file under `CraftAnythingData` or `sandbox/work` (checked with a timestamp marker).

## 1.19.2 audit (2026-12-01)

- Baseline @ 96c8389 before changes: 13 Python and 7 PowerShell suites, `-SelfTest`, Doctor 96 OK exit 0, `tests/test_tool_smoke.ps1` 8/8 PASS, full live `Install-Modkit.ps1` ok=94 failed=0 (no asset drift); remote ci/CodeQL/release green, alerts 0/0/0.
- REA JDK defect: live `sandbox/bin/rea.cmd doctor --provider ghidra` -> `healthy: false`, `ghidra-java` config_drift (JDK 21.0.13; Ghidra 12.2 accepts 25+). New `test_installer.ps1` case failed ("REA shim ignored the kit-selected Ghidra JDK") before the fix, passes after.
- REA 7.0.0 from an isolated `-InstallRoot` (plain path): shim JAVA_HOME = Microsoft JDK 25.0.5; `rea doctor --provider ghidra` healthy (ghidra-version 12.2, ghidra-java 25); `list-procedures` on a `notepad.exe` copy exit 0, 853 procedures, 184 s; `rea mcp doctor` healthy, 274 tools / 6 prompts. From a root containing `!` and parentheses REA fails with "Windows Ghidra P0 paths cannot contain command-interpreter metacharacters".
- reverse-api-engineer 0.17.0 isolated install: `--version` 0.17.0, `list --json` exit 0, `agent -p ... -u https://example.com --dry-run --headless` status ok; `opentelemetry-api` 1.45.3. Upstream skill at v0.17.0 (5868cae) byte-identical to the vendored files.
- `check_upstreams.py` java row: before 21 / below-baseline (caller JAVA_HOME); after 25 from `installed.json`. New test failed before the fix.
- README count guard: `test_catalog.py` printed "README diagram says 95 tools; catalog has 96" before the README fix.

- Release: v1.19.2 published from fb5b49c after all 8 checks on that SHA passed (catalog, installer 5.1 and 7, installer gate, CodeQL x3, Publish release). `Reverse-This-1.19.2.zip` 201,451 bytes, SHA-256 `a4f86cb982874e44b636550217ce66dfa8de8828de9825b9fa0112672f2c1fc1` (re-download matches SHA256SUMS), `gh attestation verify` exit 0; open alerts 0/0/0.
- Fresh install from the published ZIP extracted under `x (1)!`: `-SelfTest` ok, `-InstallRoot "kit (fresh)!" -Only pe-recon,triage,die` ok=3 failed=0, Doctor exit 0, shared pointer hash unchanged, `re-triage notepad.exe` -> pe-native/high.
- Live kit: full install ok=94 failed=0, Doctor 96 OK exit 0, `rea doctor --provider ghidra` healthy (ghidra-java 25), `reverse-api-engineer --version` 0.17.0, `check_upstreams` rea 7.0.0 current/compatible.

## 1.18.1 audit fixes (2026-11-15)

- Baseline before changes: 12 Python and 9 PowerShell suites green under Windows PowerShell 5.1; Doctor 95 OK in 123 s.
- Stale pointer: reproducer with an isolated LOCALAPPDATA and a pointer to a deleted kit made a fresh clone's installer stop with "Invalid Reverse THIS! owner pointer" and `Maintain -Apply` fail. After the fix the same clone: `Maintain -Apply` exit 0 (records unchanged), `-Only pe-recon` ok=1, `-Doctor` exit 0, pointer re-registered with `kit.json.pre-1.18.0` kept. New cases in `test_standalone.ps1` and `test_maintain.ps1` failed before the fix.
- Triage timeout: `launch()` on a `.cmd` shim whose tool sleeps took 19.2 s with a 1 s timeout (60.1 s in the new test with 2 s); after the fix the test passes in about 2 s and no stub process is left.
- Package updates: the new catalog-driven case in `test_standalone.ps1` failed on `floss` before the fix; capa and pinned tools never query a registry.
- Downloads: curl flags checked by `test_installer.ps1`; the same flags fetched a real GitHub release asset (HTTP 200).
- Gates: 12 Python and 9 PowerShell suites pass under Windows PowerShell 5.1 (`test_delivery.py` after committing VERSION). PowerShell 7 is covered by CI only (not installed here).
- Release: v1.18.1 published from 93157ba after all 8 checks on that SHA passed (catalog, installer 5.1 and 7, CodeQL x3, Publish release). `Reverse-This-1.18.1.zip` 194,330 bytes, SHA-256 `5dd7137c27dd72737ed05532c19407637c3042327f233d87289ab00aec76605c`; open alerts 0/0/0.
- Fresh install from the published ZIP into a folder with spaces, `!` and parentheses: checksum match, `-SelfTest` ok, `-InstallRoot` install of die, upx, triage, floss ok=4 failed=0 (die and upx downloaded with the new curl flags, GitHub digests verified), Doctor exit 0, shared pointer unchanged, `re-triage --run notepad.exe` from that kit reported its own root, `upx --version` 5.3.0, `floss --version` 3.2.0.
- Live kit: `-Only triage,pe-recon,aob-gen,ghidra-mcp-up,floss,unitypy,capstone` ok=7 failed=0 (local scripts now 1.18.1; the three PyPI tools resolved to their current latest); Doctor 95 OK, exit 0.

## 1.18.0 currency sweep (2026-11-15)

- All 95 catalog tools compared with their upstream release, PyPI, npm or NuGet latest and asset patterns: every tool is current except `reverse-api-engineer` (0.15.0 pinned, 0.16.0 published the same day). GhidraMCP 2.0 source still serves `/health` (8080) and streamable-HTTP `/mcp` (8081).
- `reverse-api-engineer` 0.16.0: dependency diff reviewed (collector extra removed, codex extra added); upstream skill at tag `v0.16.0` (commit e3aae74) differs only in `references/setup.md` and was copied unmodified. Installed through the kit: `--version` 0.16.0, `list --json` and `agent --dry-run --headless` exit 0.
- `fmodel-mcp` 1.2.0: CI-built release, digest verified by the installer. Through `sandbox/bin/fmodel-mcp.cmd`: `--help`; `initialize` at 2025-11-25 (2026-07-28 is refused with the supported list), `tools/list` 34 tools, `fmodel_capabilities` returns version 1.2.0 / CUE4Parse 1.2.2. No real game archive opened.
- Gates: 12 Python suites and 8 PowerShell suites pass under Windows PowerShell 5.1; `check_companions.py` and `check_upstreams.py` pass live; Doctor 95 OK.

## 1.17.2 upgrade-path proof (2026-11-14)

- A real 1.16.1 release ZIP install with a private `sandbox/work` file: its own updater failed (empty `$PSScriptRoot` default under Windows PowerShell 5.1; with `-Destination` it then rejected `skills/`). Nothing was changed by either failure.
- Fixed in 1.17.2 (body default plus verified-release handoff; regression tests fail without the fix). The published 1.17.2 updater run with `-Destination` upgraded that kit to 1.17.2: `RELEASE.json` 1.17.2, `skills/` present, source backup retained, private file intact, SelfTest ok. The upgraded kit's own updater with no arguments then reported `current or newer`.
- v1.17.2 published from 6ba5ae5 after green exact-SHA CI; release asset re-downloaded and compared by the release workflow; alerts 0/0/0.

## 1.17.1 fresh-install proof (2026-11-14)

- Downloaded the published v1.17.0 ZIP; `SHA256SUMS.txt` matched. Extracted into a new folder named with spaces, `!` and parentheses; `install.cmd -SelfTest` and `-Plan` (95 lines) passed.
- `-InstallRoot` install of one tool per method (die, ilspycmd, pyinstxtractor-ng, capstone, aob-gen, triage, r2api, asar): ok=8 failed=0, GitHub digests verified, shared owner pointer unchanged; every shim ran (diec, ilspycmd 11.2.0.10050, asar v4.3.2, pyinstxtractor-ng, aob-gen, re-triage).
- Defects found and fixed in 1.17.1: `re-triage` in the isolated kit reported the owner kit; plain `-Doctor` failed a healthy `-Only` kit. After the fix the isolated kit reports its own root and workspace, and plain Doctor exits 0 with an optional-tools line.
- An agent shell with `NoDefaultCurrentDirectoryInExePath=1` cannot run a bare `install.cmd` through `cmd /c`; `.\install.cmd` or a double-click works. Environment, not a kit defect.

## 1.16.1 currency pass (2026-11-13)

- REA 6.9.0: isolated `-InstallRoot` install, then with Ghidra 12.1.4 and 12.2 (JDK 25): `rea doctor --provider ghidra` healthy, `rea analyze` of a copied `notepad.exe` returned 853 procedures, `rea mcp doctor` 255/255 tools and 6/6 prompts with a `binary_session` round trip.
- Detect It Easy 4.0.0: `die_win64_4.0.0.zip` and `die_win64_qt6_4.0.0.zip` matched their GitHub digests; both gave the same PE/.NET detections as 3.21; the Qt6 build is now the catalog asset and installed with digest verification.
- Live kit: `Install-Modkit.ps1` ok=92 failed=0, `-Doctor` exit 0, `-SelfTest` ok.
- Gates: 10 Python suites (AOB with capstone 5.0.9 in a venv) and 8 PowerShell suites pass under Windows PowerShell 5.1; `check_companions.py` and `check_upstreams.py` pass live.

## REA + Ghidra + MCP integration (2026-11-06)

- Installed official `Ghidra_12.1.4_build` asset `ghidra_12.1.4_PUBLIC_20260921.zip`
  side-by-side at `sandbox/tools/ghidra-12.1.4`; SHA-256
  `ddac49f903da9d5bac833e5cc79395098b9c33cfd3279be5f31bd00387d2d4db`.
  Its `application.properties` declares `application.java.min=21`, no maximum,
  so the existing JDK 25 was accepted. No JDK 21 was installed.
- `GHIDRA_INSTALL_DIR` and `JAVA_HOME` were scoped to that pair for REA.
  `rea doctor --provider ghidra --json` returned `healthy: true`, Ghidra
  `12.1.4`, and all Ghidra checks true. `environment_healthy` is false only
  because optional IDA, JADX and Kuna providers are not configured.
- Read-only `rea analyze` of a copied `notepad.exe` (SHA-256
  `468ffe129c395abf6b21a09efdf261910a95fb98aa982ead73caa7b2b684577e`)
  returned `binary_overview`: 853 procedures, 638 strings, 10 segments, image
  base `0x140000000`.
- A real stdio MCP client completed `initialize`, `tools/list` (229 tools,
  6 prompts), `open_binary`, `binary_overview` and `list_procedures` against the
  same read-only fixture. `rea mcp doctor` also reported 229/229 tools and
  `request-flow: ok`.
- `rea setup --client hermes --yes` registered the server in the active Hermes
  profile with a backup; `rea doctor` reports the Hermes registration `aligned`
  and the REA skill installed. A running Hermes session needs a restart before
  the new MCP server appears as native tools.

## Web API reconstruction (2026-11-08)

- Selected the published **reverse-api-engineer v0.14.0** (MIT) rather than
  `main` `cd221e9ef5fe30d4fb66ad0d5198f179191aca57`; the stable wheel does not
  ship the unreleased `skills/` changes, so no mixed revision is installed.
- Added catalog entry `reverse-api-engineer` (`pip-venv`, pinned `0.14.0`) and
  installed it with `Install-Modkit.ps1 -Only reverse-api-engineer`:
  `ok=1 failed=0`. It uses the shared Python in a private venv.
- `sandbox/bin/reverse-api-engineer.cmd --version` → **0.14.0**;
  `list --json` → `[]`; `agent --dry-run` → `status: ok`,
  provider `auto`, SDK `claude`, Node `v26.13.0`. No browser or model run was
  started.
- Live capture and client generation are **unverified**: no model
  authentication was supplied and no target site was authorized for capture.
- Routing is in `AGENTS.md` and `docs/web-api.md`; generated output belongs
  under ignored `sandbox/work/web-api`, because upstream `real_time_sync`
  writes clients into the current directory.

## Latest local results (2026-11-08, 1.15.1 release, Windows PowerShell 5.1)

61 Python checks passed, including the web-API contract, delivery and upstream
fixtures. `tests/test_installer.ps1` passed with the isolated-Ghidra preference
and caller-override checks. Repeated `Install-Modkit.ps1 -Only rea` produced the
same shim hash; `Install-Modkit.ps1 -Doctor` exited 0. The installed kit is
1.15.1 with 93 tools. Default `rea doctor --provider ghidra` is healthy against
Ghidra 12.1.4, and the shim does not leak `GHIDRA_INSTALL_DIR` or `JAVA_HOME`
to the caller. The published `Reverse-This-1.15.1.zip` was re-downloaded and
verified: 166,210 bytes, SHA-256
`7016fd630c371b206fe0c58508724da8562c3805f4f5f7db151d3cc684f15851`,
59 entries and 93 catalog tools. Live `reverse-api-engineer` capture remains
unverified because no model/provider authentication was supplied.

## Earlier local results (2026-11-08, 1.15.0 release)

63 Python checks passed: catalog/encyclopedia/delivery scripts, 15 Ghidra MCP
fixtures, 12 AOB fixtures, 6 PE parser fixtures, 5 kit-tool checks, 4 companion
fixtures, 13 upstream-report fixtures and 3 web-API contract checks. The
published `Reverse-This-1.15.0.zip` was re-downloaded and its SHA-256 verified
against `SHA256SUMS.txt`; the extracted product reports
`packaged checks ok: 1.15.0, 93 tools`. The local kit is 1.15.0 and Doctor
exits 0.

## Web API reconstruction 0.15.0 (2026-11-13)

- Isolated venv (uv, Python 3.14): `reverse-api-engineer==0.15.0` installed;
  `--version` 0.15.0, `list --json` `[]`. With an empty home, `agent --dry-run`
  failed only on `chrome-mcp:auto-connect` (the new default provider); with
  `--headless`, and with `"agent_provider": "auto"`, it returned `status: ok`.
- Kit: `Install-Modkit.ps1 -Only reverse-api-engineer` `ok=1 failed=0`; the
  shim reports 0.15.0 and the headless dry run returns `status: ok`, 0 errors.
- Upstream skill fetched from commit `276e37667de5e290487c97c351c09ea53b11b468`
  (tag v0.15.0) with its MIT licence; no live capture or model call was run.
