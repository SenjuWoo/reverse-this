# Reverse THIS! agent contract

You are in a binary analysis and inspection workbench. Check the installed manifest; catalog entries alone do not prove tools are installed. Do not search the disk.

The `sandbox` directory is not process isolation. Tools and targets inherit the launching account's permissions. Inspect unknown targets in a separate VM or Windows Sandbox when isolation is needed; do not claim this folder provides it.

## Find the kit

1. Read `%LOCALAPPDATA%\ReverseThis\kit.json` when present. Its validated `kit_root`, `installed_json` and `bin` identify the canonical owner; a different source checkout reuses it.
2. Read that owner's `sandbox/installed.json`. Call the shims it names under `sandbox/bin`.
3. If no owner pointer exists, this source directory is the initial kit root. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-Modkit.ps1` when installation is needed.
4. Tests use an explicit `-InstallRoot` and isolated state. That override never rewrites the shared pointer. An invalid owner receipt for another existing folder is a repair issue, not permission to create a duplicate kit. A pointer whose kit folder no longer exists (or that names this checkout after its `sandbox` was removed) is not an owner: the installer installs here and backs the old pointer up.
5. Stop if none of those exist. Ask for the kit root. Do not scan `Program Files`, Downloads, or a personal tools dump.

`Install-Modkit.ps1 -Plan` prints the catalog without network or writes. Normal runs update old owned release/pip/npm/NuGet tools while preserving pins and newer valid versions; each run keeps the newest rollback copy of each tool and the newest pre-update manifest. `-NoUpdate` retains installed versions of upstream tools; missing selections can install, and the kit's own scripts (`re-triage`, `pe-recon`, `aob-gen`, `ghidra-mcp-up`) always follow the kit. `-Doctor`/`-Offline` check receipts, files and that the JDK, .NET, Node or Python each shim is bound to still exists, without network, setup or writes; each failure prints its cause group and the fix command, and `-Doctor -Json` returns one JSON document ending in a `failures` list. It does not prove runtime behavior. Add `-DebugLog` for detailed diagnostics. The workbench provisions its own missing shared prerequisites; the bundle is optional. Read `docs/standalone.md` before changing ownership or using external tool receipts, and `docs/companions.md` for task routing and snapshot provenance.

`maintain.cmd` is dry-run by default. `maintain.cmd -Apply` removes only explicitly owned disposable files (temp, rollback copies beyond the newest per tool, and source caches), repairs the owner pointer and `sandbox/installed.json` independently after a directory move, and refuses linked or unknown paths. `-UpdateTools` refreshes the catalog and runs Doctor; `-Test` verifies only the packaged catalog/version contract, or catalog/encyclopedia in a source checkout; it is not the full integration suite. `Register-Maintenance.ps1` is the explicit opt-in for a weekly user task; it refuses tasks without the Reverse THIS! owner marker and honors `-WhatIf` for run, remove and registration.

## Composition

This repository is the optional binary analysis layer. It owns REA, the analysis payload catalog, `sandbox/bin` shims, the target workspace and the encyclopedia. It also provides an optional, thin adapter around `reverse-api-engineer` for website HTTP API reconstruction; it does not install provider skills or register browser/MCP services. It does not own provider setup, shared compilers/runtimes, general skills or GitHub/work-hygiene routing (the Starter Bundle owns those), and it does not own Skyrim records, Papyrus, assets, xEdit, LOOT, the Creation Kit or houseCARL (Skyrim Forge and other forges own those).

- Route Skyrim work to Forge; route provider, general-skill and GitHub work to the bundle.
- Reuse `UABS_PYTHON`, `UABS_TOOL_ROOTS` and an existing `um` installation. Do not install a second base interpreter beside a working one.
- Do not edit another owner's ledger, provider settings, trust, model choices or MCP profiles.
- 7-Zip and DirectXTex are this kit's payloads; another forge may reference `sandbox/bin/7z.cmd` and the DirectXTex tools instead of duplicating them.
- Each repository releases independently; the bundle's optional `reverse` pack calls this installer rather than copying its catalog.

## Run it yourself

The user installs once (`install.cmd`) and then asks. Do not hand the user a command list or ask them to start a server.

- Resolve the kit pointer, read `sandbox/installed.json`, and call the `sandbox/bin` shim.
- Native decompile: `analyzeHeadless.cmd`; no server is required.
- Ghidra MCP is optional. Run `ghidra-mcp-up.cmd --launch` only when a bridge is configured; if it reports no launcher, use `analyzeHeadless` and say MCP is optional. Do not ask the user to install or start it.
- GUI tools (Ghidra, x64dbg, ImHex, RenderDoc): launch them yourself when the task needs the GUI; do not ask the user to open them.
- If a shim fails, read its log and report the exact error. Do not offload the command to the user.

## Paths

| Path | Use |
|---|---|
| `sandbox/bin` | Every CLI. This is the stable path. |
| `sandbox/tools/<id>` | Unpacked files, including loaders you copy into a game |
| `sandbox/work/<target>` | Decomp, dumps, captures, notes |
| `sandbox/log/modkit.log` | Installer failures |
| `sandbox/backups/<id>-<unique-id>` | Replaced payloads retained for rollback |
| `%LOCALAPPDATA%\ReverseThis\kit.json` | Absolute kit root on this machine |

Put the game's decomp and extracts in `sandbox/work`. Do not commit that directory, game files, or `sandbox/tools`.

## Start with triage

For a target you have not looked at yet, run `sandbox/bin/re-triage.cmd <file-or-folder>` first. It reads the bytes (or, for a folder, the engine markers), and returns JSON: the format and the evidence for it, which analyzers in this kit read that format and whether each is installed, and the exact commands to run next. Add `--run` to execute the quick read-only static analyzers and keep their output under `sandbox/work/<name>-<hash>/triage`. It never executes the target. `--timeout` (default 120 s per analyzer) ends the whole process tree a shim started. A tool listed as not installed is a fact to report or fix with `Install-Modkit.ps1 -Only <id>`, not a reason to stop. The table below is the manual route when you already know the format.

## REA first, Craft Anything for the gaps

REA is the default for every binary question: it reads the target and answers with evidence. Craft
Anything fills what REA does not do — behavior recon of a website, app or game, and an agent rebuild of
one in a new folder — plus one instant first look when Ghidra is not wanted.

1. `re-triage --run` runs the quick read-only readers, including Craft Anything's built-in function inventory (`craft-anything-cli --deep native-functions-list`): every function with size, blocks and thunks in about a second, read-only, no project written.
2. REA is the default for depth: `rea list-procedures` / `rea function <path> <address>` on the CLI, or its MCP session in an agent (open the binary once, then decompile, callers, xrefs and call paths). It finds more function bodies, returns typed dossiers and, once its session is warm, decompiles a function in about 0.2 s.
3. REA 7.1.0 also reads formats nothing else in the kit names, and `re-triage` gives the exact subcommand: Go and .NET assemblies, IL2CPP metadata (versions 24, 27, 29, 31, 39 — no dumper needed), WebAssembly, compiled Python, Windows event logs and shortcuts, SQLite, model weights, NuGet/VSIX, ISO and pcap. Those readers are bounded single passes, so `--run` executes them. Pass `--json` for a machine-readable artifact; a result over REA's 32 KB agent budget comes back as a retained summary, and `--detail complete` or `--evidence_output <file>` keeps the whole record.
4. Craft Anything stays the tool for clean-room study and an agent rebuild of a site, app or game (`docs/clean-room.md`), and for a quick inventory when Ghidra is not wanted. It does not replace REA for binary depth.

Measured on 2026-12-01 against copies of `notepad.exe` and `curl.exe` (`VALIDATION.md`); the same
`notepad.exe` copy still reports 853 procedures on REA 7.1.0 with Ghidra 12.2 (2026-12-14). Both tools
decompile through the same kit Ghidra 12.2, so the pseudo-C is effectively identical; they run side by
side without conflict. Re-measure when either upstream changes its engine.

## Which tool

`docs/tools.md` is the full job-to-command table (about 80 rows), with runtime requirements and the retired ids the installer no longer downloads. Read it when you know the format; run `re-triage` when you do not. The routes used most:

| Job | Command |
|---|---|
| Unknown target | `sandbox/bin/re-triage.cmd` |
| Native analysis | `sandbox/bin/rea.cmd` (agents: `rea-mcp.cmd`), `analyzeHeadless.cmd`, `ghidra.cmd` |
| .NET | `sandbox/bin/ilspycmd.cmd`, `dnspy.cmd` |
| Unity | `il2cppdumper.cmd` (metadata v16-v31), `cpp2il.cmd` (v23-v39, Unity 6), `assetripper.cmd`, loaders under `sandbox/tools` |
| Unreal | `fmodel.cmd`, `fmodel-mcp.cmd --config <json>` (`docs/unreal-mcp.md`), `repak.cmd`, `retoc.cmd` |
| Android / Java | `jadx.cmd`, `apktool.cmd`, `vineflower.cmd` |
| PE facts, signatures | `pe-recon.cmd`, `aob-gen.cmd`, `diec.cmd`, `capa.cmd`, `floss.cmd` |
| Live process | `frida.cmd`, `x64dbg.cmd`, `systeminformer.cmd` |
| Website HTTP API | `reverse-api-engineer.cmd` (`docs/web-api.md`) |
| Clean-room study and rebuild | `craft-anything-cli.cmd` (`craft-anything-cli.cmd mcp` for agents; `docs/clean-room.md`) |

Java, .NET, Node and Python tools run through shims that bind the runtime the installer recorded; call the shim, not the jar or script. REA needs a kit root without cmd metacharacters (`!`, `(`, `)`, `&`, `%`); details and the REA/MCP registration route are in `docs/binary-analysis.md`.

The `encyclopedia/` directory at the kit root is the local knowledge base; read it from disk first (Context7 has not indexed `/senjuwoo/reverse-this` as of 2026-11-03, so a Context7 lookup is optional and one probe at most). It holds engine cards, the 6-tier route ladder, IPC/shader blueprints, Ghidra/Frida/AOB recipes, game field notes and the error registry. Read `encyclopedia/ROUTING.md` before choosing a route. `pe-recon`, `aob-gen` and `ghidra-mcp-up` are `local-script` tools copied from `kit/`; `aob-gen` depends on the `capstone` catalog tool. `ghidra-mcp-up` probes the official GhidraMCP JSON health endpoint at `127.0.0.1:8080/health` and the MCP initialize handshake at `127.0.0.1:8081/mcp`, accepting JSON or Streamable HTTP SSE; a server that answers the 2025-11-25 initialize with JSON-RPC -32022 is reported as MCP with its supported revisions (a newer protocol, not a broken bridge). Its protocol probes are covered by offline fixtures, not by a real bridge handshake on Windows; report a live handshake separately and fall back to `analyzeHeadless`. Document limits as dated observations: name the tool, version, mechanism and escape hatch, and update the card when a newer tool removes the limit. Do not write "impossible" or "no way"; see `encyclopedia/CLAIMS.md`. Anti-cheat is a risk tier, not a blanket ban: read `encyclopedia/anticheat-risk.md`, record the current policy date and the account risk, keep online changes cosmetic and reversible, and do not ship competitive-advantage changes.

Consult `docs/coverage.md` for optional tools and missing domains. `Start-IsolatedLab.ps1 -Plan` previews Windows Sandbox settings without writing files. Actual launch requires that Windows feature on a supported Pro/Enterprise/Education edition; Windows Home needs a separate VM. The launcher maps tools/input read-only, disables networking and other host integration, and only shares `sandbox/work/isolated` writable. It never starts a target. Host JDK/.NET/Python/Node prerequisites are not copied, so verify each guest tool before claiming it works there.

Retired ids (`assetstudio`, the archived `dnspy`, `uabe`, `umodel-ue4` and others) are listed in `docs/tools.md`; the installer does not download them and an old artifact is never a silent substitute.

## Companions

- Mod loop, field notes, asset and capture CLIs: https://github.com/rehan-remade/universal-modder
- Agent skills and MCP stack: https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle
- IKEMEN Go project workflow (Claude plugin, not a binary in this kit): https://github.com/nategarelik/ikemen-forge

Use those for the workflow. Use this repo for the tools on disk. The current Starter Bundle already supplies `um` and the shared Universal Modder skill; reuse them. This installer does not register upstream fal MCP/hooks, edit provider configuration or change project trust. Keep credentials out of target work folders and output.

## Safety

Do not commit or publish game files or decompiled output. The kit does not contain game executables. TheoryEngine and the Sleeping Dogs SDK are source. HD2 and R2API are the public mod tools. Whether a mod can be published is the user's call.

Distinguish recovery from reimplementation: native decompilers output approximations, extracted bytecode may not decompile, and absent source/assets/build systems cannot be invented from nothing: recover them from the target or an archive, or reconstruct them and label the reconstruction. Binary analysis does not grant permission to relicense third-party code as open source. Record provenance and license separately from technical findings, and keep target files and private analysis out of releases.

## When a tool fails

Read `sandbox/last-run.json` for the `ok`/`failed` ids of the last run, then `sandbox/log/modkit.log`. Fix the failed id, or re-run with `-Only <id> -DebugLog`. A missing shim means that tool's archive did not contain the expected executable; use `sandbox/installed.json` and the unpacked directory instead of guessing another install on the machine. The newest replaced payload of each tool is kept under `sandbox/backups`, and the newest pre-update manifest as `sandbox/installed.json.pre-<kit-version>.json`; older copies are pruned at the end of each run. Do not publish them. In a source checkout, `python scripts/verify.py` runs every check and ends with a `failures` list (`--quick` while iterating).

## Target project ownership and publication

Before substantive target edits, establish one source project with `WORKSPACE_OWNERSHIP.md`; preserve existing records, source layout and repository. The kit owner and target project are different owners. When available, use workspace-organization/ensure_ownership.py; otherwise create the same explicit record before writing. Do not publish extracted third-party code or assets by assumption.

New work stays local/private until publication is requested. "Put it on GitHub" means public and MIT for original work by default, subject to third-party rights and platform terms; preserve existing licences and explicit choices. Generic publication uses the appropriate destination (normally Nexus Mods for Skyrim). A mod needing no compilation does not get a duplicate GitHub repository by default; add source hosting when requested or needed for development.

Target releases contain runtime product/mod files and required licences; keep changelogs, ownership/progress files, decompilation notes, tests and backups outside deployment ZIPs. Kit AGENTS/CLAUDE and docs are usage instructions, not target payloads.

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``rethis <cmd>` (kit/rethis.py)` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: opt-in MCP bridge `kit/forge_mcp.py`: tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
