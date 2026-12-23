"""The MCP bridge as a host drives it: both protocol eras, calls side by side, cancel, nothing lost.

The CLI behind the bridge is a stub, so each case is quick and says exactly what it needs.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
META = "io.modelcontextprotocol/"
NOW = {"_meta": {META + "protocolVersion": "2026-07-28", META + "clientInfo": {"name": "t", "version": "0"}, META + "clientCapabilities": {}}}

STUB = '''import json, subprocess, sys, time
a = sys.argv[1:]
if a == ["--version"]: print(json.dumps({"ok": True, "version": "9.8.7"}))
elif a[0] == "sleep":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open(a[2], "w").write(str(child.pid)); time.sleep(float(a[1])); print(json.dumps({"ok": True}))
elif a[0] == "big": print("start " + "x" * 200000 + " end")
else: print(json.dumps({"ok": True, "argv": a}))
'''


class Host:
    def __init__(self, folder: Path):
        self.process = subprocess.Popen([sys.executable, str(folder / "forge_mcp.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.inbox: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            self.inbox.put(json.loads(line))

    def send(self, method, params=None, mid=None):
        doc = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if mid is not None:
            doc["id"] = mid
        self.process.stdin.write(json.dumps(doc).encode() + b"\n")
        self.process.stdin.flush()

    def get(self, timeout=30):
        return self.inbox.get(timeout=timeout)

    def ask(self, method, params=None, mid=1):
        self.send(method, params, mid)
        return self.get()

    def call(self, tool, arguments, mid=1, meta=None):
        self.send("tools/call", {"name": tool, "arguments": arguments, **(meta or {})}, mid)

    def close(self):
        self.process.stdin.close()
        self.process.wait(30)
        self.process.stdout.close()


def alive(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Bridge(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        shutil.copy(ROOT / "kit" / "forge_mcp.py", self.dir)
        (self.dir / "rethis.py").write_text(STUB, encoding="utf-8")
        self.host = Host(self.dir)

    def tearDown(self):
        if self.host.process.poll() is None:
            self.host.close()
        self.temp.cleanup()

    def test_stateless_requests_need_no_handshake(self):
        found = self.host.ask("server/discover", NOW)["result"]
        self.assertEqual((found["resultType"], found["supportedVersions"]), ("complete", ["2026-07-28"]))
        self.assertEqual(found["_meta"][META + "serverInfo"]["version"], "9.8.7")
        self.assertIn("ttlMs", found)
        self.assertIn(found["cacheScope"], ("public", "private"))
        listed = self.host.ask("tools/list", NOW)["result"]
        self.assertEqual((listed["resultType"], "ttlMs" in listed), ("complete", True))
        names = [t["name"] for t in listed["tools"]]
        self.assertEqual(names, [t["name"] for t in self.host.ask("tools/list", NOW)["result"]["tools"]], "a stable order keeps host caches valid")
        for tool in ("plan", "capabilities", "doctor", "run", "triage", "tools"):
            self.assertIn("rethis_" + tool, names)
        self.host.call("rethis_run", {"args": ["x"]}, meta=NOW)
        self.assertEqual(self.host.get()["result"]["resultType"], "complete")

    def test_malformed_requests_get_an_error_and_the_server_stays(self):
        lines = ['{"jsonrpc":"2.0","id":1,"method":"tools/call","params":"x"}', '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"_meta":"x"}}',
                 '{"jsonrpc":"2.0","id":[1],"method":"tools/call","params":{}}', '[{"jsonrpc":"2.0","id":1,"method":"tools/list","params":"x"}]',
                 "[" * 100000, '{"jsonrpc":"2.0","id":1,"method":5}']
        silent = ['{"jsonrpc":"2.0","method":"notifications/cancelled","params":"x"}',
                  '{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":[1]}}']
        for line in silent + lines:
            self.host.process.stdin.write(line.encode() + b"\n")
            self.host.process.stdin.flush()
        for _ in lines:
            reply = self.host.get()
            self.assertIn("error", reply[0] if isinstance(reply, list) else reply)
        self.assertIn("tools", self.host.ask("tools/list")["result"])
        bare = self.host.ask("tools/list", {"_meta": {META + "protocolVersion": "2026-07-28"}})["error"]
        self.assertEqual((bare["code"], "clientCapabilities" in bare["message"]), (-32602, True))

    def test_an_unknown_version_is_told_which_ones_work(self):
        error = self.host.ask("tools/list", {"_meta": {META + "protocolVersion": "1900-01-01"}})["error"]
        self.assertEqual((error["code"], error["data"]), (-32022, {"supported": ["2026-07-28"], "requested": "1900-01-01"}))

    def test_the_older_handshake_still_works_and_stays_plain(self):
        init = self.host.ask("initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual((init["protocolVersion"], init["serverInfo"]["version"]), ("2025-06-18", "9.8.7"))
        self.assertEqual(self.host.ask("ping")["result"], {})
        self.assertNotIn("resultType", self.host.ask("tools/list")["result"])

    def test_first_class_tools_build_the_right_command(self):
        self.host.call("rethis_triage", {"target": "C:/a b/game.exe", "mode": "deep"})
        self.assertEqual(self.host.get()["result"]["structuredContent"]["data"]["argv"], ["triage", "C:/a b/game.exe", "--deep"])
        self.host.call("rethis_tools", {"query": "unity assets", "installed": True})
        self.assertEqual(self.host.get()["result"]["structuredContent"]["data"]["argv"], ["tools", "--installed", "unity", "assets"])
        self.host.call("rethis_triage", {})
        self.assertTrue(self.host.get()["result"]["isError"])

    def test_a_long_call_does_not_block_the_next_and_cancel_ends_its_tools(self):
        note = self.dir / "child.pid"
        self.host.call("rethis_run", {"args": ["sleep", "60", str(note)]}, mid=1)
        started = time.monotonic()
        while not (note.is_file() and note.read_text()) and time.monotonic() - started < 20:
            time.sleep(0.05)
        self.host.call("rethis_run", {"args": ["quick"]}, mid=2)
        self.assertEqual(self.host.get(20)["id"], 2, "the quick call answers while the long one runs")
        child = int(note.read_text())
        self.assertTrue(alive(child))
        self.host.send("notifications/cancelled", {"requestId": 1})
        started = time.monotonic()
        while alive(child) and time.monotonic() - started < 20:
            time.sleep(0.1)
        self.assertFalse(alive(child), "cancel must end the tool, not only the CLI in front of it")
        self.assertEqual(self.host.ask("ping", mid=3)["id"], 3, "a cancelled request gets no reply")

    def test_output_too_long_for_a_reply_is_kept_whole(self):
        self.host.call("rethis_run", {"args": ["big"]})
        out = self.host.get()["result"]["structuredContent"]
        kept = Path(out["output_file"])
        try:
            self.assertTrue(out["truncated"])
            text = kept.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("start ") and text.endswith(" end"))
        finally:
            kept.unlink()

    def test_garbage_gets_an_error_and_the_server_stays_up(self):
        self.host.process.stdin.write(b"{nope\n42\n")
        self.host.process.stdin.flush()
        self.assertEqual([self.host.get()["error"]["code"] for _ in range(2)], [-32700, -32600])
        self.assertEqual(self.host.ask("no/such")["error"]["code"], -32601)

    def test_a_reply_still_comes_after_the_host_closes_its_end(self):
        self.host.call("rethis_run", {"args": ["last"]}, mid=7)
        self.host.process.stdin.close()
        self.assertEqual(self.host.get()["id"], 7)
        self.host.process.wait(30)
        self.host.process.stdout.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
