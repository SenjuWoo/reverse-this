# Validation gates

One command runs every check and ends with a `failures` list (check, file, one-line cause; the full output of a failed check is kept under the temp folder and printed in CI):

| Gate | Command |
|---|---|
| Everything CI requires (the Python suites, `-SelfTest`, `-Plan`, 7 PowerShell suites, ruff and PSScriptAnalyzer lint) | `python scripts/verify.py` |
| Lint alone (exit 77, reported as skipped, when the analyzer is missing; `RT_LINT_REQUIRED=1` makes that a failure, as CI's Windows jobs do) | `python scripts/lint.py python`, `python scripts/lint.py powershell` |
| Fast offline subset while iterating (about 5 s) | `python scripts/verify.py --quick` |
| Full gate plus the installed kit (Doctor, tool smoke, and every command `triage` and `plan` hand out checked against the installed tool's own help) | `python scripts/verify.py --live` |
| Named checks, or the table itself | `python scripts/verify.py --only triage,catalog`, `--list` |
| Machine-readable result | `python scripts/verify.py --json` |
| Under PowerShell 7 | `python scripts/verify.py --pshost pwsh` (CI runs both hosts) |
| Companion live contract | `python scripts/check_companions.py` (scheduled/manual) |
| Critical upstream currency | `python scripts/check_upstreams.py` (read-only report) |
| Live kit, machine-readable | `Install-Modkit.ps1 -Doctor -Json` |

`scripts/verify.py` holds the only suite list; CI and the weekly maintenance workflow call it, and `tests/test_verify.py` fails when a `tests/test_*` file is missing from it. `test_delivery.py` needs a committed VERSION; the AOB fixtures need the pinned Capstone test dependency (`requirements-test.txt`).

## Comparing a local build with a release

`build_release.py` pins `core.autocrlf=false` and `core.eol=lf` and, since 1.23.0, stores entries uncompressed, so `python scripts/build_release.py <zip> --commit <tag>` produces the published bytes on any host and Python version: compare the SHA-256 with `SHA256SUMS.txt`. Releases up to 1.22.1 were deflated, and deflate output differs between the zlib builds Python ships (zlib-ng on Windows 3.14, zlib on Linux 3.12); for those compare extracted contents or `RELEASE.json`.

## Run records

What each release actually ran (gate counts, live install, Doctor, asset hash) is in `CHANGELOG.md` and `STATE.md`; older per-release records are in git history (`git log -p VALIDATION.md`). The release steps are in `docs/RELEASE.md`.

## REA vs Craft Anything (measured 2026-12-01 at 1.20.0; cited by docs/clean-room.md)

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
