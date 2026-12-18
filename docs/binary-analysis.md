# Binary analysis routes, on demand

Pick the operation, not every tool with an analysis label. All supported providers use
these same CLIs; no RE MCP is registered globally by this recipe.

## Agent runs the tools

The user installs once and then asks. Do not hand the user a command list or ask them to start a server.

- Resolve the kit pointer, read `sandbox/installed.json`, and call the `sandbox/bin` shim.
- Ghidra native decompile: `analyzeHeadless`; no server is required.
- Ghidra MCP is optional. `ghidra-mcp-up --launch` waits only when a bridge is configured; otherwise use `analyzeHeadless`.
  `ghidra-mcp-up` probes the official GhidraMCP JSON health endpoint at `127.0.0.1:8080/health` and the MCP initialize handshake at `127.0.0.1:8081/mcp`, accepting JSON or Streamable HTTP SSE; a server that answers the 2025-11-25 initialize with JSON-RPC -32022 is reported as MCP with its supported revisions (a newer protocol, not a broken bridge). Its protocol probes are covered by offline fixtures, not by a real bridge handshake on Windows; report a live handshake separately and fall back to `analyzeHeadless`.
- GUI tools are launched by the agent when the task needs them. If a shim fails, read its log and report the exact error.

| Need | First choice |
| --- | --- |
| Identify an unfamiliar game, engine, loader and modding route | Installed `um scan "<verified game folder>" --format json`; Universal Modder guide |
| Disassembly/decompilation, APK/resources, assets, debugging | Existing Reverse THIS! tool shims, selected for the actual format |
| Evidence-linked static JavaScript/Electron or managed-assembly analysis | REA CLI; use its subcommand help, then retain/filter JSON locally |
| A file no other tool names (event log, shortcut, SQLite, model weights, NuGet/VSIX, pcap, Go or .NET assembly) | `re-triage` names REA's reader for that format, then `rea <reader> <file> --json` |
| Skyrim records, Papyrus or framework syntax | Skyrim specialist skills/Forge; REA is not a replacement |

## Reuse Reverse THIS!

Resolve `%LOCALAPPDATA%\ReverseThis\kit.json`, parse its `kit_root`, and verify
that root, `sandbox/installed.json` and the selected `sandbox/bin` shim exist.
An explicit verified conversation path is a fallback. Do not search entire
drives or reinstall another Ghidra/Java/.NET/tool suite. Run the selected shim's
help or the kit's `Install-Modkit.ps1 -Doctor` before relying on it.
The folder named sandbox is **not** process isolation.

## REA CLI

The optional `rea` catalog component pins `rea-agents@7.2.0` and npm integrity;
Node ^22.23.4, ^24.22.1 or >=26.12.1 is required. If needed for the current authorized task,
install it through this standalone workbench; reuse an existing compatible shared Node runtime:

```powershell
powershell -NoProfile -File Install-Modkit.ps1 -Only rea
sandbox\bin\rea.cmd --help
sandbox\bin\rea.cmd analyze-javascript-application "<owned extracted app or ASAR>" --format json
```

Call it through the kit shim `sandbox\bin\rea.cmd`, which carries the kit JDK and Ghidra. Other operations start with
`rea <subcommand> --help`; don't guess their arguments. Use an owned lab copy,
retain evidence/digests on disk and send only the fields the question needs to
the model. Static observations are not runtime behavior or recovered source.
Runtime capture, instrumentation and annotation are separate actions with side
effects; never run them merely to list capabilities.

Every REA command prints TOON by default; pass `--json` when the output is kept for an agent or a file.
A result larger than the 32,768-byte agent budget comes back as a retained summary
(`{"summary": ..., "delivery": ...}`): follow `delivery.next`, or re-run with `--detail complete`
(or `--evidence_output <file>`) to keep the whole record. `re-triage --run` says so in its notes
when that happens.

### What the kit routes to REA

`re-triage` picks the REA subcommand that reads the file it identified, and marks the bounded
readers as safe for `--run` (they finish in about a second):

| Target | Command |
| --- | --- |
| Native PE/ELF/Mach-O | `list-procedures <file> --provider ghidra --json` (depth; a warm MCP session is the fast path) |
| Go executable | `inspect-go-binary` — compiler, modules, build settings, no Go install |
| .NET assembly | `inventory-managed-features` — enums, enum arguments, GUID literals |
| IL2CPP `global-metadata.dat` | `inspect-il2cpp-metadata` — names, owners and string literals for versions 24, 27, 29, 31 and 39; add `--binary <GameAssembly.dll>` to link method addresses and `--ghidra-seeds <file>` to seed Ghidra with `Type$$Method` names |
| WebAssembly | `inspect-wasm-artifact` |
| Compiled Python | `inspect-python-pyc` |
| Windows Event Log | `inspect-evtx-archive` (`--max-records 200` from triage; page with `--offset`) |
| Windows shortcut | `inspect-windows-shortcut` |
| SQLite database | `inspect-sqlite-database` (schema first, then selected rows) |
| Model weights | `inspect-model-artifact` — GGUF, safetensors, PyTorch and pickle declarations, never unpickled |
| NuGet package / VS Code extension | `inspect-nuget-nupkg` / `inspect-vsix-package` |
| ISO image, SWF, Android sparse/super, tar and `ar` archives | `inspect-artifact` |
| Packet capture | `inspect-pcap-capture` (needs TShark) |

Everything else REA 7.2.0 reads stays reachable through `rea --help`: firmware regions,
vector tables and MMIO, UEFI volumes and NVRAM, PE imports/resources/certificates/load config,
ELF notes and unwind ranges, DWARF, kernel modules, OCI layouts, Debian packages, pcap, and the
runtime observers (`sample-windows-process`, `observe-native-ui`, `capture-native-ui-scenario`).

Do not run `rea setup`, `rea update`, or an upstream skill installer over
bundle-managed provider trees. No extra REA skill collection is needed.
Windows native Ghidra support is experimental with specific Ghidra/JDK/format
requirements; discover the existing kit and check REA's provider doctor before
using that route. REA 7.2.0 passed `rea doctor --provider ghidra`, a read-only `notepad.exe` analysis (`list-procedures`, 853 procedures) and `rea mcp doctor` (288 tools, 6 prompts, protocol 2025-11-25) with the kit default Ghidra 12.2 on JDK 25 (2026-12-17).

REA 7.2.0 admits **Ghidra 12.x >= 12.2 only** — its bridge calls the four-argument
`PrototypeModel.getStorageLocations` added in 12.2, and a 12.1 tree is refused, so the older
"drop an official 12.1.4 into `sandbox/tools/ghidra-12.1.4`" route no longer applies; the kit's
12.2 is the supported build. On Windows REA refuses to launch Ghidra when its install path or the
Ghidra path contains cmd metacharacters (`!`, `(`, `)`, `&`, `%`); install the kit under a plain path.

Two provider defects are attached to every admitted 12.2 build and belong in a report:
`ghidra-9996` (Clang `-O0` x86-64 switches whose case labels start above zero can lose jump-table
flow references) and `ghidra-10154` (an AArch64 byte-offset switch bounded only by `and #0xff`
loses its jump table). Neither is a reason to skip Ghidra; say which one applies when a function
looks truncated.

REA is the kit's default for native depth; `re-triage --run` gives the fast first look first
(see `AGENTS.md`, "REA first, Craft Anything for speed and rebuilds").

CLI-first avoids attaching a large MCP inventory to ordinary chats. A needed MCP
must be scoped and filtered using the current host's supported features. Measure
the installed version's actual schemas; old inventory sizes are not current
tool counts or billing measurements. REA 7.2.0 measured 2026-12-17: every family
advertises 288 tools; `REA_MCP_TOOL_FAMILIES=direct,native,session`
advertises 119 (168 KB of `tools/list`), `native,session` 76 (124 KB). Craft Anything's MCP list follows its
settings: 31 tools (32 KB) in clean room, 40 (44 KB) with deep mode on, measured 2026-12-14. Register REA through the kit's `rea-mcp` launcher (1.21.0+), never the
packaged `npx rea-agents mcp` line: it runs `rea mcp` with the kit JDK and Ghidra and
defaults `REA_MCP_TOOL_FAMILIES` to `direct,native,session` unless the client sets its
own. One command fits every client, so REA's own writer can register it:

```python
import subprocess
bin_dir = r"<kit>\sandbox\bin"
clients = ["codex", "gemini", "github-copilot", "antigravity", "grok", "kimi", "vscode", "hermes"]
subprocess.run([bin_dir + r"\rea.cmd", "mcp", "add", *sum([["--agent", c] for c in clients], []),
                "--command", '"%s"' % (bin_dir + r"\rea-mcp.cmd")], check=True)
```

Claude Code: register where analysis happens, not at user scope. A user-scope server
sends its tool names and instructions with every request of every project (REA plus
Craft Anything measured about 155 names and 2.9k characters of instructions, 2026-12-02).
Prefer `claude mcp add-json --scope project rea` run inside the analysis workspace (it
writes that folder's `.mcp.json`), or the Starter Bundle toolbox, which starts a server on
demand; the JSON is
`{"type":"stdio","command":"<kit>\\sandbox\\bin\\rea-mcp.cmd","args":[]}`. `--scope user`
still works when analysis is your everyday work. The same applies to
`craft-anything-cli setup` ([clean-room.md](clean-room.md)).

Pass the quoted launcher path through Python (or PowerShell 7): Windows PowerShell 5.1
drops the inner quotes and REA then splits the path at its spaces. Clients whose
settings live under `AppData` (VS Code, Hermes) must be registered from a terminal the
Claude desktop app did not start: that app runs as an MSIX package, which redirects
writes under `AppData` into its private storage, and `rea mcp add` refuses rather than
write there. `rea doctor` reports these registrations as `config_drift` /
`command_identity: foreign` because the launcher is the kit wrapper rather than REA's
own script; that is expected.

A warm session on `curl.exe`: `open_binary` 2.5 s, first analysis ~45 s, then
`procedure_pseudo_code` ~0.2 s per function (738- and 796-line functions).

The official [REA 7.2.0 npm record](https://registry.npmjs.org/rea-agents/7.2.0)
was verified against the catalog integrity; the matching upstream tag is
[`rea-agents-7.2.0`](https://github.com/morluto/rea/releases/tag/rea-agents-7.2.0).

Sources: [REA upstream](https://github.com/morluto/rea),
[published 7.2.0 package](https://www.npmjs.com/package/rea-agents/v/7.2.0),
[Reverse THIS!](https://github.com/SenjuWoo/reverse-this).
