# What the kit leaves out, and which build it picks

`catalog/tools.json` is the list of what is installed: one row per tool with its source, asset pattern or pin. The installer resolves the current official release at install time, so this page names no current versions. It records only what the catalog cannot say: choices between similar builds, and candidates that were turned down and why.

`python scripts/check_upstreams.py --catalog` (source checkout) checks every row against its upstream and lists newer releases, archived or moved repositories and pins that fell behind. A reason below that no longer holds is a reason to change the catalog, not to defend the page.

## Which build, when upstream ships several

- Portable zips over installers and MSIs. Self-contained .NET builds (ILSpy, dnSpyEx, Il2CppDumper, FModel MCP) over ones that need a runtime.
- 7-Zip comes from the x64 MSI through `msiexec /a`, and LDtk from its installer's `app-64.7z` payload. Neither installer is executed.
- JADX: the cross-platform zip, because the Windows GUI zip has no CLI. Detect It Easy: the win64 Qt6 zip from `horsicq/DIE-engine`; `detectiteasy.com` is not an official download.
- Cpp2IL is pinned to a 2022.1.0 preview: the prefix is not its year, and the last stable build cannot read Unity 6 metadata. Move the pin when a newer preview publishes binaries.
- UE4SS comes from `experimental-latest` (`UE4SS_*.zip`, not `zDEV`), because the stable tag lags. RenderDoc is the stable portable zip from `renderdoc.org`.
- repak reads `.pak` and retoc reads IoStore. Neither replaces the other.
- capa runs from its Python package with the released rules and signatures, not the packed executable.
- FModel MCP: the kit does not run its `Install-Mcp.ps1` and registers it with no client.
- pycdc's upstream publishes no binary. The kit takes the two executables from the `extremecoders-re/decompyle-builds` repository; read their output as a draft.
- ree-pak needs a path list for the game (`<GAME>_STM.list`); without one the entries have hashes for names and the current build stops with an error. Community lists exist for each RE Engine game.
- Source-only entries (R2API, TheoryEngine, the Sleeping Dogs SDKs) are source trees. No game executable or PDB is downloaded.

## Kept, but no longer the first choice

- `gore-sym`: archived upstream, and it fails on binaries from current Go toolchains. `redress` and REA's Go reader come first.
- `modengine2`: archived upstream. `me3` is the maintained loader for the same games; keep Mod Engine 2 for older profiles that need it.
- `yara`: YARA-X (`yr`) is the maintained line. The original stays for rules and scripts that depend on it.

## Not installed

Ids the installer once knew or was asked for, with what to use instead:

- `assetstudio`: archived. Use `assetripper`.
- `dnspy`: the original repository is archived. `dnspyex` is the one installed.
- `uabe`: unsupported. Use `uabea`. UABEANext is the active tree but publishes nightlies only.
- `umodel-ue4`: [UE Viewer / UModel](https://www.gildor.org/en/projects/umodel) still helps with older Unreal engines; its licence is undetermined, so it stays a manual route.
- `cpp2il-2022-binary`: stable 2022.0.7 predates Unity 6 metadata.
- `ue4ss-stable`: lags the experimental release.
- `bepinex6-pre2`: an old prerelease. Mono games get BepInEx 5, IL2CPP games get MelonLoader.
- `cheat-engine-download`: the GitHub release has no Windows binary and the website installer bundles offers. Put a portable copy in `sandbox/manual/cheat-engine/`.
- `reclass-rar`: the only published binary is from 2019. Put a build in `sandbox/manual/reclass/`.
- `3dmigoto-tag`: one 2018 release holds every historical zip, so a pattern cannot pick a file.
- `sinai-unityexplorer`: archived. The kit uses the yukieiji builds.
- `frosty-rewrite`: publishes no release. Use `frosty-editor` and `frosty-modmanager`.
- `ldtk-installer`, `openbor-rar`, `fighter-factory-installer`: old ids of `ldtk`, `openbor` and `fighter-factory`.
- REFramework: one zip per game, so no single pattern fits. CodeWalker, pkNX and UABEANext publish no usable release asset.
- Cutter and RetDec: Ghidra and Rizin cover the same work and are maintained.
- LTK Manager is a client mod manager, not an extractor. A Once Human NXPK script is not bundled because its source declares no licence.
- ReShade, NVIDIA Nsight, PIX and RTX Remix install into their own folders or cannot be redistributed.
