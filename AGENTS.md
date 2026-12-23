# Reverse THIS! agent contract

You are in a binary analysis and inspection workbench. Check the installed manifest; catalog entries alone do not prove tools are installed. Do not search the disk.

The `sandbox` directory is not process isolation: tools and targets run with the launching account's permissions. Use a VM or Windows Sandbox when a target needs isolation.

## Start here

One entry command, JSON on stdout (indented at a terminal, compact in a pipe):

- `sandbox/bin/rethis.cmd plan "<what you want to reverse>"`: the analyzers that fit, each with the command to run (its real arguments; fill in `<...>`). Matching is by words: when none match it returns every route to choose from by meaning. An installed tool without a shim (loaders, SDKs) gets `drop-in: <folder>`; only a tool that is not installed gets an `Install-Modkit.ps1 -Only <id>` line.
- `sandbox/bin/rethis.cmd triage <file-or-folder> [--run|--deep]` (same as `re-triage`): reads the bytes, names the format or engine and gives commands with real paths. `--run` adds the quick readers, `--deep` every static analyzer that fits (minutes).
- `sandbox/bin/rethis.cmd doctor`: kit health summary (counts, failures with cause and fix, drift of the kit's own installed scripts by SHA-256); `--full` returns the whole document.
- `sandbox/bin/rethis.cmd unity-export <bundle-or-game-folder> <new-folder> [--project]`: Unity assets as GLB, PNG, audio and JSON (or an editable project) without a GUI.
- `rethis capabilities [command]` lists every command; `rethis tools <words>` searches the catalog; `rethis run <shim> [args]` runs one shim with a bounded wait and keeps output too long for the reply in a file it names. From Git Bash call `sandbox/bin/rethis` (no extension).

The routes are a starting point, not a limit: use any other method, script or tool that answers the question better. When triage does not know a format, add a row to `sandbox/formats.local.json` (same shape as `kit/formats.json`); it survives updates.

Every command accepts `--json`. Exit codes: 0 ok, 1 failed, 2 usage, 3 kit or tool not found. A usage error is one JSON envelope on stdout (`error`, `fix`, `next`), stderr empty. `--version` and `--help` never start anything. Listings stay under 8 KB unless `--full`. Without the shim (an older kit, a bare checkout): `python kit/rethis.py <command>`. Opt-in MCP bridge: `sandbox/bin/forge-mcp.cmd` (`python kit/forge_mcp.py` in a checkout; stdio; `plan`, `triage`, `tools`, `run`, `capabilities`, `doctor`; `--check` self-tests), never started automatically.

## Find the kit

1. Read `%LOCALAPPDATA%\ReverseThis\kit.json` when present. Its validated `kit_root`, `installed_json` and `bin` identify the canonical owner; a different source checkout reuses it.
2. Read that owner's `sandbox/installed.json`. Call the shims it names under `sandbox/bin`.
3. If no owner pointer exists, this source directory is the initial kit root. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-Modkit.ps1` when installation is needed (`-Only <id>` for one tool).
4. Stop if none of those exist and ask for the kit root. Do not scan `Program Files`, Downloads, or a personal tools dump.

Installer flags, updates, rollback, the 12 h release-lookup cache and `maintain.cmd` (dry-run by default): `docs/standalone.md`.

## Run it yourself

The user installs once (`install.cmd`) and then asks. Do not hand the user a command list or ask them to start a server.

- Native decompile: `analyzeHeadless.cmd`; no server is required. Ghidra MCP is optional: run `ghidra-mcp-up.cmd --launch` only when a bridge is configured, otherwise use `analyzeHeadless` (probe details: `docs/binary-analysis.md`).
- GUI tools (Ghidra, x64dbg, ImHex, RenderDoc): launch them yourself when the task needs the GUI.
- If a shim fails, read its log and report the exact error.

| Path | Use |
|---|---|
| `sandbox/bin` | Every CLI. This is the stable path. |
| `sandbox/tools/<id>` | Unpacked files, including loaders you copy into a game |
| `sandbox/work/<target>` | Decomp, dumps, captures, notes (never committed) |
| `sandbox/log/modkit.log` | Installer failures |

## Where to start on a target

1. For a target you have not looked at, `re-triage <target>` first; it never executes the target and keeps output under `sandbox/work/<name>-<hash>/triage`. A tool listed as not installed is a fact to report or fix, not a reason to stop.
2. REA is a good first choice for depth: `rea list-procedures` / `rea function <path> <address>`, or its MCP session (`rea-mcp.cmd`). REA also reads Go and .NET assemblies, IL2CPP metadata, WebAssembly, compiled Python, event logs, shortcuts, SQLite, model weights, NuGet/VSIX, ISO and pcap; `re-triage` names the subcommand. Pass `--json`, and `--detail complete` past its 32 KB budget.
3. Craft Anything (`craft-anything-cli.cmd`, `craft-anything-cli.cmd mcp` for agents) is the quick function inventory and the clean-room study and rebuild tool (`docs/clean-room.md`).

## Which tool

`docs/tools.md` is the full job-to-command table. The routes used most:

| Job | Command |
|---|---|
| Unknown target | `sandbox/bin/re-triage.cmd` |
| Native analysis | `rea.cmd` (agents: `rea-mcp.cmd`), `analyzeHeadless.cmd`, `ghidra.cmd` |
| .NET | `ilspycmd.cmd`, `dnspy.cmd`, `de4dot.cmd` |
| Unity | `cpp2il.cmd` (v23-v39), `il2cppdumper.cmd` (v16-v31), `rethis.cmd unity-export`, loaders under `sandbox/tools` |
| Unreal | `fmodel.cmd`, `fmodel-mcp.cmd --config <json>` (`docs/unreal-mcp.md`), `repak.cmd`, `retoc.cmd` |
| Android / Java | `jadx.cmd`, `apktool.cmd`, `vineflower.cmd` |
| Python, Lua, JavaScript, Flash | `pycdc.cmd`, `unluac.cmd`, `wakaru.cmd`, `ffdec-cli.cmd` |
| Two builds compared | `ghidriff.cmd` |
| PE facts, signatures | `pe-recon.cmd`, `aob-gen.cmd`, `diec.cmd`, `capa.cmd` |
| Live process | `frida.cmd`, `x64dbg.cmd`, `systeminformer.cmd` |
| Website HTTP API | `reverse-api-engineer.cmd` (`docs/web-api.md`) |

Call the shim, not the jar or script: shims bind the runtime the installer recorded. REA needs a kit root without cmd metacharacters (`!`, `(`, `)`, `&`, `%`). The `encyclopedia/` folder is the local knowledge base; `encyclopedia/ROUTING.md` compares modding routes by cost. Document limits as dated observations with the tool, version, mechanism and escape hatch (`encyclopedia/CLAIMS.md`). Anti-cheat is a risk tier, not a blanket ban: read `encyclopedia/anticheat-risk.md`, record the current policy date and the account risk, keep online changes cosmetic and reversible, and do not ship competitive-advantage changes.

## Composition

This repository is the optional binary analysis layer: REA, the analysis catalog, `sandbox/bin` shims, the target workspace and the encyclopedia. Provider setup, shared runtimes, general skills and GitHub routing belong to the [Starter Bundle](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle); Skyrim work belongs to Skyrim Forge. Reuse `UABS_PYTHON`, `UABS_TOOL_ROOTS` and an existing `um`; do not edit another owner's settings. Read `lesson-inbox/` first, take each lesson on its merits (a defect gets a test) and close it with the bundle's `lesson.py done <file> --into <where>`; what you learn about another owner's tool goes to that owner via `lesson.py drop <owner>`. Mod loop and field notes: https://github.com/rehan-remade/universal-modder. Details: `docs/companions.md`.

## Safety

Do not commit or publish game files or decompiled output. Decompiler output is an approximation; label what you reconstructed. Binary analysis does not grant permission to relicense third-party code. Record provenance and license separately from technical findings. Whether a mod can be published is the user's call.

## When a tool fails

Read `sandbox/last-run.json` (`ok`/`failed` ids), then `sandbox/log/modkit.log`. Fix the failed id, or re-run with `-Only <id> -DebugLog`. A missing shim means the archive lacked the expected executable; use `sandbox/installed.json` and the unpacked folder instead of guessing another install. In a source checkout, `python scripts/verify.py` runs every check and ends with a `failures` list (`--quick` while iterating).

## Target project ownership

The kit and the project you analyse for have different owners. Before substantive target edits, find or create that project's `WORKSPACE_OWNERSHIP.md` and keep its layout and repository. Work stays local until the user asks to publish; a target release holds runtime files and required licences only, never decompiled output, notes or backups.

## Releasing this kit

`docs/RELEASE.md` is the one release path, run from a source checkout: bump `VERSION` and `CHANGELOG.md`, full gate, push, CI creates the tag and release, then reinstall the live kit and run the doctor.
