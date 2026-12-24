import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mnemora import Database, MemoryService

SDK = importlib.util.find_spec("mcp") is not None


@unittest.skipUnless(SDK, "optional MCP SDK not installed")
class MCPTests(unittest.TestCase):
    def start(self, db, token=None):
        env = os.environ.copy()
        if token:
            env["MNEMORA_CREDENTIAL"] = token
        else:
            env.pop("MNEMORA_CREDENTIAL", None)
        return subprocess.Popen(
            [sys.executable, "-m", "mnemora", "--db", str(db), "serve"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

    def send(self, process, message):
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def receive(self, process):
        line = process.stdout.readline()
        if not line:
            self.fail(process.stderr.read())
        return json.loads(line)

    def initialize(self, process):
        self.send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "mnemora-test", "version": "1"},
                },
            },
        )
        response = self.receive(process)
        self.assertEqual(response["result"]["serverInfo"]["name"], "mnemora")
        self.send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})

    def test_initialize_list_call_and_stdout_framing(self):
        with tempfile.TemporaryDirectory() as temp:
            process = self.start(Path(temp) / "db.sqlite3")
            try:
                self.initialize(process)
                self.send(
                    process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
                )
                tools = self.receive(process)["result"]["tools"]
                self.assertIn("memory_append", [tool["name"] for tool in tools])
                self.assertTrue(
                    all(tool["inputSchema"]["additionalProperties"] is False for tool in tools)
                )
                self.send(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "memory_append", "arguments": {"content": "MCP smoke"}},
                    },
                )
                result = self.receive(process)["result"]
                self.assertFalse(result["isError"])
                self.assertEqual(json.loads(result["content"][0]["text"])["content"], "MCP smoke")
                audit = MemoryService(Database(Path(temp) / "db.sqlite3")).audit()
                self.assertTrue(any(row["correlation_id"] == "3" for row in audit))
            finally:
                process.stdin.close()
                process.wait(timeout=10)
                self.assertEqual(process.stderr.read(), "")

    def test_malformed_frame_and_cancellation_continue(self):
        with tempfile.TemporaryDirectory() as temp:
            process = self.start(Path(temp) / "db.sqlite3")
            try:
                self.initialize(process)
                process.stdin.write("{bad json\n")
                process.stdin.flush()
                notification = self.receive(process)
                self.assertEqual(notification["method"], "notifications/message")
                self.send(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/cancelled",
                        "params": {"requestId": 99, "reason": "test"},
                    },
                )
                self.send(
                    process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
                )
                response = self.receive(process)
                self.assertEqual(response["id"], 2)
            finally:
                process.stdin.close()
                process.wait(timeout=10)

    def test_spoofing_and_reader_denial(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"
            service = MemoryService(Database(db))
            agent = service.agent_create("reader", role_name="reader", namespace_id="default")
            process = self.start(db, agent["token"])
            try:
                self.initialize(process)
                self.send(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {
                            "name": "memory_append",
                            "arguments": {"content": "bad", "agent_id": "owner", "role": "owner"},
                        },
                    },
                )
                spoof = self.receive(process)["result"]
                self.assertTrue(spoof["isError"])
                self.send(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "memory_append", "arguments": {"content": "bad"}},
                    },
                )
                denied = self.receive(process)["result"]
                self.assertTrue(denied["isError"])
                self.assertEqual(json.loads(denied["content"][0]["text"])["code"], "access_denied")
            finally:
                process.stdin.close()
                process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
