# Web API reconstruction (optional)

`reverse-api-engineer` discovers a website's private HTTP API and generates a
typed client. It is a separate optional capability from REA: use REA for
binaries, applications and runtime behavior; use this tool when the target is a
website and no official API or maintained SDK covers the task.

The catalog pins the published MIT release from PyPI; `catalog/tools.json` is
the single source of truth for the version. Do not install the unreleased
`main` branch or mix its skill instructions with the stable CLI.

The upstream agent skill for the same release ships in
`skills/reverse-api-engineer/` (unmodified; provenance and kit differences in
its `UPSTREAM.md`). Read its `SKILL.md` for the step-by-step run: reuse an
earlier capture, preflight, capture in the background, verify, iterate.

Facts of the pinned release that change what you do:

- **Check the model.** A fresh config starts on Claude Sonnet 5.6, but a model
  saved in an older config stays, even a retired one. `agent --dry-run` shows
  the choice as `would_run.model`; `-m` changes it for one run.
- **Credentials are hidden from the model by default.** Cookies, tokens, keys and
  passwords the tool recognizes reach the model as stand-ins; the real values go
  into the client's `.env`. The prompt, the start URL and the rest of a page are
  not covered, so put no password in them. `--show-credentials` turns it off.
- **The client is at `script_path`.** `agent` and `engineer` no longer copy it to
  `./scripts` with `--json`, `--json-stream` or `--output-dir`.
- `--max-cost <usd>` stops a run that spends too much (`claude` and `opencode`
  SDKs), `batch` runs a list of sites, `check` says whether a client's site has
  changed, and `purge` deletes recordings (ask the user first; `--dry-run` lists
  them). `--sandbox` does not work on Windows.
- **Sensitive captures** can stay on this machine: `engineer --isolated` reduces the
  capture to its structure, replaces every credential and personal value, and
  lets a local Ollama model write the client. `agent` is refused in that mode.
- `generate_cli` and `generate_mcp` in the config also write a CLI and an MCP
  server over the generated client; the server is read-only unless writes are
  switched on. `rae run` then needs `--file` to pick one.
- A `config.json` that exists but cannot be parsed stops every run.
- `--json` runs fail with `error_kind: secret_in_output` when a generated file
  holds a credential outside its `.env`. Fix the file; do not silence the check.
- New configs default to `agent_provider: chrome-mcp` (the user's own Chrome,
  no HAR). A headed run needs Chrome remote debugging; `agent --dry-run`
  reports `chrome-mcp:auto-connect` as an error until it is enabled. For public
  data add `--headless`; for a reusable HAR ask the user to pick `auto` in
  `/settings`.
  `chrome_browser_url` (or `RAE_CHROME_BROWSER_URL`) attaches to a Chrome on
  another host or in a container.
- `RAE_HOME` moves the whole data directory (config, runs, history) away from
  `~/.reverse-api`: point it at an ignored work folder for an isolated run.
- Generated clients read captured cookies and tokens from a `.env` beside them,
  never from the code; `rae run` starts them without this shell's API keys
  unless `RAE_RUN_PASS_ENV` names one.
- `status: ok` in `--json`/`--json-stream` means a client exists; read `report`
  and `warnings` for what it covers. A failed run
  carries the provider's own message with `error_kind`, and `engineer` exits 1.
- The first agent run starts its browser MCP server through `npx` while the
  tool installs its own copy under the data directory; later runs use the copy.
- OpenCode must be version 2; an Ollama model needs at least 65,536 tokens of
  context (`OLLAMA_CONTEXT_LENGTH=65536`) or the run is refused.
- Claude sessions do not load the user's Claude Code settings, `CLAUDE.md`,
  hooks, plugins or MCP servers. A normal Claude Code login still
  authenticates; set `claude_setting_sources` only when authentication lives in
  a settings file.
- The `codex` backend needs the `[codex]` extra, which this entry does not install.

## Install and check

Call the shim from PowerShell. Git Bash hands a `.cmd` to `cmd /c`, which
strips the outer quotes when the kit path has spaces and an argument is quoted;
from there use `sandbox/bin/rethis run reverse-api-engineer <args>`.

```powershell
.\Install-Modkit.ps1 -Only reverse-api-engineer
.\sandbox\bin\reverse-api-engineer.cmd --version
```

The installer creates a private virtual environment under
`sandbox\tools\reverse-api-engineer` and a stable shim under `sandbox\bin`; it
does not change the global Python environment, start a browser, register an MCP
server, or alter provider/model settings. The command is
`reverse-api-engineer`, never the `rae` alias used by REA.

Agent mode requires Node.js 20.19+ and a supported browser/provider. Manual
Playwright capture is an optional extra and is not installed by this catalog
entry. Model authentication is also the caller's responsibility; this kit does
not copy API keys.

## Model provider

The default SDK is Claude Code. It needs an authenticated `claude` session or
`ANTHROPIC_API_KEY`. `agent --dry-run` only checks that the environment variable
exists; it does not prove that the provider is signed in or can run.

The pinned release also supports OpenCode as its SDK, and Google's `agy` CLI on its own
sign-in (`sdk: "agy"`). To use an existing
OpenCode/OpenRouter setup, configure RAE's interactive settings with
`sdk: "opencode"` and a connected provider/model pair, for example OpenRouter
with a DeepSeek model. OpenCode owns that authentication; select a pair from the
tool's settings rather than inventing model IDs. Node.js and `npx` must be on
PATH when RAE starts its managed OpenCode server.

`sdk: "hermes"` engineers a saved capture through the local `hermes` CLI, so
the model, provider and authentication are the user's own Hermes configuration
and RAE holds no API key. It covers `engineer` only: capture with another SDK
(claude, opencode, copilot or cursor), then engineer that run with Hermes.
`agent` with `sdk: "hermes"` stops before browser setup, and `agent --dry-run`
reports the same error. RAE finds the CLI on `PATH` or through
`RAE_HERMES_BIN`. Change the SDK only when the user chooses it; never copy
Hermes credentials into RAE's config.

## Workflow

Run from a private work directory so `real_time_sync` cannot write generated
clients into a source checkout. `sandbox\work` is ignored by Git.

```powershell
$rae = "$PWD\sandbox\bin\reverse-api-engineer.cmd"
$work = "$PWD\sandbox\work\web-api"
New-Item -ItemType Directory -Force $work | Out-Null
Set-Location $work

& $rae list --json
& $rae show <run_id> --json
& $rae agent -p "<what data you need>" -u "https://example.com" `
    -o "$work\runs" --dry-run
```

After the dry run passes, start a capture in the background with
`--json-stream` (or `--json` when a long foreground wait is acceptable). Check
the final result line for `status`, `run_id`, `script_path`, `har_path`,
`usage.total_cost_usd` and `error_kind`. Then inspect the model-written client
and its README before running it:

```powershell
& $rae run <run_id> --ls
& $rae run <run_id> --file <client-file> --json -- <args>
```

Prefer a reusable HAR capture for public fixtures. A `chrome-mcp` run can use
the user's Chrome session, but upstream documents that it does not preserve a
reusable HAR; do not claim it can be regenerated with `engineer`. Use
`chrome-mcp` only for a task the user has authorized, and never paste cookies,
tokens, CSRF values or captured bodies into logs, commits or reports.

## Output and privacy

Keep runs, HAR files and generated clients under `sandbox\work\web-api` or
another ignored workspace. They may contain session cookies and personal data.
Review generated code before execution; it is model-written and may need
dependency installation or edits. Only copy a reviewed client into a project
when the user explicitly chooses to import it.
