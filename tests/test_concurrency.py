import concurrent.futures
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mnemora import Database, MemoryService


def process_append(path, index):
    db = Database(path)
    service = MemoryService(db)
    service.append(f"process record {index}")
    db.close()


class ConcurrencyTests(unittest.TestCase):
    def test_threaded_writers_no_lost_audit(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Database(Path(temp) / "db.sqlite3")
            service = MemoryService(db)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                values = list(pool.map(lambda i: service.append(f"thread record {i}"), range(40)))
            self.assertEqual(len({v["memory_id"] for v in values}), 40)
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 40)
                self.assertEqual(
                    conn.execute(
                        "SELECT COUNT(*) FROM audit WHERE operation='memory_append'"
                    ).fetchone()[0],
                    40,
                )
            self.assertTrue(db.integrity()["ok"])
            db.close()

    def test_abrupt_process_exit_recovers_without_partial_audit(self):
        script = """
import os, sys
from mnemora import Database, MemoryService
from mnemora.core.models import utc_now
path = sys.argv[1]
db = Database(path)
service = MemoryService(db)
service.append('committed')
with db.transaction() as conn:
    now = utc_now()
    conn.execute("INSERT INTO memories(memory_id,namespace_id,kind,content,normalized_content,status,source_type,actor_id,created_at,updated_at,metadata,provenance) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ('uncommitted','default','note','partial','partial','pending','agent','owner',now,now,'{}','{}'))
    service._audit(conn, 'crash', 'uncommitted', 'default')
    os._exit(0)
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "db.sqlite3"
            result = subprocess.run(
                [sys.executable, "-c", script, str(path)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            db = Database(path)
            with db.connect() as conn:
                self.assertEqual(
                    conn.execute("SELECT content FROM memories").fetchall()[0][0], "committed"
                )
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0], 1)
            self.assertTrue(db.integrity()["ok"])
            db.close()

    def test_concurrent_distinct_agents_keep_actor_attribution(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Database(Path(temp) / "db.sqlite3")
            owner = MemoryService(db)
            owner.namespace_create("shared")
            agents = [
                owner.agent_create(name, role_name="writer", namespace_id="shared")
                for name in ("writer-a", "writer-b")
            ]
            writers = [owner.for_actor(owner.authenticate(agent["token"])) for agent in agents]
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                rows = list(
                    pool.map(
                        lambda index: writers[index % 2].append(
                            f"agent record {index}", namespace_id="shared"
                        ),
                        range(20),
                    )
                )
            self.assertEqual(len({row["memory_id"] for row in rows}), 20)
            with db.connect() as conn:
                audit = conn.execute(
                    "SELECT actor_id FROM audit WHERE operation='memory_append' AND namespace_id='shared'"
                ).fetchall()
            self.assertEqual(
                sorted(row[0] for row in audit),
                sorted([agent["agent_id"] for agent in agents] * 10),
            )
            db.close()

    def test_process_writers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "db.sqlite3")
            db = Database(path)
            with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
                list(pool.map(process_append, [path] * 12, range(12)))
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 12)
                self.assertEqual(
                    conn.execute(
                        "SELECT COUNT(*) FROM audit WHERE operation='memory_append'"
                    ).fetchone()[0],
                    12,
                )
            db.close()


if __name__ == "__main__":
    unittest.main()
