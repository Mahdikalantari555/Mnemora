import unittest
from datetime import datetime, timedelta, timezone

from mnemora import (
    AuthenticationError,
    AuthorizationError,
    Database,
    MemoryService,
    NotFoundError,
    ValidationError,
)
from mnemora.core.models import Actor


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.owner = MemoryService(self.db)
        self.owner.namespace_create("private")
        self.owner.namespace_create("shared", curator_archive=True)
        self.reader = self.owner.agent_create("reader", role_name="reader", namespace_id="shared")
        self.writer = self.owner.agent_create("writer", role_name="writer", namespace_id="shared")
        self.curator = self.owner.agent_create(
            "curator", role_name="curator", namespace_id="shared"
        )
        self.reader_service = self.owner.for_actor(self.owner.authenticate(self.reader["token"]))
        self.writer_service = self.owner.for_actor(self.owner.authenticate(self.writer["token"]))
        self.curator_service = self.owner.for_actor(self.owner.authenticate(self.curator["token"]))

    def tearDown(self):
        self.db.close()

    def test_reader_writer_curator_owner_matrix(self):
        memory = self.writer_service.append("shared memory", namespace_id="shared")
        self.assertEqual(memory["actor_id"], self.writer["agent_id"])
        self.assertEqual(self.reader_service.read(memory["memory_id"])["content"], "shared memory")
        before = len(self.owner.audit("shared"))
        with self.assertRaises(AuthorizationError):
            self.reader_service.append("denied", namespace_id="shared")
        self.assertEqual(len(self.owner.audit("shared")), before)
        for action in (
            lambda: self.writer_service.update(memory["memory_id"], content="bad"),
            lambda: self.writer_service.delete(memory["memory_id"]),
            lambda: self.writer_service.archive(memory["memory_id"]),
            lambda: self.writer_service.agent_list(),
            lambda: self.writer_service.export("shared"),
        ):
            with self.assertRaises(AuthorizationError):
                action()
        self.assertEqual(
            self.curator_service.review(memory["memory_id"], "accepted")["status"], "accepted"
        )
        self.assertEqual(self.curator_service.archive(memory["memory_id"])["status"], "archived")
        self.assertEqual(
            self.owner.update(memory["memory_id"], content="owner edit")["content"], "owner edit"
        )
        self.assertTrue(self.owner.delete(memory["memory_id"])["deleted"])

    def test_namespace_isolation_and_no_existence_leak(self):
        private = self.owner.append("secret", namespace_id="private")
        with self.assertRaises(NotFoundError) as missing:
            self.reader_service.read("missing")
        with self.assertRaises(NotFoundError) as hidden:
            self.reader_service.read(private["memory_id"])
        self.assertEqual(str(missing.exception), str(hidden.exception))
        with self.assertRaises(AuthorizationError):
            self.reader_service.search("secret", namespace_id="private")
        self.assertEqual(self.reader_service.search("secret", namespace_id="shared")["items"], [])
        self.assertEqual(self.reader_service.namespace_list()[0]["namespace_id"], "shared")
        denied = [row for row in self.owner.audit("private") if row["result"] == "denied"]
        self.assertTrue(
            any(
                row["operation"] == "memory_read" and row["target_id"] == private["memory_id"]
                for row in denied
            )
        )
        self.assertTrue(any(row["operation"] == "memory_search" for row in denied))

    def test_revocation_expiry_rotation_and_spoofing(self):
        actor = self.owner.authenticate(self.writer["token"])
        self.owner.credential_revoke(actor.credential_id)
        with self.assertRaises(AuthenticationError):
            self.owner.for_actor(actor).append("bad", namespace_id="shared")
        with self.assertRaises(AuthenticationError):
            self.owner.authenticate(self.writer["token"])
        fresh = self.owner.credential_create(self.writer["agent_id"])
        rotated = self.owner.credential_rotate(fresh["credential_id"])
        with self.assertRaises(AuthenticationError):
            self.owner.authenticate(fresh["token"])
        self.assertEqual(
            self.owner.authenticate(rotated["token"]).principal_id, self.writer["agent_id"]
        )
        expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        old = self.owner.credential_create(self.writer["agent_id"], expires_at=expired)
        with self.assertRaises(AuthenticationError):
            self.owner.authenticate(old["token"])
        with self.assertRaises(AuthenticationError):
            self.owner.for_actor(Actor(self.writer["agent_id"])).append(
                "spoof", namespace_id="shared"
            )

    def test_denials_are_audited_without_payload_or_secret(self):
        memory = self.writer_service.append("sensitive payload", namespace_id="shared")
        with self.assertRaises(AuthorizationError):
            self.writer_service.delete(memory["memory_id"])
        audit = self.owner.audit("shared")
        denied = next(
            r for r in audit if r["operation"] == "memory_delete" and r["result"] == "denied"
        )
        self.assertEqual(denied["actor_id"], self.writer["agent_id"])
        self.assertEqual(denied["target_id"], memory["memory_id"])
        self.assertNotIn("sensitive payload", str(audit))
        self.assertNotIn(self.writer["token"], str(audit))
        self.assertEqual(
            self.reader_service.search("sensitive", namespace_id="shared")["items"][0]["memory_id"],
            memory["memory_id"],
        )

    def test_curator_audit_is_filtered(self):
        self.owner.append("private", namespace_id="private")
        self.writer_service.append("shared", namespace_id="shared")
        audit = self.curator_service.audit()
        self.assertTrue(audit)
        self.assertTrue(all(row["namespace_id"] == "shared" for row in audit))
        with self.assertRaises(AuthorizationError):
            self.curator_service.audit("private")

    def test_grants_cannot_escalate(self):
        with self.assertRaises(ValidationError):
            self.owner.grant_set(
                self.writer["agent_id"], "shared", role_name="writer", permissions_list=["delete"]
            )
        with self.assertRaises(AuthorizationError):
            self.writer_service.grant_set(self.writer["agent_id"], "shared", role_name="curator")


if __name__ == "__main__":
    unittest.main()
