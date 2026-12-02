# Binary Analysis Workbench agent contract

You are in a binary analysis and inspection workbench. Check the installed manifest; catalog entries alone do not prove tools are installed. Do not search the disk.

The `sandbox` directory is not process isolation. Tools and targets inherit the launching account's permissions. Inspect unknown targets in a separate VM or Windows Sandbox when isolation is needed; do not claim this folder provides it.

## Find the kit

1. Read `%LOCALAPPDATA%\ReverseThis\kit.json` when present. Its validated `kit_root`, `installed_json` and `bin` identify the canonical owner; a different source checkout reuses it.
2. Read that owner's `sandbox/installed.json`. Call the shims it names under `sandbox/bin`.
3. If no owner pointer exists, this source directory is the initial kit root. Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\Install-Modkit.ps1` when installation is needed.
4. Tests use an explicit `-InstallRoot` and isolated state. That override never rewrites the shared pointer. An invalid owner receipt for another existing folder is a repair issue, not permission to create a duplicate kit. A pointer whose kit folder no longer exists (or that names this checkout after its `sandbox` was removed) is not an owner: the installer installs here and backs the old pointer up.
5. Stop if none of those exist. Ask for the kit root. Do not scan `Program Files`, Downloads, or a personal tools dump.

`Install-Modkit.ps1 -Plan` prints the catalog without network or writes. Normal runs update old owned release/pip/npm/NuGet tools while preserving pins, newer valid versions and rollback backups. `-NoUpdate` retains installed versions; missing selections can install. `-Doctor`/`-Offline` check receipts/files without network, setup or writes, not runtime behavior. Add `-DebugLog` for detailed diagnostics. The workbench provisions its own missing shared prerequisites; the bundle is optional. Read `docs/standalone.md` before changing ownership or using external tool receipts, and `docs/companions.md` for task routing and snapshot provenance.

`maintain.cmd` is dry-run by default. `maintain.cmd -Apply` removes only explicitly owned disposable files (temp, old rollback copies, and source caches), repairs the owner pointer and `sandbox/installed.json` independently after a directory move, and refuses linked or unknown paths. `-UpdateTools` refreshes the catalog and runs Doctor; `-Test` verifies only the packaged catalog/version contract, or catalog/encyclopedia in a source checkout; it is not the full integration suite. `Register-Maintenance.ps1` is the explicit opt-in for a weekly user task; it refuses tasks without the Reverse THIS! owner marker and honors `-WhatIf` for run, remove and registration.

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

## REA first, Craft Anything for speed and rebuilds

For a native binary (PE, ELF, Mach-O, IL2CPP `GameAssembly`) the default is a fast first look, then REA:

1. `re-triage --run` includes Craft Anything's built-in engine (`craft-anything-cli --deep native-functions-list`): every function with size, blocks and thunks in about a second, read-only, no project written.
2. REA is the default for depth: `rea list-procedures` / `rea function <path> <address>` on the CLI, or its MCP session in an agent (open the binary once, then decompile, callers, xrefs and call paths). It finds more function bodies, returns typed dossiers and, once its session is warm, decompiles a function in about 0.2 s.
3. Craft Anything stays the tool for clean-room study and an agent rebuild of a site, app or game (`docs/clean-room.md`), and for a quick inventory when Ghidra is not wanted.

Measured on 2026-12-01 against copies of `notepad.exe` and `curl.exe` (`VALIDATION.md`). Both tools decompile through the same kit Ghidra 12.2, so the pseudo-C is effectively identical; they run side by side without conflict. Re-measure when either upstream changes its engine.

## Which tool

| Job | Command or folder |
|---|---|
| Native decompile | `sandbox/bin/analyzeHeadless.cmd` or `sandbox/bin/ghidra.cmd` |
| .NET decompile | `sandbox/bin/ilspycmd.cmd` |
| .NET debug or edit | `sandbox/bin/dnspy.cmd` |
| IL2CPP metadata | `sandbox/bin/il2cppdumper.cmd` |
| Unity extract | `sandbox/bin/assetripper.cmd` and `sandbox/tools/uabea` |
| Unity Mono loader | `sandbox/tools/bepinex5` |
| Unity IL2CPP loader | `sandbox/tools/melonloader` |
| Unity live inspector | the matching folder under `sandbox/tools/unityexplorer-*` |
| Unity asset scripting | `sandbox/tools/unitypy/Scripts/python.exe` with `import UnityPy` |
| Unreal browse | `sandbox/bin/fmodel.cmd` |
| Unreal browse/export for an agent (MCP) | `sandbox/bin/fmodel-mcp.cmd --config <json>`; see `docs/unreal-mcp.md` |
| Unreal pak | `sandbox/bin/repak.cmd` |
| Unreal IoStore | `sandbox/bin/retoc.cmd` |
| Unreal assets | `sandbox/bin/uassetgui.cmd` |
| Unreal Lua / dumper | `sandbox/tools/ue4ss` |
| Source model compile/decompile | `sandbox/bin/crowbar.cmd` |
| Source BSP decompile | `sandbox/bin/bspsrc.cmd` |
| Source 2 assets | `sandbox/bin/source2viewer.cmd` or `sandbox/bin/source2viewer-cli.cmd` |
| REDengine edit | `sandbox/bin/wolvenkit.cmd`; scripted work with `wolvenkit-cli.cmd` |
| FromSoftware mod loading | `sandbox/bin/modengine2.cmd` |
| FromSoftware params/maps | `sandbox/bin/smithbox.cmd` |
| GameMaker `data.win` | `sandbox/bin/undertalemodtool.cmd` or `utmt-cli.cmd` |
| Switch NSP/XCI/NCA/RomFS | `sandbox/bin/nstool.cmd` |
| Switch BNTX/common formats | `sandbox/bin/switch-toolbox.cmd` |
| League `.wad.client` | `sandbox/bin/wadtools.cmd` |
| League BIN/model | `sandbox/bin/ritobin-tools.cmd`, `lol2gltf.cmd` |
| Game audio streams | `sandbox/bin/vgmstream.cmd` |
| NeoX NPK/EXPK | `sandbox/bin/neoxtractor.cmd` or `quickbms.cmd` |
| Total War packs | `sandbox/bin/rpfm.cmd` |
| File type | `sandbox/bin/diec.cmd` |
| Hex | `sandbox/bin/imhex.cmd` |
| Debugger | `sandbox/bin/x64dbg.cmd` |
| PE | `sandbox/bin/pe-bear.cmd` |
| Unpack a UPX target | `sandbox/bin/upx.cmd` |
| Rule scan | `sandbox/bin/yara.cmd`; compile rules with `yarac.cmd` |
| Go symbols | `sandbox/bin/gore-sym.cmd` |
| DLL dependencies | `sandbox/bin/dependencies.cmd` or `dependencies-gui.cmd` |
| Scripted binary analysis | `sandbox/bin/rizin.cmd`, `rz-bin.cmd`, `rz-diff.cmd`, `rz-asm.cmd` |
| Live process, handle and module view | `sandbox/bin/systeminformer.cmd` |
| Obfuscated strings | `sandbox/bin/floss.cmd` |
| Identify an unknown target and route it | `sandbox/bin/re-triage.cmd` |
| PE fingerprint (JSON) | `sandbox/bin/pe-recon.cmd` |
| AOB signature | `sandbox/bin/aob-gen.cmd` |
| Ghidra MCP status (optional) | `sandbox/bin/ghidra-mcp-up.cmd` |
| Frame capture | `sandbox/bin/renderdoccmd.cmd` |
| Hook, new C++ | `sandbox/tools/safetyhook` |
| Hook, C | `sandbox/tools/minhook` |
| Dynamic trace | `sandbox/bin/frida.cmd` |
| Agent-driven static/runtime analysis (REA) | `sandbox/bin/rea.cmd` (`rea doctor`, `rea analyze <file>`). When the caller has not set `GHIDRA_INSTALL_DIR`, the shim uses the kit Ghidra (12.2) with the kit-selected JDK 25, which REA 7.0.0 accepts: doctor healthy, real analysis and MCP verified (2026-12-01). REA's own tested build is 12.1.4; REA refuses to launch Ghidra when its own install path or the Ghidra path contains cmd metacharacters (`!`, `(`, `)`, `&`, `%`), so keep the kit root free of them; drop an official 12.1.4 into `sandbox/tools/ghidra-12.1.4` and the shim prefers it. For agents, register `sandbox/bin/rea-mcp.cmd` (no arguments): `rea mcp` with the same JDK and Ghidra, native tool families by default; see `docs/reverse-engineering.md`. MCP registration is the user's opt-in. |
| Website HTTP API reconstruction | `sandbox/bin/reverse-api-engineer.cmd` (`list`, `show`, `agent --dry-run`, `agent --json-stream`, `engineer`, `run`). Optional catalog-pinned tool; read `docs/web-api.md`, then the vendored upstream skill `skills/reverse-api-engineer/SKILL.md`. Use only when no official API/SDK covers the task; run from an ignored work directory. |
| Android / Java decompile | `sandbox/bin/jadx.cmd` or `sandbox/bin/jadx-gui.cmd` |
| JVM decompile, second opinion | `sandbox/bin/vineflower.cmd` |
| APK signing | `sandbox/bin/uber-apk-signer.cmd` |
| Executable capability triage | `sandbox/bin/capa.cmd` (Python package, rules in `sandbox/tools/capa-rules`, signatures in `sandbox/tools/capa-source/sigs`) |
| Binary format parser generation | `sandbox/bin/kaitai-struct-compiler.cmd` |
| PyInstaller extraction | `sandbox/bin/pyinstxtractor-ng.cmd` |
| APK resource/smali decode and rebuild | `sandbox/bin/apktool.cmd` |
| Electron ASAR archives | `sandbox/bin/asar.cmd` |
| WebAssembly modules and components | `sandbox/bin/wasm-tools.cmd` |
| Programmatic binary parsing/patching | `sandbox/tools/lief/Scripts/python.exe` with `import lief` |
| DDS | `sandbox/bin/texconv.cmd` |
| Frostbite edit | `sandbox/bin/frosty-editor.cmd` |
| Frostbite apply | `sandbox/bin/frosty-modmanager.cmd` |
| Godot editor | `sandbox/bin/godot.cmd` |
| Godot PCK recover | `sandbox/bin/gdre.cmd` |
| Fighting-game engine | `sandbox/bin/ikemen-go.cmd` and `sandbox/bin/openbor.cmd` |
| Sprite and move toolset | `sandbox/bin/fighter-factory.cmd` (x64 `ffs.exe`) |
| Pixel art | `sandbox/bin/pixelorama.cmd` |
| Level editor | `sandbox/bin/ldtk.cmd` |
| Archives | `sandbox/bin/7z.cmd` |
| Helldivers 2 runtime | `sandbox/tools/hd2-runtime`, `hd2-runtime-sdk`, `hd2-runtime-examples`, `hd2-runtime-template` |
| Helldivers 2 builder | `sandbox/bin/hd2-modbuilder.cmd` |
| Helldivers 2 community SDK | `sandbox/tools/hd2-sdk-community` |
| Helldivers 2 loader | `sandbox/tools/bingus-shared-loader` |
| Risk of Rain 2 API | `sandbox/tools/r2api` |
| Sleeping Dogs engine source | `sandbox/tools/theoryengine` |
| Sleeping Dogs SDK | `sandbox/tools/sleeping-dogs-sdk` and `sandbox/tools/sleeping-dogs-sdk-playground` |
| Clean-room app recon / rebuild / parity diff (web and mobile app behavior, not binaries) | `sandbox/tools/replica-skill/replica-*` skills; load with `Copy-Item -Recurse sandbox\tools\replica-skill\replica-* $HOME\.claude\skills\`. Behavior only: do not copy the target's code, assets or copy. |
| Study a site, app or game and rebuild it with an agent | `sandbox/bin/craft-anything.cmd` (GUI) or `sandbox/bin/craft-anything-cli.cmd` (`rebuild`, `triage`, `report`, `chat`, `doctor`, `capabilities`). Clean room by default; `--deep` reads the target's files. Evidence, unknowns and the journal live in a project folder; keep it under `sandbox/work`. Read `docs/clean-room.md`. |
| Same, for an agent over MCP | `sandbox/bin/craft-anything-cli.cmd mcp` (stdio, protocol 2025-06-18; `tools/list` returns the Essentials plus enabled toolsets — 30 by default on 0.6.1, 108 with `--all-tools`; `--project`, `--inbox`, `--restricted`, `--deep`, `--clean-room`). Registration is the user's opt-in: `craft-anything-cli setup --client <name>`. |

Ghidra, JADX, Apktool, Kaitai, Vineflower, BSPSource and uber-apk-signer shims set `JAVA_HOME` to the JDK the installer recorded. Use their shims. BSPSource needs Java 24+, Vineflower 17+ and uber-apk-signer 8+. ASAR needs Node 22.12+ and npm; capa and FLOSS need Python 3.10+, LIEF 3.9+, UnityPy 3.8+. capa uses `flare-capa` in a venv, with released `capa-rules` and the signature-bearing `capa-source` archive installed automatically even for `-Only capa`; its shim supplies the rules and signature directories. The source archive excludes the separate malware testfiles submodule. JADX does not guarantee complete decompilation; PyInstaller extraction produces files and bytecode, not automatically readable source. Confirm capa matches against actual code or observed behavior.

The `encyclopedia/` directory at the kit root is the local knowledge base; read it from disk first (Context7 has not indexed `/senjuwoo/reverse-this` as of 2026-11-03, so a Context7 lookup is optional and one probe at most). It holds engine cards, the 6-tier route ladder, IPC/shader blueprints, Ghidra/Frida/AOB recipes, game field notes and the error registry. Read `encyclopedia/ROUTING.md` before choosing a route. `pe-recon`, `aob-gen` and `ghidra-mcp-up` are `local-script` tools copied from `kit/`; `aob-gen` depends on the `capstone` catalog tool. `ghidra-mcp-up` probes the official GhidraMCP JSON health endpoint at `127.0.0.1:8080/health` and the MCP initialize handshake at `127.0.0.1:8081/mcp`, accepting JSON or Streamable HTTP SSE. Its protocol probes are covered by offline fixtures, not by a real bridge handshake on Windows; report a live handshake separately and fall back to `analyzeHeadless`. Document limits as dated observations: name the tool, version, mechanism and escape hatch, and update the card when a newer tool removes the limit. Do not write "impossible" or "no way"; see `encyclopedia/CLAIMS.md`. Anti-cheat is a risk tier, not a blanket ban: read `encyclopedia/anticheat-risk.md`, record the current policy date and the account risk, keep online changes cosmetic and reversible, and do not ship competitive-advantage changes.

Consult `docs/coverage.md` for optional tools and missing domains. `Start-IsolatedLab.ps1 -Plan` previews Windows Sandbox settings without writing files. Actual launch requires that Windows feature on a supported Pro/Enterprise/Education edition; Windows Home needs a separate VM. The launcher maps tools/input read-only, disables networking and other host integration, and only shares `sandbox/work/isolated` writable. It never starts a target. Host JDK/.NET/Python/Node prerequisites are not copied, so verify each guest tool before claiming it works there.

ilspycmd uses a stable .NET 10 SDK/runtime, provisioned through winget when missing. Its shim binds the selected runtime without changing the caller's environment. Installing any of `capa`, `capa-rules` or `capa-source` updates the matched group together; Plan and Doctor still show individual entries.

## Retired automatic routes

The installer does not download these ids. Use the replacement or target-specific manual route documented in `docs/currency.md`; do not silently substitute an old artifact.

- `assetstudio`
- `dnspy` (the archived original; `dnspyex` is the one installed)
- `uabe` (original; `uabea` is installed)
- `umodel-ue4`
- `cpp2il-2022-binary`
- `ue4ss-stable`
- `bepinex6-pre2`
- `cheat-engine-download`
- `reclass-rar`
- `3dmigoto-tag`
- `sinai-unityexplorer`
- `frosty-rewrite` (no published binary; `frosty-editor` and `frosty-modmanager` are installed)
- `ldtk-installer`
- `openbor-rar`
- `fighter-factory-installer`

## Companions

- Mod loop, field notes, asset and capture CLIs: https://github.com/rehan-remade/universal-modder
- Agent skills and MCP stack: https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle
- IKEMEN Go project workflow (Claude plugin, not a binary in this kit): https://github.com/nategarelik/ikemen-forge

Use those for the workflow. Use this repo for the tools on disk. The current Starter Bundle already supplies `um` and the shared Universal Modder skill; reuse them. This installer does not register upstream fal MCP/hooks, edit provider configuration or change project trust. Keep credentials out of target work folders and output.

## Safety

Do not commit or publish game files or decompiled output. The kit does not contain game executables. TheoryEngine and the Sleeping Dogs SDK are source. HD2 and R2API are the public mod tools. Whether a mod can be published is the user's call.

Distinguish recovery from reimplementation: native decompilers output approximations, extracted bytecode may not decompile, and absent source/assets/build systems cannot be invented from nothing: recover them from the target or an archive, or reconstruct them and label the reconstruction. Binary analysis does not grant permission to relicense third-party code as open source. Record provenance and license separately from technical findings, and keep target files and private analysis out of releases.

## When a tool fails

Read `sandbox/last-run.json` for the `ok`/`failed` ids of the last run, then `sandbox/log/modkit.log`. Fix the failed id, or re-run with `-Only <id> -DebugLog`. A missing shim means that tool's archive did not contain the expected executable; use `sandbox/installed.json` and the unpacked directory instead of guessing another install on the machine. Replaced payloads are retained under `sandbox/backups`; the pre-update manifest is `sandbox/installed.json.pre-<kit-version>.json`. Keep those until the new target workflow works, and do not publish them.

## Target project ownership and publication

Before substantive target edits, establish one source project with `WORKSPACE_OWNERSHIP.md`; preserve existing records, source layout and repository. The kit owner and target project are different owners. When available, use workspace-organization/ensure_ownership.py; otherwise create the same explicit record before writing. Do not publish extracted third-party code or assets by assumption.

New work stays local/private until publication is requested. "Put it on GitHub" means public and MIT for original work by default, subject to third-party rights and platform terms; preserve existing licences and explicit choices. Generic publication uses the appropriate destination (normally Nexus Mods for Skyrim). A mod needing no compilation does not get a duplicate GitHub repository by default; add source hosting when requested or needed for development.

Target releases contain runtime product/mod files and required licences; keep changelogs, ownership/progress files, decompilation notes, tests and backups outside deployment ZIPs. Kit AGENTS/CLAUDE and docs are usage instructions, not target payloads.
