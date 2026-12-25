# Compatibility inventory

Last checked: 2026-12-25. This is a dated report, not a promise that a newer
upstream release works. The catalog remains dynamic; only the compatibility
boundaries below are reviewed.

| Component | Installed / baseline | Catalog policy | Upstream stable | Status | Evidence |
|---|---|---|---|---|---|
| Ghidra | 12.2 + JDK 25 | current official GitHub release | 12.2 | the only Ghidra in the kit; REA 7.2.0 requires 12.x >= 12.2 and accepts this build (a 12.1 tree is refused) | `-Doctor`, REA doctor, MCP `binary_overview` |
| REA (`rea-agents`) | 7.2.0 | exact npm pin + integrity | 7.2.0 | admits Ghidra 12.x >= 12.2 only (its bridge calls the four-argument `PrototypeModel.getStorageLocations` added in 12.2); doctor, a read-only `notepad.exe` `list-procedures` (853 procedures) and `rea mcp doctor` (288 tools, 6 prompts, protocol 2025-11-25) pass with 12.2 on JDK 25 (2026-12-17). Every admitted 12.2 build carries known provider defects `ghidra-9996` and `ghidra-10154`. The shim carries the kit-selected JDK 25; up to 1.19.1 it could take an older caller `JAVA_HOME` (doctor `ghidra-java` config_drift). Paths with cmd metacharacters are refused by REA's Windows launcher | `rea doctor`, real analysis, MCP initialize/tool call |
| ILSpy GUI | 11.3 self-contained | current GitHub release | 11.3 | verified installed; no GUI launch this pass | catalog/receipts |
| `ilspycmd` | 11.3.0.10298 | current NuGet tool | 11.3.0.10298 | verified installed; .NET 10 required | catalog/receipts |
| .NET SDK | 10 (observed SDK list retained) | stable shared prerequisite | 10 | all installed SDK lines are parsed; highest suitable SDK is reported | `tests/test_upstreams.py` |
| Java/JDK | 25 observed via `JAVA_HOME` | selected JDK, not PATH by default | Ghidra 12.2 declares min 25 | `within-ghidra-bounds`; REA 7.2.0 + Ghidra 12.2 + JDK 25 verified; `check_upstreams.py` reads the JDK recorded in `installed.json` (what the shims use) before `JAVA_HOME` | `scripts/check_upstreams.py`, `rea doctor` |
| Capstone | 5.0.9 test baseline | test-only pin in `requirements-test.txt` | 5.0.9 | AOB fixtures pass | `tests/test_aob_gen.py` |
| GhidraMCP plugin/bridge | `/health` + MCP initialize | optional local bridge | 2.0 (2026-10-10, built for Ghidra 12.1.4) | 2.0 source keeps `GET /health` on 8080 and the streamable-HTTP `/mcp` on 8081 that `ghidra-mcp-up` probes; protocol probes mocked only; real bridge not handshaken on Windows | `tests/test_ghidra_mcp_up.py` |
| Reverse API Engineer | 0.19.0 pinned PyPI release (agent skill vendored from the same tag) | stable only; review main separately | 0.19.0 | installed through the kit; `--version` and `agent --help` pass; no live capture or model call run | `catalog/tools.json`, `docs/web-api.md`, `tests/test_catalog.py` |
| ghidriff | 1.1.0 on the kit Ghidra and JDK | current PyPI package | 1.1.0 | two related 2-3 MB executables compared end to end in six minutes with Ghidra 12.2 on JDK 25 (2026-12-23); its shim always gets the kit Ghidra | `catalog/tools.json`, `tests/test_installer.ps1` |
| FModel MCP | 1.2.0 (CUE4Parse 1.2.2) | current GitHub release, digest-checked | 1.2.0 | installed through the kit; `initialize` (2025-11-25), `tools/list` (34 tools) and `fmodel_capabilities` pass through the shim; no real game archive opened | `tests/test_catalog.py`, `docs/unreal-mcp.md` |

### Tried on games made with the newest engines

A small game was built with each engine on 2026-12-25 and given to the installed tools.

| Engine | Tool | Result |
|---|---|---|
| Godot 4.8 | GDRE Tools 2.7.4 | everything back: scripts (without comments), scene and project; the result loads in the 4.8 editor |
| Unity 6000.7.0f1 (Mono) | AssetRipper 2.0.0 | reads no asset; with `--project` it only copies the game's DLLs |
| Unity 6000.7.0f1 (Mono) | UnityPy 1.25.4 | reads textures, sounds and meshes; the fields of the game's own scripts fail |
| Unreal 5.9.0 | repak 0.2.3 | lists and unpacks every file of the `.pak` (version V11, Oodle) |
| Unreal 5.9.0 | retoc 0.1.5 | `to-legacy` stops with `failed to fill whole buffer` and writes nothing; its list of engine versions ends at 5.7 |

## Policy

1. The catalog may resolve newer releases for ordinary tools, but major runtime
   boundaries require a review and a Windows smoke test.
2. REA moves only by an exact pin bump after an isolated install plus `rea doctor`,
   a real analysis and `rea mcp doctor` pass (7.2.0 did on 2026-12-17).
3. Ghidra, ILSpy and `ilspycmd` are separate components; do not infer one
   component's compatibility from another.
4. Capstone is test-only. The AOB generator is validated against the pinned
   test baseline; do not silently move the runtime dependency across majors.
5. The live companion/upstream check is scheduled or manual. Regular CI uses
   offline fixtures so unrelated README wording cannot block every release.
   Run `python scripts/check_upstreams.py` (source checkout or extracted
   release) for a read-only currency report on Ghidra, GhidraMCP, REA, ILSpy,
   `ilspycmd`, .NET and Capstone. It reports observed installed versions,
   catalog/report baselines, latest releases, update status and compatibility
   separately; it never labels an unobserved version as installed, and it never
   blocks CI merely because an upstream release appeared. `--catalog` checks every
   other catalog row for newer, archived or moved upstreams. `--offline` reports
   `offline`, not a network failure. Installed evidence is a validated state
   receipt whose `kit_root`, tool directory and receipt hashes still match; a
   moved, stale, malformed or hashed-mismatched row is never promoted to
   `installed`. Catalog/test pins stay in `baseline`/`catalog_pin`.
6. A missing real bridge, GUI or game target is recorded as unavailable, not
   reported as a passed runtime test.
7. Java evidence is not a substitute for REA's doctor. The report reads the
   selected Ghidra installation's `application.java.min`/`max` bounds and
   reports `within-ghidra-bounds`, `outside-ghidra-bounds`, `unverified-bounds`
   or `missing-java`. A JDK that satisfies Ghidra can still be an unsupported
   REA/Ghidra pairing; no hardcoded Java-21 rule is used. Both `JAVA_HOME` and
   the `java` on PATH are recorded, including a mismatched pair.
8. Every file receipt must carry a complete 64-hex SHA-256. Empty, truncated,
   non-hex or path-escaping digests are `malformed`, never a valid install.

Update this table when a pin changes, and record the date and actual evidence.
