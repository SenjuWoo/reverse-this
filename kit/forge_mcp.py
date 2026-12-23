#!/usr/bin/env python3
"""Opt-in MCP server (stdio) for this forge's CLI. Standard library only.

The CLI stays the primary interface; this bridge exposes it to MCP hosts: plan,
capabilities, doctor, run, and the forge's own first-class tools. Nothing starts it
automatically. It speaks both protocol eras: stateless requests (2026-07-28) and the
initialize handshake (2025-11-25 and older). Calls run side by side, a cancelled call
ends its whole process tree, and output too long for one reply is kept in a file.

Register it in an MCP host (Hermes, Claude, Codex, ...):
    command: python
    args:    ["<kit root>/kit/forge_mcp.py"]

Self-check without a host:  python kit/forge_mcp.py --check
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

# ---- per-forge configuration (the only part that differs between forges) ----
FORGE = {
    "id": "rethis",
    "title": "Reverse THIS!",
    "argv": ["rethis.py"],                # how to start the CLI, after the Python interpreter (relative to ROOT)
    "pythonpath": [],    # folders (relative to this file) put on PYTHONPATH
    "plan": ["plan"],            # route a plain-language request
    "doctor": ["doctor"],        # health report as JSON
    "capabilities": ["capabilities"],    # full command listing
    # First-class tools beyond the four every forge has: argument schema, and how arguments become argv.
    "tools": {
        "triage": {
            "title": "Identify a target",
            "description": "Identify a file or game folder from its bytes: format or engine with the evidence, protection, mod loaders, "
                           "an inventory, and the exact analyzer commands. mode=run also runs the quick read-only readers; mode=deep runs "
                           "every static analyzer that fits (minutes) and keeps all output. The target is never executed.",
            "properties": {"target": {"type": "string", "description": "File or folder path"},
                           "mode": {"type": "string", "enum": ["identify", "run", "deep"], "description": "Default identify"},
                           "out": {"type": "string", "description": "Folder for kept output"}},
            "required": ["target"],
            "argv": lambda a: ["triage", str(a["target"]), *({"run": ["--run"], "deep": ["--deep"]}.get(a.get("mode"), [])),
                               *(["--out", str(a["out"])] if a.get("out") else [])],
            "read_only": False},
        "tools": {
            "title": "Search the tool catalog",
            "description": "Search every analyzer, unpacker, loader and SDK in the kit by plain words: id, job, installed state and shim.",
            "properties": {"query": {"type": "string"}, "installed": {"type": "boolean", "description": "Only installed tools"}},
            "required": [],
            "argv": lambda a: ["tools", *(["--installed"] if a.get("installed") else []), *str(a.get("query") or "").split()],
            "read_only": True},
    },
}
# -----------------------------------------------------------------------------

BRIDGE_VERSION = "2.0.0"
ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_LIMIT = 60_000
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")   # initialize-handshake era
MODERN = ("2026-07-28",)      # stateless era: every request names its version in _meta
META = "io.modelcontextprotocol/"
PROGRESS_SECONDS = 10.0
DRAIN_SECONDS = 120.0         # after the host closes stdin, how long a running call may still finish


def _python() -> str:
    for rel in ((".venv", "Scripts", "python.exe"), (".venv", "bin", "python")):
        cand = os.path.join(ROOT, *rel)
        if os.path.isfile(cand):
            return cand
    return sys.executable


class Call:
    """One tools/call in flight: its process, and whether the host has cancelled it."""

    def __init__(self, notify=None):
        self.process, self.cancelled, self.notify = None, threading.Event(), notify

    def cancel(self) -> None:
        self.cancelled.set()
        if self.process is not None:
            _end_tree(self.process)


_CURRENT = threading.local()


def _end_tree(process: subprocess.Popen) -> None:
    """End the CLI and every tool it started; killing only the CLI would leave the tool running."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        try:
            subprocess.run([taskkill, "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
    if process.poll() is None:
        process.kill()


def _keep(text: str) -> str | None:
    """Save output that does not fit one reply, so the host can read the rest."""
    try:
        folder = os.path.join(tempfile.gettempdir(), f"{FORGE['id']}-mcp")
        os.makedirs(folder, exist_ok=True)
        handle, path = tempfile.mkstemp(prefix="output-", suffix=".json" if text[:1] in "{[" else ".txt", dir=folder)
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        return path
    except OSError:
        return None


def run_cli(args: list[str], timeout: float = 900) -> dict:
    """Run the forge CLI with argv (never a shell string) and return one result object."""
    call = getattr(_CURRENT, "call", None) or Call()
    env = dict(os.environ)
    extra = [os.path.join(ROOT, p) for p in FORGE["pythonpath"]]
    if extra:
        env["PYTHONPATH"] = os.pathsep.join(extra + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("NO_COLOR", "1")
    cmd = [_python(), *FORGE["argv"], *[str(a) for a in args]]
    own_group = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {"start_new_session": True}
    started, error = time.monotonic(), None
    try:
        p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **own_group)
    except OSError as exc:
        return {"ok": False, "exit_code": None, "error": f"could not start the CLI: {exc}", "command": cmd}
    call.process = p
    if call.cancelled.is_set():      # cancelled between the request and the start
        _end_tree(p)
    while True:
        left = started + timeout - time.monotonic()
        try:
            raw_out, raw_err = p.communicate(timeout=max(0.05, min(PROGRESS_SECONDS, left)))
            break
        except subprocess.TimeoutExpired:
            if time.monotonic() - started >= timeout:
                error = f"timed out after {timeout:g}s; its process tree was ended"
                _end_tree(p)
            elif call.notify:
                call.notify(round(time.monotonic() - started))
    code, out, err = p.returncode, raw_out.decode("utf-8", "replace"), raw_err.decode("utf-8", "replace")
    if error:
        return {"ok": False, "exit_code": None, "error": error, "stdout": out[-4000:]}
    res: dict = {"ok": code == 0, "exit_code": code}
    text = out.strip()
    try:
        res["data"] = json.loads(text) if text else None
    except ValueError:
        res["text"] = text
    if err.strip():
        res["stderr"] = err.strip()[-4000:]
    blob = json.dumps(res, ensure_ascii=False)
    if len(blob) > OUTPUT_LIMIT:
        res = {"ok": code == 0, "exit_code": code, "truncated": True, "output_file": _keep(text),
               "note": f"output was {len(blob)} characters; all of it is in output_file, head is its start",
               "head": text[:OUTPUT_LIMIT // 2]}
        if err.strip():
            res["stderr"] = err.strip()[-1500:]
    return res


def command_index() -> dict:
    """Compact list of sub-commands parsed from the top-level --help (a few KB, never the full listing)."""
    r = run_cli(["--help"], timeout=60)
    text = r.get("text") or ""
    if not text and isinstance(r.get("data"), (dict, list)):
        return {"ok": True, "commands": r["data"]}
    cmds: dict[str, str] = {}
    choices = re.search(r"\{([a-z0-9_,\-]+)\}", text)
    names = choices.group(1).split(",") if choices else []
    current = None
    for line in text.splitlines():
        m = re.match(r"^\s{2,6}([a-z0-9][\w\-]*)\s{2,}(.+)$", line)
        if m and (not names or m.group(1) in names):
            current = m.group(1)
            cmds[current] = m.group(2).strip()
        elif m is None and current and re.match(r"^\s{10,}\S", line):
            cmds[current] += " " + line.strip()
        elif not line.strip():
            current = None
    for n in names:
        cmds.setdefault(n, "")
    return {"ok": bool(cmds), "commands": cmds,
            "next": "capabilities(command=...) for one command's options; run(args=[...]) to call it"}


def tool_plan(a: dict) -> dict:
    req = str(a.get("request") or "").strip()
    if not req:
        return {"ok": False, "error": "request is required, e.g. plan(request=\"make a new weapon mod\")"}
    return run_cli([*FORGE["plan"], req], timeout=120)


def tool_capabilities(a: dict) -> dict:
    cmd = str(a.get("command") or "").strip()
    if a.get("full"):
        return run_cli(FORGE["capabilities"], timeout=120)
    if cmd:
        return run_cli([*cmd.split(), "--help"], timeout=60)
    return command_index()


def tool_doctor(a: dict) -> dict:
    return run_cli(FORGE["doctor"], timeout=300)


def tool_run(a: dict) -> dict:
    args = a.get("args")
    if isinstance(args, str):
        args = [args]
    if not isinstance(args, list) or not args:
        return {"ok": False, "error": "args must be a non-empty list of CLI arguments, e.g. run(args=[\"doctor\"])"}
    timeout = float(a.get("timeout_s") or 900)
    return run_cli([str(x) for x in args], timeout=max(5.0, timeout))


def _own_tool(spec: dict) -> tuple:
    def call(a: dict) -> dict:
        missing = [k for k in spec["required"] if not a.get(k)]
        if missing:
            return {"ok": False, "error": "required: " + ", ".join(missing)}
        return run_cli(spec["argv"](a), timeout=max(5.0, float(a.get("timeout_s") or 7200)))
    return call, {"title": spec["title"], "description": spec["description"],
                  "inputSchema": {"type": "object", "required": spec["required"],
                                  "properties": {**spec["properties"], "timeout_s": {"type": "number", "description": "Default 7200"}}},
                  "annotations": {"readOnlyHint": spec["read_only"], "destructiveHint": False, "openWorldHint": False}}


T = FORGE["id"]
TOOLS = {
    "plan": (tool_plan, {
        "title": "Plan a task",
        "description": f"Route a plain-language request through {FORGE['title']}: the steps, commands, docs and what to avoid. Call this first for any new task.",
        "inputSchema": {"type": "object", "properties": {"request": {"type": "string", "description": "What you want to make or fix, in plain words"}}, "required": ["request"]},
        "annotations": {"readOnlyHint": True, "openWorldHint": False}}),
    "capabilities": (tool_capabilities, {
        "title": "List commands",
        "description": f"List {FORGE['title']} commands (compact). With command=\"<name>\", that command's options. full=true returns the complete generated listing (large).",
        "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}, "full": {"type": "boolean"}}},
        "annotations": {"readOnlyHint": True, "openWorldHint": False}}),
    "doctor": (tool_doctor, {
        "title": "Health check",
        "description": f"Health report for {FORGE['title']}: toolchain, game/app discovery and payload, each failure with its fix.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "openWorldHint": False}}),
    "run": (tool_run, {
        "title": "Run a CLI command",
        "description": f"Run any {FORGE['title']} CLI command with an argument list (no shell). Returns exit_code and parsed JSON output. Commands that write, deploy or download do so; check plan/capabilities first.",
        "inputSchema": {"type": "object", "properties": {
            "args": {"type": "array", "items": {"type": "string"}, "description": "CLI arguments, e.g. [\"doctor\"] or [\"new\", \"MyMod\"]"},
            "timeout_s": {"type": "number", "description": "Default 900; raise it for long analyses"}}, "required": ["args"]},
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True}}),
    **{name: _own_tool(spec) for name, spec in FORGE.get("tools", {}).items()},
}
INSTRUCTIONS = (f"{FORGE['title']} CLI over MCP. Start with {T}_plan(request); use {T}_capabilities to find a command and "
                f"its options; call it with {T}_run(args). {T}_doctor explains setup problems. "
                + "".join(f"{T}_{k}: {v['title'].lower()}. " for k, v in FORGE.get("tools", {}).items())
                + "Every result has ok and exit_code.")


_VERSION: list[str] = []


def _version() -> str:
    if not _VERSION:
        r = run_cli(["--version"], timeout=30)
        blob = json.dumps(r.get("data")) if r.get("data") is not None else (r.get("text") or "")
        m = re.search(r"\d+\.\d+\.\d+", blob)
        if not m:
            return "unknown"
        _VERSION.append(m.group(0))
    return _VERSION[0]


def _error(mid, code: int, message: str, data: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message, **({"data": data} if data else {})}}


def handle(msg: dict, call: Call | None = None) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None or method is None:
        return None  # notification, or a reply to nothing this server asked
    if not isinstance(mid, (str, int, float)) or not isinstance(method, str):
        return _error(None, -32600, "id must be a string or number, method a string")
    if not isinstance(params, dict) or not isinstance(params.get("_meta") or {}, dict):
        return _error(mid, -32602, "params and params._meta must be objects")
    meta = params.get("_meta") or {}
    wanted = meta.get(META + "protocolVersion")
    modern = wanted is not None or method == "server/discover"
    if wanted is not None and wanted not in MODERN:
        return _error(mid, -32022, "Unsupported protocol version", {"supported": list(MODERN), "requested": wanted})
    absent = [k for k in ("protocolVersion", "clientCapabilities") if meta.get(META + k) is None]
    if modern and absent:   # required on every request since 2026-07-28
        return _error(mid, -32602, "missing _meta field: " + ", ".join(META + k for k in absent))
    cached = {"ttlMs": 3_600_000, "cacheScope": "public"} if modern else {}
    if method == "server/discover":
        result = {"supportedVersions": list(MODERN), "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS, **cached}
    elif method == "initialize" and not modern:
        want = params.get("protocolVersion")
        result = {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": T, "title": FORGE["title"], "version": _version()},
                  "instructions": INSTRUCTIONS}
    elif method == "ping" and not modern:
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": f"{T}_{k}", **spec} for k, (_, spec) in TOOLS.items()], **cached}
    elif method == "tools/call":
        name = str(params.get("name", ""))
        key = name[len(T) + 1:] if name.startswith(T + "_") else name
        if key not in TOOLS:
            return _error(mid, -32602, f"unknown tool {name!r}")
        _CURRENT.call = call
        try:
            out = TOOLS[key][0](params.get("arguments") or {})
        except Exception as exc:  # noqa: BLE001 - report, never kill the server
            out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            _CURRENT.call = None
        result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                  "structuredContent": out, "isError": not out.get("ok", False)}
    elif method in ("resources/list", "prompts/list"):
        result = {method.split("/")[0]: [], **cached}
    else:
        return _error(mid, -32601, f"method not found: {method}")
    if modern:
        result = {"resultType": "complete", **result,
                  "_meta": {META + "serverInfo": {"name": T, "title": FORGE["title"], "version": _version()}}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve() -> int:
    stdout, writing = sys.stdout.buffer, threading.Lock()
    calls: dict = {}
    threads: list[threading.Thread] = []

    def send(doc) -> None:
        with writing:
            stdout.write(json.dumps(doc, ensure_ascii=False).encode("utf-8") + b"\n")
            stdout.flush()

    def part(value, key):
        """One member of what should be an object: a client's mistake is answered, never fatal."""
        return value.get(key) if isinstance(value, dict) else None

    def key_of(mid) -> str:
        return json.dumps(mid)

    def work(msg: dict, call: Call) -> None:
        try:
            reply = handle(msg, call)
        except Exception as exc:  # noqa: BLE001 - a broken request gets an error, the server stays up
            reply = _error(msg.get("id"), -32603, f"{type(exc).__name__}: {exc}")
        calls.pop(key_of(msg.get("id")), None)
        if reply and not call.cancelled.is_set():   # a cancelled request gets no further messages
            send(reply)

    for raw in sys.stdin.buffer:
        if not raw.strip():
            continue
        try:
            msg = json.loads(raw)
        except (ValueError, RecursionError):
            send(_error(None, -32700, "parse error"))
            continue
        if isinstance(msg, list):     # batches exist only in the older protocol; answered as one
            replies = []
            for item in msg:
                try:
                    reply = handle(item) if isinstance(item, dict) else _error(None, -32600, "invalid request")
                except Exception as exc:  # noqa: BLE001
                    reply = _error(item.get("id"), -32603, f"{type(exc).__name__}: {exc}")
                if reply:
                    replies.append(reply)
            if replies:
                send(replies)
            continue
        if not isinstance(msg, dict):
            send(_error(None, -32600, "invalid request"))
            continue
        if msg.get("method") == "notifications/cancelled":
            running = calls.get(key_of(part(msg.get("params"), "requestId")))
            if running:
                running.cancel()
            continue
        call = Call()
        if msg.get("method") != "tools/call" or msg.get("id") is None:
            work(msg, call)
            continue
        token = part(part(msg.get("params"), "_meta"), "progressToken")
        if token is not None:
            def notify(seconds, token=token, call=call):
                if not call.cancelled.is_set():
                    send({"jsonrpc": "2.0", "method": "notifications/progress",
                          "params": {"progressToken": token, "progress": seconds, "message": f"running, {seconds}s"}})
            call.notify = notify
        calls[key_of(msg["id"])] = call
        threads = [t for t in threads if t.is_alive()]
        threads.append(threading.Thread(target=work, args=(msg, call), daemon=True))
        threads[-1].start()
    # The host closed stdin: let short calls finish, then leave no tool running behind it.
    deadline = time.monotonic() + DRAIN_SECONDS
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))
    for call in list(calls.values()):
        call.cancel()
    return 0


def check() -> int:
    idx = command_index()
    res = {"ok": idx["ok"], "forge": T, "version": _version(), "bridge": BRIDGE_VERSION,
           "tools": [f"{T}_{k}" for k in TOOLS], "commands": len(idx.get("commands") or {})}
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        sys.exit(check())
    if "--version" in sys.argv[1:]:
        print(BRIDGE_VERSION)
        sys.exit(0)
    sys.exit(serve())
