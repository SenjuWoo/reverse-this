# kit/ — local, dependency-light workbench helpers

These scripts are installed as `local-script` catalog tools. The installer copies
the selected script into `sandbox/tools/<id>/` and writes a versionless shim in
`sandbox/bin/`. They are part of the product ZIP; `sandbox/` is not.

| Tool | Shim | Runtime | What it does |
|---|---|---|---|
| `triage.py` | `re-triage.cmd` | shared Python, stdlib only | Identify a file or game folder from its bytes; list the installed analyzers that read it and the commands to run with real paths filled in; `--run` keeps quick static results, `--deep` runs every static analyzer that fits. Formats and engines are rows in `formats.json`, which `sandbox/formats.local.json` extends or overrides |
| `pe_recon.py` | `pe-recon.cmd` | shared Python, stdlib only | JSON PE fingerprint: bitness, imports and delay-loaded imports, exports, PDB path and symbol key, TLS callbacks, mitigation flags, graphics APIs, protection markers (whole words only), RTTI strings, proxy DLL candidates |
| `aob_gen.py` | `aob-gen.cmd` | `capstone` venv | Wildcard AOB signature from an RVA or byte pattern; masks relocatable bytes only |
| `rethis.py` | `rethis.cmd` | shared Python, stdlib only | The agent entry point: `plan`, `triage`, `tools`, `run`, `unity-export` (AssetRipper without its GUI), `doctor`, `capabilities`, JSON on stdout |
| `forge_mcp.py` | `forge-mcp.cmd` | shared Python, stdlib only | Opt-in stdio MCP bridge over `rethis` (`plan`, `triage`, `tools`, `run`, `capabilities`, `doctor`): MCP 2026-07-28 and the older handshake, parallel calls, cancellation and progress; installed beside `rethis.py` by the `rethis` entry's `extra_scripts`, never started automatically; `--check` self-tests |
| `ghidra_mcp_up.py` | `ghidra-mcp-up.cmd` | shared Python, stdlib only | Probes the Ghidra plugin (8080) and MCP bridge (8081); `--launch` waits only when `GHIDRA_MCP_CMD` or an optional start.cmd exists. MCP is optional; unattended Ghidra uses `analyzeHeadless`. |

## Install

```powershell
.\Install-Modkit.ps1 -Only triage,pe-recon,aob-gen,ghidra-mcp-up
```

`aob-gen` pulls `capstone` automatically. The other three use the kit's shared
Python; the installer provisions it when missing.

## Examples

```powershell
re-triage "C:\Games\Target"                 # engine, key files, tools to use
re-triage "C:\Games\Target\Target.exe" --run  # format, then quick static results kept in sandbox/work
re-triage "C:\Games\Target\Target.exe" --deep # every static analyzer that fits
pe-recon "C:\Games\Target\Target.exe"
aob-gen "C:\Games\Target\Target.exe" --rva 0x1A2B30 --instructions 24
ghidra-mcp-up
ghidra-mcp-up --launch   # waits for both layers when GHIDRA_MCP_CMD or an optional start.cmd exists
```

## Rules

- These helpers read files and print JSON; they do not execute the target.
- `re-triage` identifies and routes. Its `--run` output is a starting point, not an analysis: a detection tool's verdict and a capability rule match both need confirming.
- `aob-gen` returns a signature, not a patch. Validate uniqueness in two builds.
- `ghidra-mcp-up` probes; it does not pretend to start a server that is not configured. If no launcher exists, use `analyzeHeadless` and leave MCP off. A bridge that only speaks an MCP revision newer than the initialize handshake is reported as MCP with the revisions it supports. `--help` prints usage without probing.
