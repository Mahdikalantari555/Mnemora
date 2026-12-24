import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CLITests(unittest.TestCase):
    def test_cli_core_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "db.sqlite3"

            def run(*args):
                process = subprocess.run(
                    [sys.executable, "-m", "mnemora", *args, "--db", str(db)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(process.returncode, 0, process.stderr)
                return json.loads(process.stdout)

            self.assertTrue(run("init")["ok"])
            item = run("append", "CLI memory")
            self.assertEqual(run("read", item["memory_id"])["content"], "CLI memory")
            self.assertEqual(run("search", "CLI")["items"][0]["memory_id"], item["memory_id"])
            self.assertTrue(run("integrity")["ok"])


if __name__ == "__main__":
    unittest.main()
