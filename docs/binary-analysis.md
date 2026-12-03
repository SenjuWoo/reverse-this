# Binary analysis routes, on demand

Pick the operation, not every tool with an analysis label. All supported providers use
these same CLIs; no RE MCP is registered globally by this recipe.

## Agent runs the tools

The user installs once and then asks. Do not hand the user a command list or ask them to start a server.

- Resolve the kit pointer, read `sandbox/installed.json`, and call the `sandbox/bin` shim.
- Ghidra native decompile: `analyzeHeadless`; no server is required.
- Ghidra MCP is optional. `ghidra-mcp-up --launch` waits only when a bridge is configured; otherwise use `analyzeHeadless`.
- GUI tools are launched by the agent when the task needs them. If a shim fails, read its log and report the exact error.

| Need | First choice |
| --- | --- |
| Identify an unfamiliar game, engine, loader and modding route | Installed `um scan "<verified game folder>" --format json`; Universal Modder guide |
| Disassembly/decompilation, APK/resources, assets, debugging | Existing Reverse THIS! tool shims, selected for the actual format |
| Evidence-linked static JavaScript/Electron or managed-assembly analysis | REA CLI; use its subcommand help, then retain/filter JSON locally |
| Skyrim records, Papyrus or framework syntax | Skyrim specialist skills/Forge; REA is not a replacement |

## Reuse Reverse THIS!

Resolve `%LOCALAPPDATA%\ReverseThis\kit.json`, parse its `kit_root`, and verify
that root, `sandbox/installed.json` and the selected `sandbox/bin` shim exist.
An explicit verified conversation path is a fallback. Do not search entire
drives or reinstall another Ghidra/Java/.NET/tool suite. Run the selected shim's
help or the kit's `Install-Modkit.ps1 -Doctor` before relying on it.
The folder named sandbox is **not** process isolation.

## REA CLI

The optional `rea` catalog component pins `rea-agents@7.0.0` and npm integrity;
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

Do not run `rea setup`, `rea update`, or an upstream skill installer over
bundle-managed provider trees. No extra REA skill collection is needed.
Windows native Ghidra support is experimental with specific Ghidra/JDK/format
requirements; discover the existing kit and check REA's provider doctor before
using that route. REA 7.0.0 passed `rea doctor --provider ghidra`, a read-only `notepad.exe` analysis (`list-procedures`, 853 procedures) and `rea mcp doctor` (274 tools, 6 prompts) with the kit default Ghidra 12.2 on JDK 25 (2026-12-01; 6.9.0 had passed the same checks on 12.1.4 and 12.2). On Windows REA refuses to launch Ghidra when its install path or the Ghidra path contains cmd metacharacters (`!`, `(`, `)`, `&`, `%`); install the kit under a plain path.

REA is the kit's default for native depth; `re-triage --run` gives the fast first look first
(see `AGENTS.md`, "REA first, Craft Anything for speed and rebuilds").

CLI-first avoids attaching a large MCP inventory to ordinary chats. A needed MCP
must be scoped and filtered using the current host's supported features. Measure
the installed version's actual schemas; old inventory sizes are not current
tool counts or billing measurements. REA 7.0.0 measured 2026-12-01: every family
advertises 274 tools (413 KB of `tools/list`); `REA_MCP_TOOL_FAMILIES=direct,native,session`
advertises 111 (139 KB), `native,session` 69 (99 KB). Craft Anything's default list is 39
tools (40 KB). Register REA through the kit's `rea-mcp` launcher (1.21.0+), never the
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

The official [REA 7.0.0 npm record](https://registry.npmjs.org/rea-agents/7.0.0)
was verified against the catalog integrity; the matching upstream tag is
[`rea-agents-7.0.0`](https://github.com/morluto/rea/releases/tag/rea-agents-7.0.0).

Sources: [REA upstream](https://github.com/morluto/rea),
[published 7.0.0 package](https://www.npmjs.com/package/rea-agents/v/7.0.0),
[Reverse THIS!](https://github.com/SenjuWoo/reverse-this).
