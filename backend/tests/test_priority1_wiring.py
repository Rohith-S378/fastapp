import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.db.audit import get_audit_logs_for_rx, init_audit_table, verify_audit_chain
from backend.app.db.base import save_upload_with_capabilities
from backend.crypto.signer import generate_keypair
from backend.main import app


class MergedWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.db"
        private, public = generate_keypair()
        self.enterContext(patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{self.path}", "MAATRA_PHARMACIST_KEYS": json.dumps({"reviewer": "a" * 32}),
            "ED25519_PRIVATE_KEY_HEX": private, "ED25519_PUBLIC_KEY_HEX": public,
        }))
        self.headers = {"Authorization": f"Bearer {'a' * 32}"}
        self.client = self.enterContext(TestClient(app))

    def seed(self, *, status="pending_review", flags=()):
        rx_id, token, patient_token = save_upload_with_capabilities(status, {"upload_status": "success", "is_handwritten": True, "medicines": [{
            "brand": "Dolo 650", "form": "tablet", "food_rule": "PC", "raw_pattern": "1-0-1",
            "duration_days": 5, "catalog_id": "drug_01", "crop_base64": "synthetic-crop",
            "requires_blind_entry": True, "triage_flags": list(flags),
        }]})
        claim = {"rx_id": rx_id, "claim_token": token, "patient_token": patient_token}
        row = {"row_number": 1, "catalog_id": "drug_01", "frequency": "1-0-1", "food_rule": "after_food",
               "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False,
               "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120},
                                "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}
        return claim, {"rx_id": rx_id, "claim_token": token, "medicine_count": 1, "medicines": [row]}

    def test_conflict_cannot_be_signed_and_rejection_is_audited(self):
        claim, body = self.seed(flags=("CONFLICT_DETECTED",))
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        self.assertEqual(self.client.post("/api/pharmacist/approve", headers=self.headers, json=body).status_code, 400)
        body.update(action="rejected", pharmacist_id="untrusted-body-id")
        result = self.client.post("/api/pharmacist/approve", headers=self.headers, json=body)
        self.assertEqual(result.json(), {"status": "rejected"})
        status = self.client.get(f"/api/rx/{claim['rx_id']}/status?patient_token={claim['patient_token']}").json()
        self.assertEqual((status["status"], status["signed_plan"]), ("rejected", None))
        logs = get_audit_logs_for_rx(claim["rx_id"])
        self.assertEqual([(row["reviewer_id"], row["review_changes"]["action"]) for row in logs], [("reviewer", "rejected")])
        self.assertTrue(verify_audit_chain())

    def test_status_requires_the_patient_capability(self):
        claim, _body = self.seed()
        url = f"/api/rx/{claim['rx_id']}/status"
        self.assertEqual(self.client.get(url).status_code, 422)
        self.assertEqual(self.client.get(f"{url}?patient_token={'x' * 43}").status_code, 404)
        self.assertEqual(self.client.get(f"{url}?patient_token={claim['patient_token']}").status_code, 200)

    def test_expired_claim_capability_is_rejected(self):
        claim, _body = self.seed()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE prescriptions SET claim_expires_at = ? WHERE rx_id = ?", ("2000-01-01T00:00:00+00:00", claim["rx_id"]))
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 403)

    def test_existing_unbound_approval_requires_review_and_continues_old_audit_chain(self):
        init_audit_table()
        claim, body = self.seed(status="approved")
        entry = {
            "rx_id": claim["rx_id"], "action": "approved", "reviewer_id": "previous",
            "timestamp_utc": "2026-01-01T00:00:00+00:00", "original_extraction_json": "{}",
            "review_changes_json": "{}", "plan_hash": "old", "prev_hash": "GENESIS",
        }
        previous_hash = hashlib.sha256(json.dumps(entry, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO audit_logs (rx_id, action, reviewer_id, timestamp_utc, original_extraction_json,
                review_changes_json, plan_hash, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (*entry.values(), previous_hash))
        url = f"/api/rx/{claim['rx_id']}"
        self.assertEqual(self.client.get(f"{url}/status?patient_token={claim['patient_token']}").json()["status"], "pending_review")
        self.assertEqual(self.client.get(f"{url}/pdf/card", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        self.assertEqual(self.client.post("/api/pharmacist/approve", headers=self.headers, json=body).status_code, 200)
        self.assertEqual(self.client.get(f"{url}/status?patient_token={claim['patient_token']}").json()["status"], "signed")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT prev_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone(), (previous_hash,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE audit_logs SET reviewer_id = 'changed'")
        self.assertTrue(verify_audit_chain())

    def test_clarification_waits_without_exposing_a_plan(self):
        claim, body = self.seed()
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        result = self.client.post("/api/pharmacist/approve", headers=self.headers, json={**body, "action": "needs_clarification"})
        self.assertEqual(result.json(), {"status": "needs_clarification"})
        status = self.client.get(f"/api/rx/{claim['rx_id']}/status?patient_token={claim['patient_token']}").json()
        self.assertEqual((status["status"], status["signed_plan"]), ("pending_review", None))
