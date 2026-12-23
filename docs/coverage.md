# Coverage and remaining routes

Reverse THIS! supplies local analysis tools. [Universal Modder](https://github.com/rehan-remade/universal-modder) supplies the game workflow and field notes. [Ultimate AI Starter Bundle](https://github.com/SenjuWoo/Ultimate-AI-Starter-Bundle) supplies provider setup, skills and scoped MCPs, and already includes `um` and the shared Universal Modder skill. Reuse those instead of registering duplicate plugins or fal servers. This installer does not edit provider configuration or trust.

The catalog is an install plan; `sandbox/installed.json` records what a run installed. A successful install proves neither target compatibility nor a working modification. Verify the chosen command and then one small target change.

## Included routes

| Target or job | Included tools | Limit to verify |
|---|---|---|
| Native PE, ELF and other supported executable formats | Ghidra, Detect It Easy, ImHex, PE-bear, capa | Analyzed C is an approximation; symbols, types and build details may be absent. Confirm capability-rule matches. |
| Windows debugging and instrumentation | x64dbg, Frida, MinHook, SafetyHook | Architecture and target version matter; hooks require target-specific evidence. |
| .NET and Unity Mono | ILSpy, ilspycmd, dnSpyEx, de4dotEx, BepInEx 5 | ilspycmd needs a .NET 10 SDK, which the installer provisions when absent. de4dotEx undoes the obfuscators it knows; other obfuscation, runtime changes and missing dependencies can prevent a rebuild. |
| Unity IL2CPP and assets | Il2CppDumper (metadata v16-v31), Cpp2IL preview (v23-v39, Unity 6), AssetRipper, UABEA, MelonLoader, UnityExplorer variants | Metadata does not recover native method bodies. Choose plugins for the actual loader/runtime. |
| Android DEX/APK, Java bytecode | JADX CLI and GUI; Apktool | Source reconstruction is incomplete in some cases. Apktool decodes/rebuilds resources and smali; signing and device tooling are separate. |
| Python: PyInstaller packages and `.pyc` files | pyinstxtractor-ng, pycdc and pycdas, REA | pyinstxtractor-ng unpacks; pycdc writes source. Observed 2026-12 on the shipped build: functions can come out incomplete from Python 3.12, and 3.14 files are refused. REA's reader and `dis` from the same Python cover those. Nuitka output is native code. |
| Electron archives and bundled JavaScript | Electron ASAR (`asar`), wakaru | `asar` lists, extracts and repacks; wakaru splits a webpack or esbuild bundle into modules and undoes minifier syntax. Original names are gone unless a source map exists. |
| Compiled Lua | unluac | Lua 5.0-5.5, LuaJIT 2.1 and Luau. LuaJIT 2.0 files were refused in testing (2026-12); games with custom opcodes need a mapping. |
| Flash and Scaleform UI | FFDec (`ffdec-cli`, `ffdec`) | Exports scripts, shapes and images from SWF and GFX, and writes changed scripts back. |
| RE Engine (Capcom) paks | ree-pak | Lists, extracts and repacks. Needs the game's path list to give files their names. |
| WebAssembly | wasm-tools | Inspect, validate, assemble and disassemble modules/components; this does not recreate original source or build tooling. |
| Programmable PE/ELF/Mach-O parsing and patching | LIEF Python library | Use the isolated `sandbox/tools/lief/Scripts/python.exe`; this library has no CLI shim. Verify modified files before running them. |
| Undocumented binary formats | ImHex, Kaitai Struct compiler | Write and validate a format specification; generated parsers need a language runtime. Kaitai is not an automatic format detector. |
| Generic archives | 7-Zip | Proprietary packing and custom compression can require a format-specific tool. |
| Nintendo Switch NSP/XCI/NCA/RomFS | nstool | Lists and extracts containers; a matching keyset/ticket is required. Verify the title ID and build before extracting. |
| Switch textures and common formats | Switch Toolbox | BNTX and many common Switch formats; TRMDL viewing is incomplete for Scarlet/Violet (upstream issue #658). Use the Blender importer for Pokémon models. |
| League of Legends WAD archives | wadtools | Lists and extracts `.wad.client` chunks; path recovery scans `.bin` files and may update its hash-table cache. Read-only extraction does not install a client mod. |
| League model/data conversion | ritobin-tools, lol2gltf, vgmstream | BIN→JSON, SKN/SKL/ANM→glTF, and WEM→WAV. Texture and Wwise bank extraction remain manual where licences are undeclared. |
| NeoX engine NPK/NXPK archives | neoxtractor, QuickBMS | NeoXtractor is the GUI route; QuickBMS is the scriptable route with a game-specific BMS script. Some titles still need an XOR key/config. |
| Unreal, Godot, Frostbite | FModel, FModel MCP (headless, for agents), repak, retoc, UAssetGUI, UE4SS; GDRE and Godot; Frosty tools | Check engine/game versions. A source archive or loader is not a supported executable for every game. |
| Graphics and textures | RenderDoc, DirectXTex | API/driver support and capture compatibility vary; this is not every vendor's profiling suite. |
| Binary comparison | ghidriff, Ghidra Version Tracking, ImHex, `rz-diff` | ghidriff compares two builds function by function over the kit Ghidra and writes Markdown and JSON; expect minutes for a few MB. Compare the same architecture and record hashes. |
| Packed executables | UPX | Only UPX-packed files unpack cleanly; other packers need their own unpacker. |
| Stripped Go binaries | REA `inspect-go-binary`, redress, GoReSym | GoReSym is archived and fails on binaries from current Go toolchains. |
| Rule-based scanning | YARA-X (`yr`); YARA (`yara`, `yarac`) for older rules | Rules are yours to write; a match is a lead, not proof of behavior. |
| Import and dependency view | Dependencies (CLI and GUI) | Resolution can differ from what the loader does at runtime. |
| Live process, handle and module inspection | System Informer | Needs the same privilege as the target; kernel protections can block it. |
| Obfuscated or runtime strings | FLOSS | Recovered strings can be decoys; emulation may not reach every code path. |
| Scripted native analysis | Rizin (`rizin`, `rz-bin`, `rz-diff`, `rz-asm`) | Command syntax differs from radare2; check the installed version's help. |
| First look at an unknown file or game folder | `re-triage` | Identifies from signatures, engine markers and folder contents; an unrecognised target is reported as unknown with what was found, not guessed. `--run` adds the quick readers, `--deep` every static analyzer that fits. Formats and engines live in `kit/formats.json`; rows in `sandbox/formats.local.json` add or override them without a release. |
| A format with no dedicated tool (event log, shortcut, SQLite, model weights, NuGet/VSIX, pcap, Go or .NET assembly, IL2CPP metadata, WebAssembly, compiled Python) | REA's bounded readers | `inspect-evtx-archive`, `inspect-windows-shortcut`, `inspect-sqlite-database`, `inspect-model-artifact`, `inspect-nuget-nupkg`, `inspect-vsix-package`, `inspect-pcap-capture`, `inspect-go-binary`, `inventory-managed-features`, `inspect-il2cpp-metadata`, `inspect-wasm-artifact`, `inspect-python-pyc`. Each is a single read-only pass with `--json`; a result over the 32 KB agent budget is returned as a retained summary, and `--detail complete` or `--evidence_output <file>` keeps the whole record. |
| PE fingerprint and proxy planning | `pe-recon` | JSON only; confirm the runtime import set before choosing a proxy DLL. Reports delay-loaded imports, exports, the PDB path and symbol-server key, TLS callbacks and mitigation flags; graphics DLL names found only as strings are listed apart from real imports. Protection markers count only as their own word, so they are leads, not proof. |
| AOB signature generation | `aob-gen` | Validate uniqueness in two builds; a signature is not a patch. |
| Ghidra MCP operation | `ghidra-mcp-up` and the Ghidra recipe | 8080 is the Ghidra plugin, 8081 is the MCP bridge; neither is a decompiler by itself. The probe speaks the initialize handshake (MCP 2025-11-25); a server that only speaks a newer revision answers -32022 and is reported as MCP with its supported revisions, not as broken. |
| JVM decompilation, second opinion | Vineflower | Compare with JADX output; neither restores the original source. |
| APK signing | uber-apk-signer | You supply the key; a debug key is not a release identity. |
| Scripted Unity asset work | UnityPy | Type trees are Unity-version specific; this is a library, not a GUI. Bundles with a stripped engine version (`0.0.0`) need `UnityPy.config.FALLBACK_UNITY_VERSION` set to the game's version. |
| Source models and maps | Crowbar, BSPSource | Format and game support vary; materials and mounts are separate. |
| Source 2 assets | Source 2 Viewer (GUI and CLI) | Supports current VPK/resource versions; not every resource type exports. |
| REDengine archives and assets | WolvenKit (GUI and CLI) | Game-version support and archive format changes matter. |
| FromSoftware mods | me3, Smithbox, Mod Engine 2 (archived upstream) | Per-game offsets and regulation versions; online/anti-cheat use needs the current policy check in `encyclopedia/anticheat-risk.md`. |
| GameMaker games | UndertaleModTool (GUI and CLI) | `data.win` version support varies; not every runner build is covered. |
| Total War packs | RPFM | Schemas are per game; verify the pack version before writing. |
| App behavior recon and clean-room rebuild | replica-skill (`replica-recon`, `-diff`, `-test`, others) | MIT Claude skills with stdlib Python helpers. They work from public pages, screenshots and your own account; they do not analyze binaries. The installer resolves the current default branch to a full immutable commit, records that archive identity and its SHA-256, and reuses the recorded version with `-NoUpdate`; review the selected source before use. Rebuilding features is not a licence to copy code, assets or branding. |
| App or game study, evidence journal and rebuild | `craft-anything` (catalog, optional) | Apache-2.0/MIT portable GUI and CLI with a stdio MCP server. Studies a website, app or game and has an enabled agent CLI rebuild it in a new project folder; clean room by default, deep mode reads the target's files. The build is portable, so its settings and engine store live in `sandbox\tools\craft-anything\CraftAnythingData`; the installer carries that folder forward across a version bump (the catalog names it as the tool's `portable_data`). Projects stay outside the kit. No agent registration at install time. Read `docs/clean-room.md`. |
| Website HTTP API reconstruction | `reverse-api-engineer` (catalog-pinned) | Optional MIT tool in a private venv. Discovers a site's private HTTP API and generates a client; use only when no official API/SDK exists. A browser/provider and model authentication are task-time requirements, not installation side effects. Prefer a reusable HAR; `chrome-mcp` runs have no reusable HAR. Read `docs/web-api.md` for commands, output privacy and limits. |

The game-specific SDKs, fighting-game tools and art editors remain in the catalog. They do not extend generic app binary analysis. Bethesda and Skyrim tooling is owned by [Skyrim Forge](https://github.com/SenjuWoo/SkyrimForge); this kit does not duplicate xEdit, LOOT or the Creation Kit.

## Runtimes, records and logs

Runtime requirements are in [tools.md](tools.md#runtime-requirements), and why one build was chosen over another is in [currency.md](currency.md). Each tool keeps its own licence, found in its repository (`repo` in `catalog/tools.json`) and usually in its unpacked folder.

`Install-Modkit.ps1 -Doctor` checks records and required files. It does not import every library or prove target compatibility. Host runtimes do not become available in a Windows Sandbox guest by themselves.

Installer diagnostics are in `sandbox/log/modkit.log`; `-DebugLog` enables detailed package/archive output. Updates keep the newest previous payload of each tool in `sandbox/backups` and the newest pre-update manifest; older copies are pruned at the end of each run. The log rolls over to `modkit.log.1` past 2 MB.

## Optional routes, not installed by this kit

These are primary upstream entry points. Resolve current versions and prerequisites before use. Put portable files under `sandbox/manual/<name>` or use a project-local environment. Do not assume a shim exists.

| Gap | Upstream route | Setup and scope |
|---|---|---|
| Android signing and device debugging | [Android SDK Build Tools](https://developer.android.com/tools/releases/build-tools), [SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools) | `uber-apk-signer` covers signing and zipalignment. The separate SDK is still needed for `adb`, device work and Google's own `apksigner`; licenses apply. |
| Source 2 tools not covered by the viewer | [Source 2 SDK / ValveResourceFormat source](https://github.com/ValveResourceFormat/ValveResourceFormat) | Build from source when a resource type or game version is newer than the released binaries. |
| RE Engine mods | [REFramework](https://github.com/praydog/REFramework) | MIT; releases are one ZIP per game (RE2, RE3, RE4, RE7, RE8, DD2, MH Wilds, SF6 and others). Pick the game's asset; a single pattern cannot select all of them. |
| GTA V modding | [CodeWalker](https://github.com/dexyfex/CodeWalker) | The repository publishes no GitHub release. Use the author's published build; verify its provenance. |
| Modern Unity asset/bundle editing | [UABEANext](https://github.com/nesrak1/UABEANext) | MIT; active UABEA fork with dock support. It has no stable GitHub release; use the nightly build linked from its README or build from source. Keep the installed UABEA build for stable edits. |
| Pokémon Switch model conversion | [Pokémon Switch Model Importer/Exporter for Blender](https://github.com/ChicoEevee/Pokemon-Switch-Model-Importer-Blender) | Imports TRMDL/TRMSH/TRMBF and animations in Blender 4.x/5.x; no release binary. Z-A models were not working per its README on 2026-11-01. Verify one model before converting a roster. |
| Pokémon Sword/Shield data editing | [pkNX](https://github.com/kwsch/pkNX) | GPL-3.0; Sword/Shield editing, Scarlet/Violet and Z-A dump-only in the current README. No GitHub release asset; build from source. |
| Legacy Switch archive/text editing | [Kuriimu2](https://github.com/FanTranslatorsInternational/Kuriimu2) | GPL-3.0; last release 1.2.1 (2021) requires .NET Core 3.1. Use only when its archive plugins match the target; not the default route. |
| League client mods and skins | [LTK Manager](https://github.com/LeagueToolkit/ltk-manager) | GPL-3.0; the official LeagueToolkit mod manager/IDE, not a portable extractor. It installs a client-side mod setup; this kit does not auto-install it. Authorised cosmetic use only; Vanguard and Riot's terms still apply. |
| Naruto Storm CPK/XFBIN editing | [CriPakTools](https://github.com/esperknight/CriPakTools), [NSC-Toolbox](https://github.com/TheLeonX/NSC-Toolbox) | CPK list/extract/replace and Storm-specific XFBIN editing. No declared licences and no permissive packaged release for the CPK tool, so both are manual-only; back up archives and test one change. |
| Once Human-specific extraction | [Rime](https://dtzxporter.com/tools/rime) | Dedicated closed-source Once Human asset extractor hosted outside GitHub. Manual-only; use the official download and verify it. |
| League texture/Wwise helpers | [ltk-tex-utils](https://github.com/LeagueToolkit/ltk-tex-utils), [BnkExtractor](https://github.com/AssetRipper/BnkExtractor) | TEX→PNG and WEM/BNK/PCK extraction. ltk-tex-utils has no declared licence and BnkExtractor has no packaged release, so both are manual routes. |
| CyberConnect2 XFBIN parsing | [xfbin_lib / xfbin_parser](https://github.com/mosamadeeb/xfbin_lib) | Archived v1.2.2 parser; no declared licence. Manual-only; use the local `xfbin_lib` or a build you are licensed to run. |
| Unreal asset extraction beyond the installed tools | [CUE4Parse](https://github.com/FabianFG/CUE4Parse) | Source library used by the Ultron workspace; not a portable installer. Keep the target's mappings file and build it per project. |
| Xbox 360 XEX/PPC static recompilation | [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) | BSD-3-Clause-style; a per-game SDK, not a push-button converter. The v0.10.0 Windows ZIP is 44.7 MB, but its official `rexruntime.dll` is a known Defender heuristic false positive (28/71 engines, upstream issue #485, 2026-10-07), so this kit does not auto-install it. Rebuild from the v0.10.0 tag or use the reported-clean nightly after checking hashes; it needs VS 2022 C++/Clang 20, CMake 3.25+ and Ninja, and unresolved functions and kernel imports need manual work. Own game files only. |
| Rizin GUI | [Cutter](https://github.com/rizinorg/cutter) | GPL-3.0; the `Cutter-v*-Windows-x86_64.zip` GUI over the installed `rizin` CLI. Optional when Ghidra already covers GUI analysis. |
| Second native analyzer | [RetDec](https://github.com/avast/retdec) | MIT; last release v5.0 (2023) ships a Windows 7z. Ghidra and Rizin are the maintained defaults; use RetDec only for a target where its output helps. |
| JVM bytecode editing | [Recaf](https://github.com/Col-E/Recaf/releases/tag/4.0.0-alpha) | MIT; 4.x is explicitly a preview despite GitHub marking its tag as a normal release. Windows artifact `recaf-4x-alpha-win-86-x64.jar`, Java 22+. Do not relabel it stable. |
| File, registry and process activity | [Microsoft Process Monitor](https://learn.microsoft.com/en-us/sysinternals/downloads/procmon) | Separate Sysinternals license and first-run acceptance; monitoring can require elevation and a driver. Current 4.11 requires Windows 11; it is not part of this kit's Windows 10 baseline. |
| Windows dumps and system debugging | [WinDbg](https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/) | Microsoft-managed installation and symbol setup; not a portable payload here. Preserve private dumps and symbol caches outside source. |
| HTTP(S)/WebSocket behavior | [mitmproxy](https://github.com/mitmproxy/mitmproxy), [Wireshark](https://www.wireshark.org/download.html) | Separate installation/runtime requirements. HTTPS interception needs an explicit target-specific certificate setup; packet capture may need Npcap. Do not silently install certificates, drivers or modify system proxy settings. |
| Older Unreal and target-specific UE4 resource extraction | [UE Viewer / UModel](https://www.gildor.org/en/projects/umodel) | Supports older Unreal engines and many UE4 games; check its compatibility table for the target. The official page says its license is not determined, so it is a manual route rather than a redistributed kit payload. |
| Actual isolation | [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/), a separate VM | `Start-IsolatedLab.ps1 -Plan` previews this kit's configuration. Launch requires the Windows feature on a supported Pro/Enterprise/Education edition; Windows Home needs a separate VM. Tools and optional input are read-only, only `sandbox/work/isolated` is shared writable, and networking/clipboard are disabled. No target starts at logon. Host runtimes are not copied; use a prepared VM when the route needs them. |

UABS's existing browser, source-navigation and editor routes remain useful after source is available. They are not additional decompilers. Generic development runtimes, compilers, Android SDKs and vendor GPU suites are not all bundled here.

The full Pokémon Switch extraction, modding and native-port route is in [pokemon-switch.md](pokemon-switch.md). League's WAD/LTK route is in [league.md](league.md), the Naruto CPK/UE4 route is in [naruto-storm.md](naruto-storm.md), and the NeoX/NPK and Risk of Rain 2 source-to-Unity routes are in [neox.md](neox.md) and [risk-of-rain-2.md](risk-of-rain-2.md).

## Recovery, reimplementation and publication

Record target hashes, architecture, runtime and dependency versions before analysis. Keep originals and a rollback copy. Work on copies under `sandbox/work/<target>`; inspect one change before applying it more broadly. Logs, dumps and captures can contain private data.

Recovered source can be incomplete or inaccurate. Missing server code, assets, symbols, keys and build systems do not become available because a binary was decompiled. For a replacement implementation, document observed inputs/outputs and verify behavior against the original target.

Technical access does not change copyright or licensing. The kit's MIT license covers its own code, not third-party tools or analyzed targets. Keep tool licenses, target provenance and permission to publish separate. Do not call a target open source merely because extracted or reconstructed code is readable, and keep proprietary target files and private analysis out of releases.

No finite catalog can guarantee every app, engine, obfuscator or future format. Add a tool when a verified target needs it and its artifact, runtime, license and rollback path are known.
