# Tool map

The job-to-command table for a format you already know. For a target you have not identified, `sandbox/bin/re-triage.cmd <file-or-folder>` returns the same routing as JSON, limited to what is installed. A row names where a tool lands when installed; `sandbox/installed.json` says whether it is.

| Job | Command or folder |
|---|---|
| Native decompile | `sandbox/bin/analyzeHeadless.cmd` or `sandbox/bin/ghidra.cmd` |
| .NET decompile | `sandbox/bin/ilspycmd.cmd` |
| .NET decompile, GUI | `sandbox/bin/ilspy.cmd` |
| .NET debug or edit | `sandbox/bin/dnspy.cmd` |
| IL2CPP metadata v16-v31 | `sandbox/bin/il2cppdumper.cmd` |
| IL2CPP metadata v23-v39 (Unity 6) | `sandbox/bin/cpp2il.cmd --game-path <game> --output-as dummydll --output-to <out>` |
| Unity assets to files, no GUI | `sandbox/bin/rethis.cmd unity-export <bundle, .assets or game folder> <new-folder>` (GLB, PNG, audio, JSON; `--project` for an editable Unity project). It drives AssetRipper, whose own `assetripper.cmd` takes no file argument: it is a local web app |
| Unity edit one asset (GUI) | `sandbox/tools/uabea` |
| Unity Mono loader | `sandbox/tools/bepinex5` |
| Unity IL2CPP loader | `sandbox/tools/melonloader` |
| Unity live inspector | the matching folder under `sandbox/tools/unityexplorer-*` |
| Unity asset scripting | `sandbox/tools/unitypy/Scripts/python.exe` with `import UnityPy`; on bundles with a stripped engine version set `UnityPy.config.FALLBACK_UNITY_VERSION` first |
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
| GameMaker `data.win` | `sandbox/bin/utmt-cli.cmd dump <data.win> -c UMT_DUMP_ALL -s -o <out>` (`load <data.win> -s <script.csx> -o <new.win>` patches); GUI `undertalemodtool.cmd` |
| Switch NSP/XCI/NCA/RomFS | `sandbox/bin/nstool.cmd` |
| Switch BNTX/common formats | `sandbox/bin/switch-toolbox.cmd` |
| League `.wad.client` | `sandbox/bin/wadtools.cmd` |
| League BIN/model | `sandbox/bin/ritobin-tools.cmd`, `lol2gltf.cmd` |
| Game audio streams (Wwise `.wem`/`.bnk`, FMOD `.bank`/`.fsb`, Bink audio) | `sandbox/bin/vgmstream.cmd -m <file>` for metadata, `-o out.wav <file>` to decode; a Wwise AKPK `.pck` package is listed with `quickbms.cmd` and the public `wwise_pck_extractor.bms` first (vgmstream exits 1 on the package itself) |
| NeoX NPK/EXPK | `sandbox/bin/neoxtractor.cmd` or `quickbms.cmd` |
| Total War packs | `sandbox/bin/rpfm.cmd` |
| Ren'Py `.rpa` archives | `sandbox/bin/imhex.cmd` for the header; unrpa or rpatool (not in the catalog) extract it |
| NSIS installers, OLE/MSI, ISO, xz, bzip2, zstd | `sandbox/bin/7z.cmd` |
| File type | `sandbox/bin/diec.cmd` |
| Hex | `sandbox/bin/imhex.cmd` |
| Debugger | `sandbox/bin/x64dbg.cmd` |
| PE | `sandbox/bin/pe-bear.cmd` |
| Unpack a UPX target | `sandbox/bin/upx.cmd` |
| Rule scan | `sandbox/bin/yara.cmd`; compile rules with `yarac.cmd` |
| Go symbols | `sandbox/bin/gore-sym.cmd` |
| DLL dependencies | `sandbox/bin/dependencies.cmd` or `dependencies-gui.cmd` |
| Scripted binary analysis | `sandbox/bin/rizin.cmd`, `rz-bin.cmd`, `rz-diff.cmd`, `rz-asm.cmd` |
| Live process, handle and module view | `sandbox/bin/systeminformer.cmd`; its PE viewer is `sandbox/bin/peview.cmd` |
| Obfuscated strings | `sandbox/bin/floss.cmd` |
| Identify an unknown target and route it | `sandbox/bin/re-triage.cmd` |
| Route with one agent command and run a shim | `sandbox/bin/rethis.cmd` |
| The same commands as an opt-in stdio MCP server (`plan`, `capabilities`, `doctor`, `run`) | `sandbox/bin/forge-mcp.cmd` |
| PE fingerprint (JSON) | `sandbox/bin/pe-recon.cmd` |
| AOB signature | `sandbox/bin/aob-gen.cmd` |
| Ghidra MCP status (optional) | `sandbox/bin/ghidra-mcp-up.cmd` |
| Frame capture | `sandbox/bin/renderdoccmd.cmd`; the capture viewer is `sandbox/bin/qrenderdoc.cmd` |
| Hook, new C++ | `sandbox/tools/safetyhook` |
| Hook, C | `sandbox/tools/minhook` |
| Dynamic trace | `sandbox/bin/frida.cmd` |
| Agent-driven static/runtime analysis (REA) | `sandbox/bin/rea.cmd` (`rea doctor`, `rea analyze <file>`). When the caller has not set `GHIDRA_INSTALL_DIR`, the shim uses the kit Ghidra (12.2) with the kit-selected JDK 25, which REA 7.2.0 requires (12.x >= 12.2; a 12.1 tree is refused): doctor healthy, real analysis and MCP verified (2026-12-17). REA refuses to launch Ghidra when its own install path or the Ghidra path contains cmd metacharacters (`!`, `(`, `)`, `&`, `%`), so keep the kit root free of them. For agents, register `sandbox/bin/rea-mcp.cmd` (no arguments): `rea mcp` with the same JDK and Ghidra, native tool families by default; see `docs/binary-analysis.md`. MCP registration is the user's opt-in. |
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
| DDS convert | `sandbox/bin/texconv.cmd` |
| DDS info, cube maps and arrays | `sandbox/bin/texdiag.cmd`, `sandbox/bin/texassemble.cmd` |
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
| Same, for an agent over MCP | `sandbox/bin/craft-anything-cli.cmd mcp` (stdio, protocol 2025-06-18; `tools/list` returns the Essentials plus enabled toolsets — 31 in clean room and 40 with deep mode on this 0.7.0 install; `--all-tools` lists 117 or 334 respectively; `--project`, `--inbox`, `--restricted`, `--deep`, `--clean-room`). Registration is the user's opt-in: `craft-anything-cli setup --client <name>`. |

## Runtime requirements

Ghidra, JADX, Apktool, Kaitai, Vineflower, BSPSource and uber-apk-signer shims set `JAVA_HOME` to the JDK the installer recorded. Use their shims. BSPSource needs Java 24+, Vineflower 17+ and uber-apk-signer 8+. ASAR needs Node 22.12+ and npm; capa and FLOSS need Python 3.10+, LIEF 3.9+, UnityPy 3.8+. capa uses `flare-capa` in a venv, with released `capa-rules` and the signature-bearing `capa-source` archive installed automatically even for `-Only capa`; its shim supplies the rules and signature directories. The source archive excludes the separate malware testfiles submodule. JADX does not guarantee complete decompilation; PyInstaller extraction produces files and bytecode, not automatically readable source. Confirm capa matches against actual code or observed behavior.

ilspycmd uses a stable .NET 10 SDK/runtime, provisioned through winget when missing. Its shim binds the selected runtime without changing the caller's environment. Installing any of `capa`, `capa-rules` or `capa-source` updates the matched group together; Plan and Doctor still show individual entries.

## Retired automatic routes

The installer does not download these ids. Use the replacement or target-specific manual route documented in `docs/currency.md`; do not silently substitute an old artifact.

- `assetstudio`
- `dnspy` (the archived original; `dnspyex` is the one installed)
- `uabe` (original; `uabea` is installed)
- `umodel-ue4`
- `cpp2il-2022-binary` (stable 2022.0.7; `cpp2il` installs the pinned 2022.1.0 preview)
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
