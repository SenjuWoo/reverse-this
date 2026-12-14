# Craft Anything: clean-room study and rebuild

Craft Anything studies how a shipped website, app or game works and has a coding agent rebuild it in a
new project folder, keeping an evidence journal and a list of unknowns as it goes. It is the tool that
sits next to the `replica-skill` prompts: the prompts describe the method, this is the program that
runs it, holds the evidence and serves the same operations to an agent over MCP.

It is **behavior recon**, not binary analysis. For a binary target use `re-triage`, Ghidra or ILSpy
first; use Craft Anything when the question is "how does this thing behave, and can we build our own".

Default route for native analysis (measured 2026-12-01, `VALIDATION.md`): `re-triage --run` already
runs Craft Anything's built-in function inventory as the fast first look (about a second, read-only).
Depth goes to REA, the kit's default for binary questions (`docs/binary-analysis.md`): on copies of
`notepad.exe` and `curl.exe` it found
474 / 1,781 function bodies against Craft Anything's 423 / 1,744, and its warm MCP session decompiled a
function in about 0.2 s where `native-function-pseudocode` took 10-99 s per call (both use the kit
Ghidra 12.2, so the pseudo-C itself matches). Craft Anything fills the gaps REA does not cover: the
behavior recon, the evidence journal and the agent rebuild.

## Install

```powershell
.\Install-Modkit.ps1 -Only craft-anything
```

`sandbox\bin\craft-anything.cmd` is the GUI, `sandbox\bin\craft-anything-cli.cmd` the command line.
The catalog selects the official `windows-x64-portable.zip` and verifies the GitHub asset digest; the
zip is flattened into `sandbox\tools\craft-anything`. Nothing is registered with an agent at install
time, and the installer does not edit provider configuration or trust.

The build is portable: `portable.txt` beside the exe keeps settings, logs, the project index and the
engine store in `CraftAnythingData\` inside that folder. Two consequences to know before you rely on it:

- A version bump replaces the tool folder. The installer now carries `CraftAnythingData` (settings,
  project index, downloaded engines) forward from the folder it replaced, because the catalog names it
  as that tool's `portable_data`; the old folder is still kept under `sandbox\backups\` for rollback.
  A folder the new version ships with is never overwritten, and a carried-forward engine store is
  reused as-is, so re-check `doctor` after an update that changes the engine format.
- Projects themselves default to `Documents\Craft Anything`, outside the kit, so project evidence and
  rebuilds survive a kit update. Set another projects folder in Settings, or pass
  `--projects-dir` / `--project-folder` per run.

Delete `portable.txt` before first launch to use `%APPDATA%\craft-anything` instead, if you would
rather the tool own its state outside the kit.

## First run

```powershell
sandbox\bin\craft-anything-cli.cmd doctor        # install, registrations, engines, AI backends, MCP
sandbox\bin\craft-anything-cli.cmd capabilities  # toolsets, tool availability, engines
```

`doctor` reports which engines are present. Deep mode needs none of them; Ghidra only makes the
decompiled code richer. Ghidra, adb, jadx, apktool, Java, Rizin and Vineflower can be installed by the
app itself; Chromium, Frida, GDB, LLDB, mitmproxy, binwalk, unblob, ILSpy, tshark, objdump and rtl_433
have to exist on the machine already (this kit's copy found Java, GDB, objdump and Edge). The kit's own
shims stay the canonical path for binary work, so point the app at a task that needs it rather than
duplicating the kit's analyzers.

AI backends: a fresh install has none. `ai detect` lists the agent CLIs and local servers it can see,
and `ai add "<name>" --kind agent_cli --model <id>` adds one. This kit's copy has Claude Code, GitHub
Copilot, Grok Build and Hermes Agent configured, and `doctor` reports each of them answering. Craft
Anything calls the backend to do the rebuilding; it does not ship a model.

## Modes

- **Clean room** (default for study): nothing inside a target is read. It works from the outside
  behavior, public pages, screenshots and your own account.
- **Deep**: tools may read a target's code, files and page source. This is the mode that can produce a
  closer rebuild, and the mode that can pull a copy of the target's own source into the study. Only use
  it on software you are allowed to inspect, and keep the output out of anything you publish.

`--deep` and `--clean-room` override the setting for one run. `--allow-run` lets tools run code or
change a device without asking; leave it off unless the task needs it.

## Run it from the kit

```powershell
# Study and rebuild, one shot, into a new project folder
sandbox\bin\craft-anything-cli.cmd rebuild <url|path|-> "what to build" --rounds 3

# Continue a project, or resume one that was interrupted
sandbox\bin\craft-anything-cli.cmd rebuild - "next change" --continue-in <project-folder>
sandbox\bin\craft-anything-cli.cmd rebuild - "resume" --continue-in <project-folder> --resume

# A first look at one file, keeping the evidence in a project
sandbox\bin\craft-anything-cli.cmd triage <file> --project <project.cany>

# A readable report from what the project has gathered
sandbox\bin\craft-anything-cli.cmd report --project <project.cany> --html --out report.html
```

Keep projects in `sandbox\work\craft-anything` when the study is yours, not in a published tree. A
`--project` folder (`*.cany`) holds the evidence, the unknowns, the journal and the annotations. A
rebuild's project folder is separate: `craft.json`, `capture/`, `app/` (the generated project),
`checks/` and its own `investigation.cany/`.

## MCP for agents

The CLI is an MCP server on stdio. The kit does not register it; add it to the client you are using:

```json
{ "craft-anything": { "command": "Z:\\...\\sandbox\\tools\\craft-anything\\craft-anything-cli.exe",
                      "args": ["mcp"] } }
```

`initialize` answers protocol `2025-06-18`. `tools/list` returns the Essentials plus the enabled
toolsets, so the count follows settings and installed engines. Measured 2026-12-14 on this install:
31 tools / 32 KB in clean room, 40 tools / 44 KB with deep mode on; `--all-tools` lists every tool
(117 in clean room, 334 with deep mode). The names are the
study journal and the toolset operations: `core_target_open`,
`core_evidence_show`, `core_unknown_add`, `core_report_write` and so on. `--project <dir>` pins
evidence to one project; `--inbox <dir>` posts questions and approvals for a person to answer in the
GUI; `--restricted` turns off machine-acting tools on a shared host.

Registration is the user's call: `craft-anything-cli setup --client <name>` writes the entry and the
skill into that agent's config. The kit leaves agent configuration alone. A user-wide registration
rides along in every request of every project; scope it to the analysis workspace or start it on
demand where the client allows (see [binary-analysis.md](binary-analysis.md), "Claude Code").

## Limits to verify

- A rebuild is a new implementation guided by observed behavior, not the target's source. Nothing here
  grants a licence to copy a target's code, assets or branding; the clean-room mode exists for that
  reason, and deep mode does not change what you may publish.
- Websites change between a study and a rebuild; re-run the study rather than trusting an old journal.
- The engine store is large and downloaded on demand; the installer now carries it across a version
  bump (see above), but a build that changes its engine format still needs a fresh download.
- Games: only offline, single-player study is in scope. Anti-cheat is a risk tier, not a blanket ban —
  read `encyclopedia/anticheat-risk.md` and keep online changes cosmetic and reversible.
- `doctor` checks files, registrations and engines, not whether a particular site or app can be studied.
- Upstream ships 0.7.0 as early alpha: some areas are partial. Its own `README.md` in the tool folder
  lists what works today and what is next; read it before promising a result. 0.7.0 adds a time limit
  on builder commands, self-retrying rate limits, stoppable Ghidra analysis in deep mode (honouring the
  Ghidra folder and memory set in Settings) and detection of more agent CLIs, including Hermes.
