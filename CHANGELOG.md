# Changelog

## 1.30.3 (2026-12-30)

- Reverse API Engineer 0.20.0, with its matching guide. It hides a site's cookies, tokens and passwords from the model by default, and scripted runs no longer copy the client to `./scripts`: read `script_path`. New: a spending limit per run, a run over a list of sites, a check whether a client's site has changed, and deleting old recordings. `docs/web-api.md` covers what changes for you.

## 1.30.2 (2026-12-29)

- The Frida recipe for a hook that stays silent runs again: Frida 17 removed the call it used, the backtrace name did not exist, and its counter started at one on every call. It now also says how to reach `Present`, which `dxgi.dll` does not export.

## 1.30.1 (2026-12-25)

- `rethis unity-export --project` reported success for a game it could not read: AssetRipper copies the game's
  own DLLs even then. It is a failure now, and the answer names UnityPy as the next thing to try.
- `docs/compatibility.md` lists what GDRE, AssetRipper, UnityPy, repak and retoc did with games built on Godot
  4.8, Unity 6000.7 and Unreal 5.9.

## 1.30.0 (2026-12-23)

Deeper triage, ten more tools, and fewer built-in limits on what an agent may do.

**Triage**
- `re-triage --deep` runs every static analyzer that fits the target side by side and keeps all output: full
  REA records, decompiled folders, capa, FLOSS. It never starts a GUI, attaches to a process or runs the target.
- Game folders: many more engines are recognised, with the engine version where the files hold it (Unity,
  Unreal), the main executable, mod loaders, protections and the largest file types. Commands come with the
  real paths filled in instead of placeholders.
- What triage knows is now data. `kit/formats.json` holds formats, engines and notes, and
  `sandbox/formats.local.json` in a kit adds or overrides rows and survives updates.
- New formats: LuaJIT, Unreal 3 packages, .NET single-file and NativeAOT programs, Python bytecode by its
  magic number with the Python version. A `.pck` file is only called Godot when it is one.
- A failed analyzer is reported with its own last error line.

**Security**
- A target whose file name held `&` or `|` and no space could run commands when `re-triage --run` or
  `rethis run` passed it to a tool. Every argument now reaches the tool exactly as written, `%NAME%`
  included. This affected every earlier version: update before you triage files from strangers.

**Tools (98 to 108)**
- Added ghidriff (what changed between two builds), YARA-X, redress (Go), de4dotEx (.NET deobfuscation),
  pycdc and pycdas (Python bytecode), unluac (Lua, LuaJIT 2.1, Luau), wakaru (JavaScript bundles), FFDec
  (Flash and Scaleform), ree-pak (RE Engine paks) and me3 (FromSoftware mods).
- GoReSym and Mod Engine 2 are archived upstream; they stay installed but no route picks them first.
- Reverse API Engineer 0.19.0, with its matching guide: isolated runs on a local model, and an optional CLI
  and MCP server for each generated client.

**Agent entry**
- `rethis run` no longer cuts long output: the reply keeps the end and names a file with all of it. `--cwd`
  sets the working folder.
- `rethis plan` no longer answers a wording it does not know as if the kit had no tool. It returns every
  route so the caller can choose by meaning. New routes: Lua, Flash, JavaScript, RE Engine, comparing builds,
  rule scans.
- The opt-in MCP bridge speaks MCP 2026-07-28 as well as the older handshake, offers `triage` and `tools` as
  their own tools, runs calls in parallel, honours cancellation and reports progress.
- `sandbox/bin/rethis`, `re-triage` and the kit's other scripts also exist without `.cmd` for Git Bash,
  which breaks a `.cmd` when the kit path has a space and an argument is quoted.
- `AGENTS.md` and the routing guide say plainly that routes are a starting point, not a limit.

**Maintenance**
- `python scripts/check_upstreams.py --catalog` checks every tool for newer releases, archived, moved or
  deleted repositories and pins that fell behind; the weekly workflow runs it.
- Fixed: REA and ghidriff always get the kit's current Ghidra. A leftover older Ghidra folder used to win.
- Fixed: an install failed with "the kit folder moved" for Python packages with a windowed launcher.
- Removed dated audits, a review of an early draft and repeated version claims from the docs. Which Ghidra
  and JDK the pinned REA accepts is stated once, in `docs/compatibility.md`.

## 1.29.0 (2026-12-22)

Unity assets without a GUI, a planner that names the right tool, and commands that run as given.

- New `rethis unity-export <bundle, .assets file or game folder> <new-folder>`: meshes as GLB, textures as
  PNG, audio, and everything else as JSON, in about a second for one bundle. `--project` writes an editable
  Unity project instead. It runs AssetRipper headless and ends it afterwards. A folder that already holds
  files is refused, because the exporter clears its output folder first. The AssetRipper log is kept, and
  named under `log`, only when the export failed or had warnings.
- `rethis plan` routes 20 more kinds of request (audio, textures, Electron, WebAssembly, Python, Go,
  GameMaker, Godot, Switch, Source, REDengine, FromSoftware, Frostbite, League, NeoX, Total War, firmware,
  network captures, graphics, signatures, packers, unknown formats). Catalog matches are now ranked by how
  rare the shared word is, so "extract music from a wem bank" answers vgmstream instead of a list of tools
  that extract something. When the kit has no tool for the job the list is empty.
- `next` in a plan is the real command with its arguments and your file filled in, not `--help`.
- Fixed commands `re-triage` handed out that the tools reject or that did nothing: AssetRipper (takes no
  file), GoReSym (`-f` does not exist), UndertaleModCli (`load` alone dumps nothing) and WolvenKit CLI
  (deprecated `-p`). `python scripts/verify.py --live` now checks every handed-out command against the
  installed tool's own help.
- Reverse API Engineer 0.18.0: generated clients keep captured credentials in a `.env`, failed runs say why,
  `RAE_HOME` isolates a run. The guide now tells agents to pass a current model, because the tool's own
  default is one it lists as retired.

## 1.28.2 (2026-12-18)

Agent contract: the learning loop.

- `AGENTS.md` now tells an agent to read `lesson-inbox/` before working, take each lesson on its merits
  and close it with the Starter Bundle's `lesson.py done`, and to hand anything learned about another
  owner's tool, forge or skill that the next agent should not rediscover to that owner with
  `lesson.py drop <owner>`. The installer-flags pointer and the target-release paragraph were tightened
  to keep the contract under its size ceiling. No kit behaviour change.

## 1.28.1 (2026-12-17)

Pin updates: REA 7.2.0 and ruff 0.17.8.

- `rea` moves from `rea-agents@7.1.0` to the exact pin `7.2.0` with its npm integrity. It went through the
  documented gate in an isolated install: `rea doctor --provider ghidra` healthy with the kit Ghidra 12.2
  on JDK 25, a read-only `notepad.exe` `list-procedures` (853 procedures, as on 7.1.0), and `rea mcp doctor`
  healthy (288 tools, 6 prompts, protocol 2025-11-25). Every subcommand `re-triage` names still exists.
  REA 7.2.0 still admits Ghidra 12.x >= 12.2 only and keeps the `ghidra-9996` and `ghidra-10154` records.
  Its breaking changes (decimal-only `--filter-output` bounds, retained summaries for `read_bytes` and
  `inspect_sqlite_database` past the result budget, new per-call budgets on some readers) touch no kit
  command; `--detail complete` was already the documented way past the budget.
  `scripts/check_upstreams.py` treats 7.2.0 as the verified REA.
- Test-only: `ruff` 0.17.8 (`requirements-test.txt`). Its new default-on rules are preview-only, and the kit
  lint passes unchanged.
- `upstreams.json` records the tested versions.

## 1.28.0 (2026-12-15)

One agent entry command, a seconds-long no-op reinstall, age-based rollback pruning, and Windows
PowerShell 5.1 no longer breaks when it is started from PowerShell 7.

- `rethis plan "<what you want to reverse>"` now ranks the analyzers that fit the request (REA first for
  native code, Cpp2IL first for Unity IL2CPP, and so on) and gives each the exact next command:
  `rethis run <shim> --help`, `drop-in: <folder>` for an installed loader or SDK, and an
  `Install-Modkit.ps1 -Only <id>` line only for a tool that is not installed. A request naming an
  existing file or folder starts with `rethis triage`.
  A named platform outranks generic verbs: `.NET`, `dotnet`, `C#`, `F#`, `VB.NET` or `managed` puts
  ILSpy and dnSpyEx first even beside "decompile", "exe" or "dll", and the bare word "assembly" no
  longer pulls in the Unity route.
- `sandbox/bin/forge-mcp.cmd` starts the opt-in MCP bridge from the installed kit. A `local-script`
  catalog entry can list `extra_scripts` installed beside its script; the `rethis` entry carries
  `kit/forge_mcp.py`, and Doctor and `rethis doctor` check that copy and its shim like the script.
- Fleet agent contract: every `rethis` and `re-triage` command accepts `--json`; a usage error is one
  JSON envelope on stdout (`error`, `fix`, `next`) with exit 2 and an empty stderr; JSON is compact
  when piped; `tools`, `capabilities` and `doctor` stay under 8 KB (`--full` for everything).
  `rethis doctor` is a bounded summary with failure causes and fixes, optional tools not installed,
  and drift of the kit's own installed scripts by SHA-256.
- The opt-in MCP bridge `kit/forge_mcp.py` started `kit/kit/rethis.py` and answered nothing; it now
  runs, and its test (which had been skipping itself) runs the handshake and a `plan` call.
- No-op reinstall: release lookups are cached in `sandbox/cache/resolve.json` for 12 hours
  (`-ResolveTtlHours`, `-Refresh` to bypass; `-Force` implies it); uncached lookups go out as one GraphQL
  batch when a GitHub token is available; the manifest is written once per run instead of once per
  tool; unchanged shims and records are not rewritten; payload hashing uses a 1 MB-buffered SHA-256
  with a per-run memo. A warm no-op run of the 95-tool live kit went from 50-84 s to 8 s; every
  installed file is still re-hashed against its receipt and every download against its digest.
- Windows PowerShell 5.1 started from PowerShell 7 inherited a module path that hides `Get-FileHash`;
  the installer, maintenance, updater, scheduled-task and isolated-lab scripts, `scripts/verify.py` and
  the lint runner drop it. `-SelfTest` now checks `Get-FileHash` first.
- `maintain.cmd -RollbackDays <n>` (default 14): the newest rollback of a tool is also pruned once it is
  older than that and the tool's current install verifies against its receipt; a rollback holding the
  only copy of the tool's `portable_data` is kept. Leftover `sandbox/log/audit-*` transcripts are owned
  temp. The dry run lists every item with its size and says why an aged rollback stays.
- `re-triage` with a missing target exits 3 with `fix` and `next`; a bad flag is a JSON usage envelope.
- Docs: `CLAUDE.md` is only `@AGENTS.md`; `AGENTS.md` is under 9 KB and leads with
  `rethis plan|triage|doctor`; installer and maintenance detail moved to `docs/standalone.md`, the
  GhidraMCP probe detail to `docs/binary-analysis.md`; one release path in `docs/RELEASE.md`. The
  vendored `skills/reverse-api-engineer/SKILL.md` is byte-for-byte upstream again (a stamped contract
  block had been added to it). `PLAN.md` holds open rows only; `VALIDATION.md` keeps the gate table.
- Tests: the agent contract (envelope, byte ceilings, compact pipes, doctor summary, plan routing, MCP
  handshake), a public-text guard over every tracked file, a check that every file the shipped guides
  name is in the release archive, the resolution cache and GraphQL batch, the PowerShell 7 module path,
  and the rollback age rule.

## 1.27.0 (2026-12-14)

REA moves to 7.1.0 and Craft Anything to 0.7.0, and triage routes the formats REA's new readers cover.

- `rea` pin 7.0.0 -> 7.1.0 (npm integrity updated). REA 7.1.0 admits Ghidra 12.x >= 12.2 only, so the
  kit's 12.2 is now the supported build and the old "drop a 12.1.4 into `sandbox/tools/ghidra-12.1.4`"
  route is gone; `check_upstreams` reports 12.1 as incompatible. Verified on this machine: `rea doctor
  --provider ghidra` healthy, `list-procedures` on a `notepad.exe` copy returns 853 procedures, and
  `rea mcp doctor` reports 285 tools, 6 prompts, protocol 2025-11-25.
- `re-triage` now names the REA subcommand that reads the file it identified, instead of one generic
  command: Go (`inspect-go-binary`), .NET (`inventory-managed-features`), IL2CPP metadata
  (`inspect-il2cpp-metadata`, versions 24/27/29/31/39), WebAssembly, compiled Python, Windows event
  logs, shell links, SQLite, model weights, NuGet/VSIX, ISO and pcap. Those bounded readers run under
  `--run`; native code keeps the deep procedure inventory.
- New format ids: `evtx`, `lnk`, `sqlite`, `model-artifact` (GGUF, safetensors, PyTorch, pickle),
  `nupkg`, `vsix`, `pcap`; the ZIP family is told apart by content, and a pickle opcode alone does not
  make a file a model.
- IL2CPP metadata routing is version-aware for the reader as well as the dumper: REA leads on the
  versions it reads, Cpp2IL leads above v31, and a version REA cannot read drops its reader. A game
  folder still leads with the dumper that produces DLLs.
- Every REA command triage prints now carries `--json`, so the `--run` artifact parses. When REA
  returns a retained summary because the record exceeds its 32 KB agent budget, triage says so and
  names `--detail complete` / `--evidence_output`.
- Craft Anything asset fixture 0.6.1 -> 0.7.0. The installer carries a tool's `portable_data` folder
  forward when a version bump replaces its directory, so Craft Anything keeps its settings and engine
  store (catalog field `portable_data: CraftAnythingData`); measured 31 MCP tools in clean room and 40
  with deep mode, 334 with `--all-tools`.
- Two Ghidra 12.2 provider defects that REA reports (`ghidra-9996`, `ghidra-10154`) are in the
  encyclopedia error registry, so a truncated function can be attributed instead of guessed at.
- REA is the main analysis tool by policy: `AGENTS.md` now reads "REA first, Craft Anything for the
  gaps", and the native routes list REA ahead of Craft Anything. Craft Anything keeps the jobs REA does
  not do (behavior recon, evidence journal, agent rebuild) and the one-second inventory.
- Docs: `docs/binary-analysis.md` gains the REA routing table, the budget behaviour and the 12.2
  boundary; `AGENTS.md`, `docs/clean-room.md`, `docs/tools.md`, `docs/compatibility.md`,
  `docs/coverage.md`, `docs/companions.md`, `docs/standalone.md` and `kit/README.md` carry the new
  pins, counts and routing.

## 1.26.3 - 2026-12-11

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite. The kit gains one `rethis` command (plan, triage, tools, run, doctor) and a catalogued `rethis` shim.

## 1.26.2 - 2026-12-11

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite. The kit gains one `rethis` command (plan, triage, tools, run, doctor) and a catalogued `rethis` shim.

## 1.26.2 - 2026-12-11

AI-first contract: --json accepted on every command, capabilities and plan on every forge, an opt-in stdio MCP bridge (python kit/forge_mcp.py: plan, capabilities, doctor, run), and an agent-contract test in the suite. The kit gains one `rethis` command (plan, triage, tools, run, doctor) and a catalogued `rethis` shim.

## 1.26.1 (2026-12-09)

Documentation-only patch: the README hero now uses plainer workbench wording.

- README hero: product described as a Windows binary analysis workbench, with the
  tool list unchanged. No installer, catalog or tool behavior changes; the
  installed kit and its tool versions are unchanged.

## 1.26.0 (2026-12-08)

Triage names more of what games ship, pe-recon reads more of the PE and stops crying wolf,
and the source is linted on every push.

- `re-triage` names a game folder of Respawn's Source fork (Titanfall 2, Apex Legends) as
  `respawn` instead of Source, from the VPK 2.3 header, and points at the game's own LZHAM
  decoder. Before, the folder was routed to Source 2 Viewer, which reads none of it.
- `re-triage` identifies NSIS installers (7-Zip extracts them), executables with an
  embedded Godot pack (`gdre`), OLE/MSI, ISO, xz, bzip2 and zstd (7-Zip), Total War packs
  (`rpfm`), Ren'Py RPA archives (with a note on their index layout), Wwise banks and `.wem`
  streams (named by the WAVE format tag 0xFFFF), FMOD banks and FSB5 sounds, and Bink
  video/audio. Audio routes to `vgmstream`, now a quick analyzer under `--run`. A Wwise AKPK
  `.pck` package routes to QuickBMS: vgmstream exits 1 on the package itself (checked on a
  real game's `SFX.pck`). The JSON schema stays 1: new format ids and notes only.
- `re-triage` keeps a separate work folder for each game folder; two folders with the same
  name no longer share one.
- `pe-recon` adds delay-loaded imports (a graphics API loaded this way was reported as
  missing), exports, the PDB path with its symbol-server key, the TLS callback count, the
  mitigation flags (ASLR, high-entropy VA, DEP, CFG, SEH) and the link timestamp. Graphics
  DLL names found only as strings are listed apart from real imports.
- `pe-recon` counts a protection marker only as its own word. On a real 304 MB game
  executable it reported nProtect and Ricochet from `SpawnProtection`,
  `CryptUnprotectData` and `MissileProcessRicochets`; now it reports PunkBuster and Denuvo
  only. Ricochet is matched by its driver name, Vanguard by its file names, and EA
  AntiCheat is new. The extra fields cost time (best of 3, back to back): 1.56 s to 1.92 s on that
  file, 0.38 s to 0.49 s on a 55 MB one.
- `ghidra-mcp-up` reports a bridge that only speaks an MCP revision newer than the
  initialize handshake (JSON-RPC error -32022) as MCP with the revisions it supports, rather
  than as an unknown HTTP failure. It sends protocol version 2025-11-25, and `--help` prints
  usage instead of probing the network.
- Installer: a failed download, hash check or extract no longer leaves the archive in
  `sandbox\tmp`, and the `.sha256` file read for a published hash is removed after use.
- `Maintain.ps1` reports every refused cleanup target, not only the first one.
- `Install-Modkit.ps1 -NoUpdate` installs the kit's own scripts (`re-triage`, `pe-recon`,
  `aob-gen`, `ghidra-mcp-up`) from the current kit. Before, it kept the copies from the
  previous kit version, so an update run with `-NoUpdate` left the old triage in place.
  Doctor now reports such a stale copy (cause `stale`, fix `-Only <id>`).
- New lint checks in `scripts/verify.py`: `lint-python` (ruff, `ruff.toml`) and
  `lint-powershell` (PSScriptAnalyzer, including 5.1/7.4 syntax compatibility). A missing
  analyzer is reported as skipped with its reason; CI's Windows jobs require both. Ruff is
  pinned in `requirements-test.txt` and kept current by Dependabot.

## 1.25.0 (2026-12-04)

- `re-triage` tells a Respawn VPK (Titanfall 2 / Apex Legends, directory version 2.3) apart
  from a Valve VPK. Respawn entries use LZHAM alpha, which Source 2 Viewer and QuickBMS
  (LZHAM 1.0) cannot decode. Triage no longer routes them to Source 2 Viewer. It notes the
  route that works: calling the game's own decoder in `filesystem_stdio.dll`.

## 1.24.0 (2026-12-04)

Unity 6 IL2CPP games get a dumper that reads them, and triage says which one to use.

- New tool `cpp2il`: Cpp2IL pinned to the 2022.1.0-pre-release.21 Windows build. It reads
  IL2CPP metadata v23 to v39. Il2CppDumper's last release (v6.7.46, 2024) stops at v31 and
  exits with `Metadata file supplied is not a supported version[39]` on Unity 6000.3 games.
  The catalog now has 97 tools.
- `re-triage` reads the metadata version from `global-metadata.dat`, from a single file or
  a game folder. At v32 and later it puts `cpp2il` first and drops `il2cppdumper`, and it
  notes that unencrypted metadata still names every type, method and field in its string
  table. At v31 and earlier Il2CppDumper stays first.
- `re-triage` reads the Unity version from a game's `globalgamemanagers` and the engine
  revision from a bundle header. When a bundle's version is stripped (`0.0.0`), it names the
  setting UnityPy needs: `UnityPy.config.FALLBACK_UNITY_VERSION`.
- The Unity encyclopedia page has a Names and assets section with both routes and the UnityPy
  snippet.

## 1.23.0 (2026-12-03)

Doctor finds dead runtimes, one command verifies the source, and the kit stops piling up rollback copies.

- `-Doctor` checks that the runtime each shim is bound to still exists. A shim records the
  JDK, .NET, Node or Python found at install time; after a runtime update renamed that
  folder (a JDK patch release does), every such tool failed while Doctor still reported
  OK. It now fails with `bound to a runtime that is gone`, and a virtual environment whose
  base Python was removed fails the same way.
- Every Doctor failure prints its cause group (`missing`, `dependency`, `external`,
  `payload`, `shim`, `toolchain`) and the exact command that fixes it. `-Doctor -Json`
  returns one JSON document: counts, a row per tool, and a `failures` list with check,
  group, file, cause and fix.
- Doctor reads each tool folder once instead of up to three times with `Get-ChildItem`.
  Measured on a full kit (96 tools, 82,000 files) with a warm file cache: 10.1 s before,
  5.0 s after, identical output. A cold run on a hard disk is bound by the disk either way.
- One rollback per tool. The installer kept every replaced payload forever (33 copies,
  1.8 GB on one long-lived kit). Each run now keeps the newest rollback copy of every tool
  and the newest pre-update manifest, logs what it pruned, keeps every copy of a tool that
  failed in that run, and refuses a copy that contains a link. `maintain.cmd` reports with
  the same rule (it kept two); source rollbacks written by the updater count as one group
  (each version used to be its own group and was never pruned). A rollback is dated from
  the moment it was set aside, so "newest" means the last one replaced.
- `python scripts/verify.py` runs every check CI requires and ends with a `failures` list
  (check, file, one-line cause). `--quick` is the offline subset (about 5 s), `--live`
  adds the installed kit, `--json` prints one document, `--only` picks checks. CI and the
  weekly workflow call it, so there is one suite list; a test fails when a `tests/test_*`
  file is missing from it.
- Release archives are reproducible on any host. Entries are stored uncompressed, because
  deflate output depends on the zlib a Python build ships; `build_release.py <zip>
  --commit <tag>` now gives the published SHA-256 on Windows and Linux alike. The archive
  grows from about 205 KB to about 570 KB.
- `AGENTS.md` is 31% smaller (21.0 KB to 14.4 KB): the job-to-command table (about 80 rows), the
  runtime requirements and the retired ids moved to `docs/tools.md`, and the contract
  keeps the ten most used routes plus the pointer. A test requires a row for every shim
  the catalog installs; it found five the table never listed (`ilspy`, `texdiag`,
  `texassemble`, `qrenderdoc`, `peview`).
- `sandbox/log/modkit.log` rolls over to `modkit.log.1` past 2 MB.
- `pe-recon --help` exits 0 (it returned 2); `re-triage --version` prints the schema version.
- Removed two stale tracked files: `AUDIT.md` (a November audit note) and the empty `CURRENT.txt`.

## 1.22.1 (2026-12-03)

Repairs what the 1.22.0 wording pass broke; the new wording and the Reverse THIS! name stay.

- Release archives no longer carry agent working plans: `docs/superpowers/` and
  `docs/TERMINOLOGY_MAP.md` (shipped in 1.22.0) are out of the repository and the
  builder skips `docs/superpowers/`; updating from 1.22.0 removes them. The map
  also misnamed REA, which upstream expands as "Reverse Engineer Anything".
- Broken references fixed: `AGENTS.md` pointed at the renamed
  `docs/reverse-engineering.md` (now `docs/binary-analysis.md`); two table rows in
  `docs/coverage.md` and `encyclopedia/CLAIMS.md` were malformed; the vendored
  web API skill note named a nonexistent bundle skill (it is `reverse-engineering`);
  `docs/binary-analysis.md` doubled the backslashes in the owner pointer path and
  told agents to take `rea` from PATH instead of the kit shim.
- Catalog descriptions for ILSpy, ilspycmd, JADX, Vineflower, Crowbar and
  UndertaleModTool say what each tool recovers again (C#, Java, QC/SMD, game code)
  instead of a generic "analyzer".
- `re-triage` recognises Nintendo Switch NSP (`PFS0`) and XCI (`HEAD` at 0x100)
  files; it used to look for `HEAD` at offset 0, so real cartridge images came
  back unknown and any file starting with "HEAD" was called a Switch container.
- `Update-ReverseThis.ps1` downloads with the installer's curl stall and connect
  limits and bounds its release lookup to 60 s; under PowerShell 7 a stalled
  download could wait forever.
- MCP registration guidance: register REA and Craft Anything per analysis
  workspace (project scope) or on demand, since a user-scope server rides along in
  every request of every project. Existing registrations are untouched.
- New guards that failed before the fixes: current docs may not link to missing
  files, start a table row with `||` or double the pointer path's backslashes;
  internal plans may not be tracked or packaged; Switch magic offsets; bounded
  updater network calls.

## 1.22.0 (2026-12-02)

- Wording pass across documentation and catalog descriptions ("reverse
  engineering" to "binary analysis", "decompiler" to "analyzer"); tool names
  (re-triage, REA, rea) and the Reverse THIS! name unchanged. No code or test
  changes. It also shipped two internal planning documents and broke several
  references; 1.22.1 repairs both.

## 1.21.0 (2026-12-01)

- New `sandbox/bin/rea-mcp.cmd`, installed with `rea`: the one command an
  agent registers for REA's MCP server. It runs `rea mcp` with the kit JDK and
  Ghidra and defaults `REA_MCP_TOOL_FAMILIES` to `direct,native,session`
  (111 tools, ~139 KB of `tools/list` instead of 274 / ~413 KB); a client
  that sets its own families keeps them. Regression cases in
  `tests/test_installer.ps1` failed before the change.
- `docs/reverse-engineering.md` shows how to register it in every client with
  REA's own `mcp add`, and the two traps found doing so: Windows PowerShell 5.1
  drops the quotes around a launcher path with spaces, and a process started by
  the Claude desktop app (an MSIX package) cannot write `AppData` client
  settings, so VS Code and Hermes are registered from a separate terminal.

## 1.20.0 (2026-12-01)

- One route for native analysis: a fast first look, then REA for depth.
  `re-triage --run` now runs Craft Anything's built-in function inventory
  (`craft-anything-cli --deep native-functions-list`, read-only, about a
  second), and REA (`rea list-procedures`) is the first deep step it suggests
  for PE, ELF, Mach-O and IL2CPP targets, ahead of a raw `analyzeHeadless`.
  Covered by a new routing test in `tests/test_triage.py`.
- Why, measured on copies of `notepad.exe` and `curl.exe`: both tools hand
  pseudo-C to the same kit Ghidra 12.2, so the decompiled code matches. REA
  found more function bodies (474 vs 423, 1,781 vs 1,744) and returns typed
  dossiers; in an MCP session it opens a binary in 2.5 s, analyses once
  (~45 s) and then decompiles a function in ~0.2 s, where Craft Anything's
  Ghidra pseudo-code took 10-99 s per call. Craft Anything lists every
  function in under a second. The two run side by side without conflict.
- AGENTS.md, `docs/clean-room.md` and `docs/reverse-engineering.md` state the
  precedence: REA for depth, Craft Anything for the quick inventory and for
  clean-room study and rebuilds. The REA MCP sizes are documented (274 tools /
  413 KB for everything, 111 / 139 KB for `direct,native,session`) with a
  registration line that goes through the kit shim.

## 1.19.2 (2026-12-01)

- REA could not drive the kit Ghidra. The `rea` shim took the caller's
  `JAVA_HOME` (here JDK 21) although Ghidra 12.2 needs JDK 25, so
  `rea doctor --provider ghidra` reported `healthy: false` with `ghidra-java`
  config drift. The catalog entry now declares `needs_jdk: 25` like Ghidra, the
  npm install path provisions that JDK, and the shim carries the kit-selected
  JDK. Regression case in `tests/test_installer.ps1` failed before the fix.
- `rea-agents` 6.9.0 -> 7.0.0 (exact npm pin + integrity). Verified from an
  isolated install on the kit Ghidra 12.2 with JDK 25: `rea doctor` healthy, a
  read-only `list-procedures` of a `notepad.exe` copy (853 procedures) and
  `rea mcp doctor` (274 tools, 6 prompts). REA 7 refuses to launch Ghidra when
  its install path contains cmd metacharacters (`!`, `(`, `)`); documented.
- `reverse-api-engineer` 0.16.0 -> 0.17.0 (OpenTelemetry API floor 1.45.2,
  remote Chrome via `chrome_browser_url`). The vendored skill at `v0.17.0` is
  byte-identical; provenance updated. `--version`, `list --json` and the
  headless `agent --dry-run` pass through the kit shim.
- `scripts/check_upstreams.py` reported the caller's `JAVA_HOME` as the JDK
  REA and Ghidra use; it now reads the JDK recorded in `installed.json` (what
  the shims set) first. REA baseline 7.0.0, Java baseline 25.
- Removed the duplicate `companions` workflow: `maintenance` already runs
  `check_companions.py` on the same weekly schedule and on demand.
- Removed an unreachable second JDK block in `Install-GitHubZipTool`.
- `tests/test_catalog.py` now fails when the README diagram or STATE.md quotes
  a tool count different from the catalog; the README said 95 (catalog: 96).

## 1.19.1 (2026-11-29)

- `docs/clean-room.md` corrected against the 0.6.1 build. Deep mode needs no engine;
  Ghidra only makes the decompiled code richer. The engines the app can install
  itself are Ghidra, adb, jadx, apktool, Java, Rizin and Vineflower; Chromium, Frida,
  GDB, LLDB, mitmproxy, binwalk, unblob, ILSpy, tshark, objdump and rtl_433 must
  already exist on the machine. A fresh install has no AI backend: `ai detect` lists
  what it can see and `ai add` configures one. The project layout is now described as
  it is — a `--project` folder holds the evidence, unknowns, journal and annotations,
  while a rebuild folder holds `craft.json`, `capture/`, `app/`, `checks/` and its own
  `investigation.cany/`. The page also says upstream ships 0.6.1 as early alpha.
- Verified through the kit shim on this machine: `triage` on a copy of `notepad.exe`
  refuses in Clean room with `feature_missing`/`clean_room` and succeeds with `--deep`,
  and `doctor` reports Claude Code, GitHub Copilot, Grok Build and Hermes Agent
  answering after `ai add`.

## 1.19.0 (2026-11-29)

- New optional catalog tool `craft-anything` 0.6.1: clean-room study of a
  website, app or game, an evidence and unknowns journal, and an agent rebuild
  of it in a new project folder. Portable GUI (`craft-anything.cmd`), CLI
  (`craft-anything-cli.cmd`) and a stdio MCP server; the installer selects the
  official `windows-x64-portable.zip` and verifies GitHub's asset digest
  (`bd370fba...de54`), then flattens it to `sandbox/tools/craft-anything`. No
  client registration at install time. Route in `docs/clean-room.md`; the
  contract test is `tests/test_clean_room.py`.
- README triage commands: the `sandbox/bin/re-triage.cmd` path was committed
  with a backspace and a carriage return in place of its two backslashes, in
  five places, so the paragraph and the code block rendered as broken lines.
  Fixed; the file now holds plain text only.

- README follows the house layout: cover image, badges, anchor nav, a "What
  you get" summary, an installer options table, a "Start with triage"
  section and a how-it-works diagram. Proof images in `assets/presentation/`
  come from real runs of `re-triage` on copies of `notepad.exe` and a .NET
  framework assembly, and of `Install-Modkit.ps1 -Plan` / `-Doctor`. They
  live outside `docs/`, so release ZIPs do not carry them.
- The download-check claim now says what the installer does: a release
  download is checked against the publisher's SHA-256 when the release
  carries one.
- `docs/coverage.md`: the CUE4Parse link pointed at a deleted repository; it
  now points at the upstream project.
- `kit/README.md`: "the other two" helpers on the shared Python are three.

## 1.18.1 (2026-11-15)

- Reinstalling after deleting the kit works. A `kit.json` pointer left by a
  deleted kit folder, or naming this checkout after its `sandbox` was removed,
  stopped every later install with "Invalid owner pointer" and nothing could
  repair it. The installer now installs here, backs the old pointer up and
  registers this checkout. A pointer to another existing folder with a broken
  receipt still fails. `maintain.cmd -Apply` in a checkout with no installed
  manifest no longer fails.
- `re-triage --timeout` really stops a hung analyzer. Killing `cmd.exe` left the
  tool behind a `.cmd` shim running with the output pipes open, so triage waited
  for it anyway; a 1-second timeout waited 19 seconds in the reproducer. The
  whole process tree is now ended.
- FLOSS, UnityPy and Capstone update again. The 1.4.0 update list was never
  extended when they were added, so they stayed at their first installed
  version. Every catalog package without a pin now follows its registry; capa
  stays locked to its release tag.
- Downloads give up on a stalled connection (30 s connect timeout, 2-minute
  stall limit, retried) instead of hanging the install.
- New uninstall section in `docs/standalone.md`.

## 1.18.0 (2026-11-15)

- New optional tool `fmodel-mcp` (FModel MCP 1.2.0): a stdio MCP server on
  CUE4Parse that lets an agent open, search, inspect and export Unreal
  `.pak`/IoStore archives without the FModel GUI. Installed from the
  self-contained release zip after its GitHub SHA-256 check; the kit does not
  run its installer or register it with a client. Route, config and key
  handling in `docs/unreal-mcp.md`, which also points to UEFormat for bringing
  exports into Blender or Unreal.
- `reverse-api-engineer` 0.15.0 -> 0.16.0, with the upstream agent skill from
  the same tag. 0.16.0 adds an engineer-only `hermes` backend (your own Hermes
  model and sign-in) and an optional `codex` extra, removes collector mode and
  fixes `--model` for non-Claude SDKs and slow pages in chrome-mcp runs.
- Currency sweep of all 95 catalog tools: every other tool is at its upstream
  latest release. Supplied snapshots reviewed and their owners recorded in
  `docs/companions.md`; Marvel Rivals-specific tools are left to a Rivals forge.

## 1.17.2 (2026-11-14)

- Fix `Update-ReverseThis.ps1` with no arguments under Windows PowerShell 5.1:
  `$PSScriptRoot` is empty in an advanced script's `param()` defaults, so the
  updater had no destination and stopped with "The path is not of a legal
  form". The default is now set in the script body.
- The updater hands a digest-verified release to that release's own updater
  (once, guarded). A 1.16.1 ZIP install could not reach 1.17 because its
  updater rejected the new `skills/` folder; future layout changes are judged
  by the release that introduces them.
- Installs from 1.17.1 or older: run the latest release's updater once with
  `-Destination <kit>` (documented in `docs/standalone.md`). Found by updating a
  real 1.16.1 ZIP install; its private work files were preserved.

## 1.17.1 (2026-11-14)

- `re-triage` uses the kit it is installed in. It read the shared owner pointer
  first, so a second or `-InstallRoot` kit listed the owner's analyzers (tools it
  did not have) and wrote its workspace into the owner's `sandbox/work`. Order is
  now: `--kit`, the script's own kit, then the owner pointer for a source checkout
  without a sandbox.
- `-Doctor` without `-Only` verifies every installed tool and lists unselected
  catalog tools as optional instead of failing, so a kit built with `-Only` passes.
  A tool named with `-Only` must still be installed, and a kit with nothing
  installed still fails.
- Found by installing the published 1.17.0 ZIP into a fresh folder (spaces, `!`,
  parentheses) with one tool per install method: all eight installed with
  verified digests and every shim ran.

## 1.17.0 (2026-11-13)

- Update `reverse-api-engineer` to 0.15.0 (MIT, PyPI). Checked in an isolated
  venv and then in the kit: `--version`, `list --json`, and `agent --dry-run`
  with `--headless` and with the `auto` provider all pass. 0.15.0 keeps Claude
  runs away from the user's Claude Code settings, hooks and MCP servers, and
  reports `status: error` when no client was written.
- Ship the upstream agent skill for the same tag in
  `skills/reverse-api-engineer/` (unmodified, with its MIT licence and an
  `UPSTREAM.md` naming the commit and the kit-specific differences). Release
  ZIPs include `skills/`, and the source updater accepts it.
- `docs/web-api.md` covers the new `chrome-mcp` default (no HAR; use
  `--headless` or `agent_provider: auto` for a reusable capture) and why the
  shim is called from PowerShell rather than Git Bash.

## 1.16.1 (2026-11-13)

- Update REA to 6.9.0 (exact npm pin and integrity). Installed in an isolated
  root first, then `rea doctor --provider ghidra`, a read-only analysis of
  `notepad.exe` (853 procedures) and `rea mcp doctor` (255 tools, 6 prompts)
  passed with both the isolated Ghidra 12.1.4 and the kit default Ghidra 12.2.
  6.9.0 admits any Ghidra 12.x from 12.1; the shim still prefers the verified
  12.1.4 copy and keeps a caller's own `GHIDRA_INSTALL_DIR`.
- Follow Detect It Easy 4.0.0: its Windows asset is now `die_win64_qt6_<version>.zip`,
  so the old `portable` pattern silently held the kit on 3.21. The Qt6 build was
  checked against 3.21 on the same PE and .NET files before switching.
- `scripts/check_upstreams.py` follows the 6.9.0 range: Ghidra 12.1 and 12.2
  report `compatible`, 12.0 `incompatible`, any other REA version
  `unknown-version` until it is reviewed.
- The companion check reads the bundle's `PACKS.json` reverse pack (enable
  command, owner, floor, `ReverseThis/kit.json` detection) instead of README
  prose; the bundle 8.41 README rewrite had made the old check report false drift.
- Refresh the companion snapshot table: each supplied snapshot is compared with
  its upstream and given an owner (OBS MCP, both Unity MCPs, game-dev skills and
  Blender belong to the Starter Bundle; none is catalogued here).

## 1.16.0 (2026-11-12)

- Add `re-triage`: the first command for a target you have not seen. Give it a
  file or a game folder and it answers in one JSON document: what the target is
  and the evidence for that, every analyzer in the kit that reads it and whether
  it is installed, and the commands to run next.
- Formats are read from the bytes, not the extension: native, .NET, Go, UPX and
  PyInstaller PE files, ELF, Mach-O, WebAssembly, Java classes, DEX, APK, JAR,
  asar, common archives, Unity bundles and IL2CPP metadata, Unreal pak, IoStore
  and packages, Godot packs, GameMaker data, Valve VPK and BSP, REDengine
  archives, DDS, Switch containers, Lua and Python bytecode.
- A folder is identified by engine (Unity Mono or IL2CPP, Unreal, Godot,
  GameMaker, Source, Electron, Ren'Py, RPG Maker, REDengine, Creation Engine,
  Java) and the report points at the files that matter: for an IL2CPP game, the
  `GameAssembly.dll` and `global-metadata.dat` pair the dumper needs.
- `re-triage --run` executes only the quick, read-only static analyzers that are
  installed (`pe-recon`, `diec`, `rz-bin`, `7z l`, `texdiag`) with a time limit
  each, and keeps their output with the report under
  `sandbox/work/<name>-<hash>/triage`. A missing or failing tool is listed and
  the rest still run. The target is never executed, loaded or modified.
- Slow or interactive tools (capa, FLOSS, Ghidra, debuggers) are offered as next
  commands, not run for you.
- An unrecognised file says so, with its first bytes, instead of guessing.

## 1.15.2 (2026-11-12)

- Unattended runs no longer stall or abort on an unanswered UAC prompt. A failed
  Node or Python patch upgrade keeps the working runtime with a warning; it is
  fatal only when no compatible runtime remains.
- A failed JDK install is attempted once per run. Later Java tools fail at once
  with the first reason instead of each waiting for another prompt.
- Each run writes `sandbox/last-run.json` (`ok` and `failed` tool ids) so a
  caller can report a partial run without parsing the log. Failed tools keep any
  previously installed version.
- A kit folder move no longer leaves silent broken Python tools: pip console
  launchers keep the old absolute path. Doctor now reports such a venv, and a
  normal install rebuilds it with `venv --clear`.

## 1.15.1 (2026-11-08)

- The REA shim now prefers the isolated `sandbox/tools/ghidra-12.1.4` copy that
  REA 6.8.0 supports, while still honoring a caller-supplied
  `GHIDRA_INSTALL_DIR`. It discovers a JDK 21+ when the REA entry does not
  declare one, and runs the npm shim in a child `cmd` so REA's `endlocal` does
  not discard the selected paths or leak `PATH`/`JAVA_HOME` to the caller.
- Added installer regressions for isolated-Ghidra preference, caller override,
  and repeated shim generation.
- Website API documentation now names the actual provider requirements and
  keeps `catalog/tools.json` as the single version source.

## 1.15.0 (2026-11-08)

- Added optional `reverse-api-engineer` 0.14.0 (MIT, published PyPI release) as
  a private `pip-venv` catalog tool with a stable `reverse-api-engineer` shim.
  It does not register MCP, start a browser, install a global Python package or
  alter REA/REA MCP settings.
- Added `docs/web-api.md`, task routing in `AGENTS.md` and `docs/coverage.md`,
  and contract tests. The integration keeps generated clients and HAR captures
  under ignored `sandbox/work/web-api`; the stable release is pinned instead of
  mixing in unreleased `main` skill changes.

## 1.14.9 (2026-11-06)

- The upstream report selects the JDK REA/Ghidra actually use: a valid
  `JAVA_HOME` wins over an unrelated `java` on PATH. Evidence now records the
  PATH version, the JAVA_HOME version, the selected binary and its source.
- Added a mismatched-JDK regression test: PATH 25 versus JAVA_HOME 21 must report
  the JAVA_HOME value and `selected_source: JAVA_HOME`.
- Verified REA 6.8.0 with official Ghidra 12.1.4 alongside the existing 12.2
  install: JDK 25 satisfies Ghidra's `application.java.min=21`, so no JDK 21 was
  installed. `rea doctor`, real read-only analysis, and an MCP initialize plus
  `open_binary`/`binary_overview`/`list_procedures` call passed.

## 1.14.8 (2026-11-06)

- A file receipt must contain a complete 64-hex SHA-256. Empty, truncated,
  non-hex and path-escaping digests are reported `malformed`, never promoted to
  `installed`.
- Java compatibility is no longer a hardcoded Java-21 check. The currency report
  reads the selected Ghidra installation's `application.java.min`/`max` bounds
  and separates `within-ghidra-bounds`, `outside-ghidra-bounds`,
  `unverified-bounds` and `missing-java`; it records `JAVA_HOME` and PATH
  evidence and does not substitute for REA's own doctor.
- Regression tests cover empty/malformed/traversing receipt digests and Java
  bounds at 17, 21 and 25 against Ghidra 12.1 and 12.2 metadata.

## 1.14.7 (2026-11-06)

- The currency report no longer treats catalog pins or the Capstone test pin as installed tools. A tool appears in `installed` only when its owner-state receipt still matches this root, its directory and every receipt hash. Missing, stale, moved, malformed, changed and unverified states remain distinguishable.
- `.NET` probing parses every `dotnet --list-sdks` line and reports the highest suitable SDK plus the complete observed list, instead of trusting the first line.
- `--offline` has its own `offline` status. `network-unavailable` is reserved for a failed request.
- REA compatibility uses the published 6.8.0 policy: Ghidra 12.1.x is compatible, other 12.x lines are incompatible, missing Ghidra is explicit, and an unknown/new REA release is `unknown-version` rather than assumed compatible. Java is reported separately, including the stable REA JDK 21 boundary.

## 1.14.6 (2026-11-06)

- Scheduled-task ownership now parses the actual generated command template instead of matching text anywhere in the command. Encoded commands are decoded as UTF-16LE and must resolve to `Maintain.ps1 -All` under the recorded owner; comments, unrelated strings, appended commands, wrong executables, extra actions and mismatched owner paths are rejected. Removal requires the task owner to match the current root and still previews without mutating under `-WhatIf`.
- The MCP SSE reader is a line-oriented state machine that handles CR, LF and CRLF, including mixed combinations and splits at every byte. An event is dispatched only after a blank-line terminator; incomplete EOF, invalid JSON, unrelated events and wrong IDs are ignored.
- `aob_gen.py` now rejects PE optional headers smaller than the fixed fields it reads and bounds section counts, matching the strict reconnaissance parser.
- `scripts/check_upstreams.py` ships in the release ZIP and has a packaged `--offline` execution test. It reports observed installed versions, catalog/report baselines, latest releases, update status and compatibility separately; a missing .NET observation is no longer represented as installed.
- PE reconnaissance groups string indicators as anti-cheat, DRM/anti-tamper and protector/packer instead of treating them as equivalent detections. Existing `anti_cheat_markers` remains for compatibility; the grouped `security_indicators` field is added.

## 1.14.5 (2026-11-06)

- AOB wildcard matching now compiles one binary regex with `DOTALL` and searches from each previous match's start offset without copying the remaining file. Wildcards match `00`, `0A`, `0D` and `FF`; empty patterns terminate; invalid patterns return a structured JSON error.
- The MCP SSE reader keeps raw chunk boundaries and finds LF/CRLF/CR event terminators in the accumulated buffer, so an event split at any byte is recognized without EOF. Regression coverage exercises every split point of a valid event, keepalives, multiple data lines and matching JSON-RPC IDs.
- MCP readiness now completes the lifecycle with `notifications/initialized`, forwards the session and negotiated protocol version, rejects lifecycle failure, and requires identity, health and initialization for `ready=true`. Session cleanup remains best-effort.
- Scheduled-task validation counts actions, decodes `-EncodedCommand` as UTF-16LE, verifies the actual `Maintain.ps1 -All` invocation, accepts only a recognized legacy action, and refuses another existing checkout's task. Isolated fixtures exercise foreign, multi-action, malformed and valid encoded tasks without touching the real scheduler.
- Owner repair now fails loudly on ambiguous records, linked paths and missing manifests; `-All` stops before tool updates when ownership validation fails. A missing pointer parent is created only after link checks, with backups and rollback preserved.
- The installer rejects linked tool files, linked owner ancestors/pointers and linked shim targets. Generated shims now carry a SHA-256 receipt; Doctor detects missing, changed and linked shims, and cached installs regenerate a shim without downloading the large payload. Legacy rows without shim digests are reported explicitly.
- `pe_recon.py` rejects unsupported optional-header magic, truncated/out-of-bounds headers, directory and section tables, and raw section ranges; anti-cheat and proxy results are labelled indicators/candidates rather than guarantees.
- Packaging coverage now executes `pe_recon.py` from the extracted release payload and checks that `aob_gen.py` starts without the source module path.
- Added a read-only `scripts/check_upstreams.py` report for Ghidra, GhidraMCP, REA, ILSpy, `ilspycmd`, .NET and Capstone. It never blocks CI on upstream drift.

## 1.14.4 (2026-11-06)

- GhidraMCP health now uses the official JSON `/health` envelope; server identity, health and loaded-program state are separate. The MCP bridge probe accepts JSON or Streamable HTTP SSE, validates the initialize ID/result/serverInfo, handles keepalives and fragmented events with time/byte/event bounds, and cleans up sessions best-effort. Ten offline fixtures cover malformed, unrelated, error and oversize responses. No real bridge handshake was available on this machine; `analyzeHeadless` remains the fallback.
- Scheduled-task registration now refuses an existing task without a Reverse THIS! owner marker and keeps `-Remove` usable without the former `Maintain.ps1`. The task command is encoded rather than interpolating paths into PowerShell source, and `-At` is parsed as a real time.
- Partial owner repair validates pointer and manifest independently, regenerates a missing pointer from an intact manifest, refuses reparse-point writes, and retries transient Windows file-replace locks.
- AOB signatures now use overlapping match counts, executable-section selection for `--pattern`, executable-only `--rva`/`--offset`, section-bounded disassembly and structural PE validation. Nine synthetic PE fixtures cover overlaps, header duplicates, multiple executable sections, truncation and unsupported machines.
- Companion drift checks parse `-Packs reverse` or combined pack examples instead of one brittle literal; offline fixtures gate the parser in regular CI.
- Windows `test_delivery.py` now runs in both PowerShell matrix jobs via `PSHOST`; the live companion check remains scheduled/manual.
- Documentation now states that `Maintain.ps1 -Test` is not the full integration suite, and adds a dated compatibility inventory.

## 1.14.3 (2026-11-06)

- Scheduled maintenance previews: `-RunNow -WhatIf`, `-Remove -WhatIf` and registration `-WhatIf` cannot execute a child process, unregister a task, or falsely report success. Isolated what-if tests never touch real tasks.
- Owner repair now validates the pointer and `installed.json` independently; a current pointer with a stale manifest is repaired without requiring cleanup candidates, with backups and rollback.
- Re-registering the optional weekly task reports an obsolete owner before replacing it; its absolute task path remains visible and fails in Task Scheduler if the old checkout is gone instead of running stale source.
- AOB fixtures now require a pinned test dependency (`capstone==5.0.9`); both CI jobs install it and the three encoding tests are mandatory rather than skipped.

## 1.14.2 (2026-11-06)

- Log the optional weekly maintenance task output to `%LOCALAPPDATA%\ReverseThis\maintenance.log` and document removal with `-Remove`. This is the only change after the 1.14.1 correctness release.

## 1.14.1 (2026-11-06)

- Reject a cached tool when any file bound by its existing receipt is missing or changed. A modified executable can no longer be legitimized by rerunning the installer; Doctor continues to fail changed bytes, and the prior payload remains recoverable.
- Bound maintenance cleanup to explicitly owned directories; source caches only under `scripts/`, `tests/` and `kit/`; refuse reparse points; honor the installer lock; and repair `kit.json` plus `sandbox/installed.json` together with rollback backups, independently of cleanup candidates.
- Make `-Test` work from the published ZIP with packaged catalog/version checks while retaining the full developer suite in a checkout. Add `Register-Maintenance.ps1` as an explicit opt-in weekly user task.
- Correct AOB wildcarding to use Capstone encoding offsets, distinguish RIP displacement from immediates, handle short/near branches and reject unsupported architectures; uniqueness is checked in executable sections.
- Fix `JAVA_HOME` discovery and validate HTTP service identity for the optional Ghidra MCP bridge instead of accepting any response.

## 1.14.0 (2026-11-05)

- Add `Maintain.ps1`/`maintain.cmd`: dry-run by default; `-Apply` prunes kit-owned temp, caches and rollback copies with a two-copy recovery floor, repairs a stale owner pointer after a move, `-UpdateTools` refreshes and runs Doctor, and `-Test` runs local checks.
- Add the maintenance CI job and weekly read-only contract check.
- Rewrite the README around the add-on model: Bundle recommended but optional, forges independent, no duplicated authoring stacks.
- Follow the moved `Github/` and `Ai tools/` roots and split owners; NeoXtractor current to v3.3. Catalog remains 92 tools.

## 1.13.3 (2026-11-05)

- Follow the moved tool roots and bundle scope split without copying sibling projects: `Github/rea-main`, `Github/CLI-Anything-main`, `Github/context-mode-main`, `Github/CLibDT`, `Github/zIDK`.
- Document the `Ai tools` game forges, `Github/Unity-MCP-1/2`, Blender, and the `Bundle-Splits` owners (`img2threejs`, `uabs-image-stack`/comfy-kit) as separate owners. Reverse THIS! stays the RE addon; it does not install their templates, MCPs, model assets or game-specific toolchains.
- Link Risk of Rain 2 authoring to `Tools/Ai tools/Risk-Of-Rain-2-Forge`; extraction/conversion remains in this kit.
- Catalog remains 92 tools. Local kit at the moved path reports 92 installed, NeoXtractor now v3.3, Doctor clean.

## 1.13.2 (2026-11-03)

- Read `GH_TOKEN` or `GITHUB_TOKEN` when `gh` is missing or not logged in. Anonymous GitHub API calls are capped at 60 per hour, fewer than one full catalog run needs.
- The `rea` shim points `GHIDRA_INSTALL_DIR` at the kit Ghidra unless the caller set one. REA 6.8.0 still refuses Ghidra 12.2 (it accepts 12.1.x); upstream main already accepts 12.x, so the Ghidra provider starts working with the next REA release.
- Correct the docs: Context7 has not indexed `/senjuwoo/reverse-this`, so agents read `encyclopedia/` from disk first. Add an REA row to the agent tool table and refresh the companion snapshot table (REA main, CLI-Anything, Context Mode, CLibDT, zIDK).

## 1.13.1 (2026-11-02)

- Fix NeoXtractor breaking the companion install when upstream published v3.3 without binaries. Unpinned GitHub archive tools now select the newest stable release containing their required Windows asset, with a visible fallback log instead of a permanent version pin.
- Preserve exact release pins, asset-ambiguity failures, digest verification and newer installed payloads. Automatically take a newer release once its matching binary exists.
- Add offline regression checks for source-only latest releases, paginated history, draft/prerelease exclusion, exact pins, ambiguous assets, missing binaries and API failures. Fresh and cached NeoXtractor installs verified against upstream v3.3/v3.2.

## 1.13.0 (2026-11-01)

- Add `encyclopedia/engines/neox.md` with the NPK fingerprint, the honest per-title coordinate/depth caveats, the NeoXtractor/QuickBMS/Rime route and verification steps.
- Encyclopedia is 29 files / 8 registry rows.

## 1.12.1 (2026-11-01)

- Clarify the QuickBMS NPK route: create the output folder first, because QuickBMS prompts for confirmation and fails in non-interactive shells.
- Correct the vgmstream licence wording in `docs/currency.md`.

## 1.12.0 (2026-11-01)

- Add NeoX NPK coverage: `neoxtractor` (GUI, AGPL-3.0, 75 MB) and `quickbms` (GPL-2.0, 16 MB). QuickBMS extracted `Once Human\res_global-normal_pack_17.npk` with a community NXPK BMS script; NeoXtractor is the out-of-box GUI route.
- Add the League source/mod pipeline tools used by the Gnar workspace: `ritobin-tools`, `lol2gltf` and `vgmstream`.
- Add [docs/neox.md](docs/neox.md) and [docs/risk-of-rain-2.md](docs/risk-of-rain-2.md), covering Once Human NPK, Gnar's League route, Ultron's CUE4Parse/UE5 route, and Kisame's XFBIN/Naruto Storm 4 route.
- Catalog is 92 tools. Manual-only: Rime (Once Human), ltk-tex-utils, BnkExtractor, xfbin_parser and CUE4Parse where their releases/licences do not permit clean bundling.

## 1.11.0 (2026-11-01)

- Add `wadtools` (GPL-3.0, 2.96 MB Windows ZIP) for League of Legends/Teamfight Tactics `.wad.client` listing and extraction. Verified against the installed `DATA.wad.client`: 4,653 chunks, 145.6 MB uncompressed.
- Add the [League WAD/LTK route](docs/league.md) and the [Naruto CPK/XFBIN and UE4 route](docs/naruto-storm.md). Document LTK Manager, CriPakTools and NSC-Toolbox as manual-only where their licences/releases do not permit bundling.
- Catalog is 87 tools. ReXGlue remains a manual Xbox 360 route.

## 1.10.0 (2026-11-01)

- Add `nstool` (MIT, 487 KB Windows ZIP) for Nintendo Switch NSP/XCI/NCA/RomFS inspection and extraction.
- Add `switch-toolbox` (GPL-3.0, 44 MB) for BNTX textures and common Switch formats; TRMDL viewing is incomplete for Scarlet/Violet.
- Add the [Pokémon Switch native-port and modding route](docs/pokemon-switch.md): Game Freak's proprietary engine, extraction, Blender model conversion, pkNX data limits, and the Godot/Unity/UE5 trade-off. No automatic emulator-to-native converter is claimed.
- Document UABEANext as a manual/nightly Unity route; it has no stable release. ReXGlue remains a manual Xbox 360 route.

## 1.9.7 (2026-11-01)

- Add a manual Xbox 360 XEX/PPC static-recompilation route for ReXGlue. It is not auto-installed: the official v0.10.0 Windows ZIP is 44.7 MB, and its `rexruntime.dll` is a known Defender heuristic false positive (28/71 engines, upstream issue #485). The route documents source/nightly verification, Visual Studio 2022/Clang 20, CMake, Ninja and the manual per-game work.

## 1.9.6 (2026-10-31)

- Refresh the dated currency note: `flare-capa` and capa-rules are now 10.0.0 (2026-10-16), and wasm-tools is 1.263.0 (2026-10-30). The installed kit already had both; the documentation was stale.

## 1.9.5 (2026-10-31)

- Add `scripts/check_companions.py` and the scheduled `companions` workflow: a read-only check of the Starter Bundle's reverse-this floor, asset template and owner, plus the Skyrim Forge ownership link. It reports drift without syncing or writing to either repository.
- Document the check in `docs/companions.md`.

## 1.9.4 (2026-10-31)

- Correct the last stale provider count: `docs/reverse-engineering.md` now says "all supported providers" instead of "five".
- Clarify that the kit may reuse an existing `um` installation rather than claiming it consumes one.
- Make the no-launcher Ghidra MCP test deterministic by pointing `REVERSE_THIS_KIT_ROOT` at an empty temporary kit.

## 1.9.3 (2026-10-31)

- Make the agent-first path explicit: the README says install once and then ask; `AGENTS.md` and `docs/reverse-engineering.md` say the agent runs the shim itself and never asks the user to start a server or open a GUI.
- `ghidra-mcp-up --launch` now resolves the kit root, waits for both layers when a launcher exists, and when none is configured returns an optional-MCP message pointing to `analyzeHeadless` instead of a missing manual start file. Added a regression test for the no-launcher path.
- Ghidra MCP is documented as optional; unattended Ghidra analysis uses `analyzeHeadless`, so one-click install needs no server setup.

## 1.9.2 (2026-10-31)

- Document the overlap and synchronization rule: detect the shared tool or runtime first, skip a current copy, update an older owned copy in place, preserve a newer or unknown copy, and never create a parallel installation. `-Force` is the explicit reinstall.
- Verified the behavior: a second `-Only pe-recon` run logs `skip pe-recon`, and the bundle path reuses the existing shared Python instead of installing another.

## 1.9.1 (2026-10-31)

- Fix `Update-ReverseThis.ps1` so its public-source allowlist accepts `encyclopedia/` and `kit/`. Without this, the bundle's optional `reverse` pack verified the 1.9.0 archive and then refused it as an unsafe source path.
- Add a delivery test that deploys the built product through `Update-ReverseThis.ps1` and checks `VERSION`, `context7.json`, `encyclopedia/` and `kit/`.

## 1.9.0 (2026-10-31)

- Add the Context7-indexed `encyclopedia/`: engine fingerprint cards (Creation, Unreal, Unity, RAGE), the 6-tier route ladder, IPC seqlock header and Python reader, ReShade reprojection template, WARP reversed-Z harness, IPC link harness, proxy-entity bridge, Ghidra/Frida/AOB recipes, version-pinned game notes and an error registry.
- Add the `local-script` catalog method and three helpers: `pe-recon` (JSON PE fingerprint), `aob-gen` (wildcard AOB signature) and `ghidra-mcp-up` (Ghidra plugin 8080 / MCP 8081 probe). They install from `kit/` with generated Python shims; `aob-gen` pulls the `capstone` catalog tool automatically.
- Correct the draft plan: BSA is Skyrim and BA2 is Fallout 4/Starfield; GhidraMCP's Ghidra-side HTTP is 8080 and the MCP bridge is 8081; a ReShade effect's depth input is read-only (as of the 6.x runtime), with an add-on or draw hook as the route to geometry; stripping `FILE_FLAG_NO_BUFFERING` is unsafe; `pefile` is not required for AOB mapping. See `encyclopedia/VALIDATION.md`.
- Tests: encyclopedia contract and link check, local helper harnesses (C++ only when g++ is present), and the product ZIP now includes the `kit/` helpers.
- Add `encyclopedia/CLAIMS.md`: every limit names its tool, version, mechanism and escape hatch, and the encyclopedia test rejects permanent "impossible" wording. Limits are dated observations, not hard blockers.
- Add `encyclopedia/anticheat-risk.md`: anti-cheat is a dated risk tier, not a blanket ban. It records the Marvel Rivals 2026-10-15 mod policy and the Monster Hunter Wilds modification warning, with cosmetic-only and no-competitive-advantage rules and an explicit account-risk decision.
- Document modular composition: the Starter Bundle is the base (providers, shared compilers/runtimes, general skills, GitHub/work hygiene), Reverse THIS! is the optional RE layer, and Skyrim Forge/other forges own game-specific authoring. The README and `AGENTS.md` state the ownership matrix and shared-payload contract. The product ZIP now includes `context7.json` and `encyclopedia/` so the local Context7 fallback works offline.

## 1.8.0 (2026-10-31)

- Add 21 tools for the gaps that generic app and game work kept hitting. Native: UPX, YARA, GoReSym, Dependencies, Rizin, System Informer and FLOSS. JVM/Android: Vineflower and uber-apk-signer. Unity scripting: UnityPy. Engines: WolvenKit (GUI and CLI), Mod Engine 2, Smithbox, Crowbar, BSPSource, Source 2 Viewer (GUI and CLI), UndertaleModTool (GUI and CLI) and RPFM.
- Re-verify every GitHub-release entry against its current upstream release: all 41 existing patterns match exactly one asset, and each new pattern was tested the same way before it was added.
- Keep the existing rules: one asset per release, digest-verified downloads, shims only for executables confirmed inside the archive, and shared JDK 25 for the Java tools (BSPSource needs Java 24+, Vineflower 17+, uber-apk-signer 8+).
- Document what stays manual or excluded: REFramework ships one zip per game, CodeWalker publishes no release, Cutter is an optional GUI over the installed rizin CLI, RetDec's last release is from 2023, and de4dot is archived.

## 1.7.0 (2026-10-29)

- `-Doctor` re-hashes the files each install receipt binds (shimmed executables and key files) and reports a changed one as `CHANGED` (exit 1) instead of present; a tool without a receipt is `UNVERIFIED`. All 59 tools on the maintainer kit verify. A regression test proves the old doctor accepted a changed binary.
- Releases publish themselves: `release.yml` runs after ci passes on main and a VERSION with no tag yet is the release request. It waits for every other check on that exact SHA, builds twice from the commit, requires identical bytes, attests the build, publishes and re-downloads to compare. The maintainer pushes to main after the local gate; rulesets block force-push and deletion, and Dependabot pull requests merge themselves when green.
- The ownership model is linked from the bundle README instead of restated; the bundle installs this kit's latest release (it pins none). CURRENT.txt had stayed at 1.6.0.
- Tests call `.\install.cmd` and `.\probe.cmd` explicitly, so they pass where `NoDefaultCurrentDirectoryInExePath` is set (hardened shells), as they already did on CI.

## 1.6.1 (2026-10-28)

- Correct replica-skill source provenance: default-branch discovery resolves and records an immutable commit and archive digest.
- Refresh the verified owner and dual-shell handoff; no tool catalog, provider settings or installed tool versions change.

## 1.6.0 (2026-10-27)

- Add the MIT replica-skill pack (app recon, clean-room rebuild, parity diff) as an optional source archive under sandbox/tools; the receipt records the installed commit. Load the skills with: Copy-Item -Recurse sandbox\tools\replica-skill\replica-* $HOME\.claude\skills\.

## 1.5.0 (2026-10-27)

- Add a reproducible repository-owned product builder from exact Git objects; private/untracked files, development ledgers and changelogs stay outside runtime ZIPs.
- Source updates back up and retire unchanged obsolete release-owned files with rollback; personal edits/collisions and private target work remain preserved.
- Explicit source/target ownership and local/publication defaults, including public GitHub/MIT for original work when requested.

## 1.4.1 (2026-10-26)

- Fix shared Python probing under Windows PowerShell 5.1: dictionary keyword arguments survive the native command boundary without embedded quote loss.
- Exercise an actual shared Python interpreter in both CI shells in addition to canned runtime fixtures.

## 1.4.0 (2026-10-26)

- Reuse the registered owner kit from another checkout and keep explicit isolated test roots separate from its pointer.
- Discover shared base Python and compatible Node/npm independently; provision missing official prerequisites and patch manager-owned installations without replacing app runtimes.
- Resolve owned pip, npm and NuGet package updates on normal runs; retain intentional pins, newer compatible versions and transactional backups. Add NoUpdate and read-only Offline modes.
- Reuse explicit owner tool receipts in place, including scoped UABS_TOOL_ROOTS candidates; validate file hashes without launching GUI tools.
- Add an official digest-verified source release updater with fresh empty-destination support, previous-release hash checks, local-edit/collision refusal and retained source backups; preserve Git development roots and private sandbox files.
- Retain selected Java/.NET/Node runtime bindings in normal and NoUpdate shims, repair missing matched capa support files and bind external capa support directories correctly. Recheck the installed source version under its lock to preserve a newer concurrent release.
- Document standalone setup, companion ownership and the supplied upstream snapshot licenses; test local source archives and runtime/receipt failure boundaries.
## 1.3.0 (2026-10-25)

- Own the optional REA CLI and specialist analysis guidance.
- Pin npm versions/integrity before activation; reuse matching global REA without changing it.
- Document shared compiler and Skyrim companion ownership.

# Changelog

## 1.2.1

- Roll back capa's matched package, rules and signatures together when an update fails; reject incomplete support payloads.
- Route full and support-only capa installs through the same transaction; retry transient Windows JSON replacement failures without deleting good state.
- Preserve batch exit codes, literal punctuation in command paths and deeply nested pointer extensions.
- Provision the .NET 10 SDK/runtime required by current ilspycmd, including alongside older Starter Bundle prerequisites.
- Test the real batch entrypoint, failed backups and dependency updates; build, modify and rebuild an owned APK and statically scan capa's own launcher.
- Correct the Cpp2IL retirement rationale and document its current preview as a manual analysis route.

## 1.2.0

- Add Android/Java decompilation and APK rebuilding, Electron ASAR, PyInstaller extraction, static capability triage, Kaitai format parsers, WebAssembly tools and LIEF binary analysis.
- Add an optional Windows Sandbox launcher with read-only inputs/tools, disabled networking and one writable output folder.
- Repair malformed installed records; recreate missing shims and preserve CLI working directories, environment and exit codes.
- Validate replacement executables before promotion; retain last-good payloads and roll back failed updates.
- Use exact GitHub asset digests, immutable source commits, atomic state writes and an exclusive install lock.
- Ignore private work, backups and state snapshots; document companion integration and remaining target/runtime limits.
- Test installer behavior and Sandbox configuration in Windows PowerShell 5.1 and PowerShell 7.

## 1.1.0

- 7-Zip, LDtk, OpenBOR, and the official Fighter Factory Windows portable are installed. LDtk's installer is unpacked and not run. OpenBOR's rar is unpacked with 7-Zip.
- Helldivers 2: HD2Runtime SDK, runtime, examples, and mod template; ModBuilder; the community SDK; Bingus Shared Loader.
- R2API source from the current release tag.
- Sleeping Dogs TheoryEngine source, SDK source, and the SDK example playground. The game executable and its PDB are not downloaded.

## 1.0.0

- One-click Windows installer. Tools unpack under `sandbox/tools` and are called through stable shims in `sandbox/bin`.
- Machine pointer at `%LOCALAPPDATA%\ReverseThis\kit.json` for a chat that was not opened inside the clone.
- Catalog cut list: archived projects, stale binaries, and non-portable installers are not downloaded.
- Asset patterns are locked to a fixture so a broad match cannot grab the wrong zip.
- Ghidra's JDK lookup no longer assigns PowerShell's read-only HOME variable.
- Frostbite: Frosty Editor and Frosty Mod Manager. The rewrite publishes no binary.
- Godot: current stable mono editor (console shim) and GDRE Tools for packed games.
- IKEMEN Go and Pixelorama.
- LDtk, OpenBOR and Fighter Factory stay manual. Their published Windows files are an installer or a rar.
- Helldivers 2 SDKs, Sleeping Dogs TheoryEngine and its SDK, and R2API are not downloaded.
