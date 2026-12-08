#!/usr/bin/env python3
"""ghidra_mcp_up.py — check or launch the optional local Ghidra MCP stack.

The stack has two layers:
  Ghidra plugin HTTP   127.0.0.1:8080  (GhidraMCP extension)
  MCP streamable HTTP  127.0.0.1:8081/mcp (bridge process)

Usage:
    python ghidra_mcp_up.py            # JSON status, exit 0 only if both answer
    python ghidra_mcp_up.py --text     # one line per layer
    python ghidra_mcp_up.py --launch   # start GHIDRA_MCP_CMD or an optional start.cmd,
                                       # wait for both layers, then print status

Unattended Ghidra work does not need this stack: use analyzeHeadless. MCP is an
optional interactive bridge; the agent starts it only when a launcher exists.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

GHIDRA_URL = "http://127.0.0.1:8080/health"
MCP_URL = "http://127.0.0.1:8081/mcp"
MAX_BODY = 64 * 1024
# The newest MCP revision that still opens with an initialize handshake. A server that only
# speaks a newer revision (2026-07-28 dropped initialize) answers with JSON-RPC error -32022.
LEGACY_PROTOCOL = "2025-11-25"
UNSUPPORTED_PROTOCOL = -32022


def kit_root() -> Path:
    """Resolve the kit from env, then from this file, then from the cwd."""
    explicit = os.environ.get("REVERSE_THIS_KIT_ROOT")
    if explicit:
        return Path(explicit)
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "sandbox").is_dir() and (parent / "catalog").is_dir():
            return parent
    return Path.cwd()


MANUAL_START = kit_root() / "sandbox/manual/ghidra-mcp/start.cmd"


def _read_bytes(response, limit: int = MAX_BODY) -> tuple[bytes, str | None]:
    try:
        data = response.read(limit + 1)
    except Exception as exc:  # noqa: BLE001 - a body is optional for diagnostics
        return b"", str(exc)
    if len(data) > limit:
        return data[:limit], f"response exceeded {limit} bytes"
    return data, None


def _text(data: bytes) -> str:
    return data.decode("utf-8", "replace")


def _ghidra_result(message, status: int, url: str) -> dict:
    data = message.get("data") if isinstance(message, dict) else None
    if not isinstance(data, dict):
        return {"url": url, "up": True, "status": status, "identity": "unknown",
                "healthy": False, "program_loaded": False, "error": "health response has no data object"}
    strong_marker = any(key in data for key in ("ghidra_version", "mode", "capabilities", "program"))
    if not strong_marker:
        return {"url": url, "up": True, "status": status, "identity": "unknown",
                "healthy": False, "program_loaded": False, "error": "health response is not GhidraMCP"}
    healthy = message.get("success") is True and data.get("status") == "ok"
    program = data.get("program")
    return {
        "url": url,
        "up": True,
        "status": status,
        "identity": "ghidra",
        "healthy": bool(healthy),
        "program_loaded": bool(program),
        "version": data.get("version"),
        "ghidra_version": data.get("ghidra_version"),
        "mode": data.get("mode"),
        "error": None if healthy else "GhidraMCP backend is not healthy",
    }


def probe_ghidra(url: str, timeout: float = 1.5) -> dict:
    """Recognize the official GhidraMCP JSON health envelope, not a bare HTTP answer."""
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body, read_error = _read_bytes(response)
            status = response.status
    except urllib.error.HTTPError as exc:
        body, read_error = _read_bytes(exc)
        return {"url": url, "up": True, "status": exc.code, "identity": "unknown",
                "healthy": False, "program_loaded": False,
                "error": f"HTTP {exc.code}" + (f": {read_error}" if read_error else "")}
    except Exception as exc:  # noqa: BLE001 - connection errors are the normal miss
        return {"url": url, "up": False, "status": None, "identity": "unknown",
                "healthy": False, "program_loaded": False, "error": str(exc)}
    if read_error:
        return {"url": url, "up": True, "status": status, "identity": "unknown",
                "healthy": False, "program_loaded": False, "error": read_error}
    try:
        message = json.loads(_text(body))
    except (ValueError, TypeError) as exc:
        return {"url": url, "up": True, "status": status, "identity": "unknown",
                "healthy": False, "program_loaded": False,
                "error": f"malformed health JSON: {exc}"}
    return _ghidra_result(message, status, url)


def _sse_message(event: bytes):
    """Return one SSE JSON data payload, or None for comments/keepalives."""
    lines = event.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n")
    data = []
    for line in lines:
        if line.startswith(b"data:"):
            data.append(line[5:].lstrip(b" "))
    if not data:
        return None
    try:
        return json.loads(_text(b"\n".join(data)))
    except (ValueError, TypeError):
        return None


def _read_sse_response(response, expected_id: int, timeout: float) -> tuple[dict | None, str | None]:
    """Read bounded SSE with CR/LF/CRLF lines and real blank-line termination.

    The scanner keeps a residual line across network chunks. A final line or
    event without the blank-line terminator is never dispatched at EOF.
    """
    deadline = time.monotonic() + timeout
    buf = b""
    lines: list[bytes] = []
    total = 0
    events = 0
    eof = False
    while total < MAX_BODY and time.monotonic() < deadline:
        try:
            chunk = response.read1(4096)
        except Exception as exc:  # noqa: BLE001 - a timed-out stream is a failed probe
            return None, str(exc)
        if not chunk:
            eof = True
            break
        total += len(chunk)
        if total > MAX_BODY:
            return None, f"response exceeded {MAX_BODY} bytes"
        buf += chunk
        pos = 0
        while True:
            cr = buf.find(b"\r", pos)
            lf = buf.find(b"\n", pos)
            if cr < 0 and lf < 0:
                break
            index = cr if cr >= 0 and (lf < 0 or cr < lf) else lf
            if buf[index:index + 1] == b"\r" and index + 1 < len(buf) and buf[index + 1:index + 2] == b"\n":
                end = index + 2
            else:
                end = index + 1
            line, pos = buf[pos:index], end
            if not line:
                events += 1
                if events > 64:
                    return None, "too many SSE events before initialize response"
                message = _sse_message(b"\n".join(lines))
                lines = []
                if isinstance(message, dict) and str(message.get("id")) == str(expected_id):
                    return message, None
            else:
                lines.append(line)
        buf = buf[pos:]
    if not eof and time.monotonic() >= deadline:
        return None, "SSE initialize response timed out"
    return None, "no matching SSE initialize response"


def _cleanup_session(url: str, session: str | None, timeout: float) -> None:
    """Best-effort cleanup; a server that does not support DELETE is still usable."""
    if not session:
        return
    try:
        request = urllib.request.Request(url, method="DELETE", headers={"Mcp-Session-Id": session})
        with urllib.request.urlopen(request, timeout=timeout):
            pass
    except Exception:  # noqa: BLE001, S110 - session cleanup is not part of readiness
        pass


def _notify_initialized(url: str, session: str | None, protocol: str | None, timeout: float) -> tuple[bool, str | None]:
    """Finish the MCP lifecycle; a 2xx means the notification was accepted."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    if protocol:
        headers["MCP-Protocol-Version"] = protocol
    payload = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8")
    try:
        request = urllib.request.Request(url, data=payload, method="POST", headers=headers)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if 200 <= response.status < 300:
                return True, None
            return False, f"initialized notification returned HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return False, f"initialized notification rejected: HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001 - report the failed lifecycle step
        return False, f"initialized notification failed: {exc}"


def _protocol_versions(value) -> list[str]:
    """Every date-shaped protocol revision a JSON-RPC error's data offers (not the one it echoes as requested)."""
    found: list[str] = []
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        found.append(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            if "request" not in str(key).lower():
                found += _protocol_versions(item)
    elif isinstance(value, list):
        for item in value:
            found += _protocol_versions(item)
    return sorted(set(found))


def _rpc_error(message, base: dict) -> dict | None:
    """A JSON-RPC error answer to initialize, classified; None when the message is not one."""
    error = message.get("error") if isinstance(message, dict) else None
    if not isinstance(error, dict) or "result" in message:
        return None
    code = error.get("code")
    if code == UNSUPPORTED_PROTOCOL:
        versions = _protocol_versions(error.get("data"))
        return {**base, "identity": "mcp", "healthy": False, "initialized": False, "supported_versions": versions,
                "error": "MCP server does not speak the initialize handshake (%s); it supports %s. This probe checks "
                         "the legacy handshake only: connect with a client for that revision"
                         % (LEGACY_PROTOCOL, ", ".join(versions) or "a newer revision")}
    return {**base, "identity": "unknown", "healthy": False, "initialized": False,
            "error": "initialize rejected: JSON-RPC error %s %s" % (code, str(error.get("message", ""))[:200])}


def _mcp_result(message, expected_id: int, url: str, status: int, session: str | None) -> dict:
    """Classify a JSON-RPC initialize result without trusting arbitrary HTTP."""
    base = {"url": url, "up": True, "status": status, "session": bool(session)}
    if not isinstance(message, dict):
        return {**base, "identity": "unknown", "healthy": False, "initialized": False,
                "error": "malformed MCP initialize response"}
    rejected = _rpc_error(message, base)
    if rejected:
        return rejected
    if str(message.get("id")) != str(expected_id):
        return {**base, "identity": "unknown", "healthy": False, "initialized": False,
                "error": "initialize response id mismatch"}
    result = message.get("result")
    if not isinstance(result, dict):
        return {**base, "identity": "unknown", "healthy": False, "initialized": False,
                "error": "initialize response missing result"}
    server = result.get("serverInfo")
    if not isinstance(server, dict) or server.get("name") != "ghidra-mcp":
        return {**base, "identity": "unknown", "healthy": False, "initialized": False,
                "error": "unrelated MCP server or missing serverInfo"}
    return {**base, "identity": "mcp", "healthy": True, "initialized": False,
            "server_name": "ghidra-mcp", "protocol": result.get("protocolVersion")}


def _finish_mcp(message, expected_id: int, url: str, status: int, session: str | None) -> dict:
    result = _mcp_result(message, expected_id, url, status, session)
    result["initialized"] = False
    # A JSON-RPC error answer (-32022: a newer protocol) opened no session, so there is nothing to
    # confirm; sending notifications/initialized would replace the explanation with its own error.
    if result.get("identity") == "mcp" and "supported_versions" not in result:
        ok, error = _notify_initialized(url, session, result.get("protocol"), 2.0)
        result["initialized"] = ok
        if not ok:
            result["healthy"] = False
            result["error"] = error
    return result


def probe_mcp(url: str, timeout: float = 2.5) -> dict:
    """Perform an initialize and initialized notification over JSON or SSE."""
    expected_id = 1
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": expected_id,
        "method": "initialize",
        "params": {
            "protocolVersion": LEGACY_PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "reverse-this", "version": "1"},
        },
    }).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    status = None
    session = None
    message = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            session = response.headers.get("Mcp-Session-Id")
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/event-stream" in content_type:
                message, error = _read_sse_response(response, expected_id, timeout)
                if error:
                    return {"url": url, "up": True, "status": status, "identity": "unknown",
                            "healthy": False, "session": bool(session), "initialized": False, "error": error}
            else:
                body, read_error = _read_bytes(response)
                if read_error:
                    return {"url": url, "up": True, "status": status, "identity": "unknown",
                            "healthy": False, "session": bool(session), "initialized": False, "error": read_error}
                try:
                    message = json.loads(_text(body))
                except (ValueError, TypeError) as exc:
                    return {"url": url, "up": True, "status": status, "identity": "unknown",
                            "healthy": False, "session": bool(session), "initialized": False,
                            "error": f"malformed MCP JSON: {exc}"}
        return _finish_mcp(message, expected_id, url, status, session)
    except urllib.error.HTTPError as exc:
        # A server that rejects the protocol revision may say so in a JSON-RPC body on a 4xx.
        body, _ = _read_bytes(exc)
        try:
            rejected = _rpc_error(json.loads(_text(body)), {"url": url, "up": True, "status": exc.code, "session": False})
        except (ValueError, TypeError):
            rejected = None
        return rejected or {"url": url, "up": True, "status": exc.code, "identity": "unknown",
                            "healthy": False, "initialized": False, "error": f"HTTP {exc.code}"}
    except Exception as exc:  # noqa: BLE001 - connection errors are the normal miss
        return {"url": url, "up": False, "status": None, "identity": "unknown",
                "healthy": False, "initialized": False, "error": str(exc)}
    finally:
        _cleanup_session(url, session, timeout)


def snapshot() -> dict:
    ghidra = probe_ghidra(GHIDRA_URL)
    mcp = probe_mcp(MCP_URL)
    return {
        "ghidra_plugin": ghidra,
        "mcp_bridge": mcp,
        "ready": ghidra.get("identity") == "ghidra"
        and ghidra.get("healthy") is True
        and mcp.get("identity") == "mcp"
        and mcp.get("healthy") is True
        and mcp.get("initialized") is True,
    }


def launch() -> int:
    status = snapshot()
    if status["ready"]:
        print(json.dumps(status, indent=2))
        return 0

    command = os.environ.get("GHIDRA_MCP_CMD")
    if not command and MANUAL_START.is_file():
        command = str(MANUAL_START)
    if not command:
        print(
            json.dumps(
                {
                    "error": "no Ghidra MCP launcher configured",
                    "optional": True,
                    "fix": "Use analyzeHeadless for unattended Ghidra analysis. "
                    "Set GHIDRA_MCP_CMD only if a Ghidra MCP bridge is installed.",
                }
            )
        )
        return 2

    # GHIDRA_MCP_CMD is the owner's own command line (documented as such), so the shell parses it.
    subprocess.Popen(command, shell=True)  # noqa: S602
    wait = int(os.environ.get("GHIDRA_MCP_WAIT", "60"))
    deadline = time.monotonic() + max(0, wait)
    while True:
        status = snapshot()
        if status["ready"]:
            print(json.dumps({"launched": command, **status}, indent=2))
            return 0
        if time.monotonic() >= deadline:
            print(json.dumps({"launched": command, **status}, indent=2))
            return 1
        time.sleep(2)


def main(argv: list[str]) -> int:
    if "-h" in argv or "--help" in argv:
        print((__doc__ or "").strip())
        return 0
    if "--launch" in argv:
        return launch()

    status = snapshot()
    if "--text" in argv:
        for name, row in (("ghidra", status["ghidra_plugin"]), ("mcp", status["mcp_bridge"])):
            state = "up" if row["up"] else "down"
            extra = f" identity={row['identity']} healthy={row.get('healthy', False)}"
            if row.get("error"):
                extra += f" error={row['error']}"
            print(f"{name}: {state} {row['url']} status={row['status']}{extra}")
    else:
        print(json.dumps(status, indent=2))
    return 0 if status["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
