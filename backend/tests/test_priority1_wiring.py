import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient

from backend.app.db.audit import get_audit_logs_for_rx, init_audit_table, verify_audit_chain
from backend.app.db.base import save_upload_with_capabilities
from backend.crypto.signer import generate_keypair, sign_raw_payload
from backend.main import app
from backend.print.sticker_generator import generate_stickers


class MergedWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        private, self.public = generate_keypair()
        environment = patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{self.path}",
            "MAATRA_PHARMACIST_KEYS": json.dumps({"reviewer": "a" * 32, "other": "b" * 32}),
            "ED25519_PRIVATE_KEY_HEX": private, "ED25519_PUBLIC_KEY_HEX": self.public,
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.headers = {"Authorization": f"Bearer {'a' * 32}"}
        self.other = {"Authorization": f"Bearer {'b' * 32}"}
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.patient_tokens = {}

    def seed(self, *, status="pending_review", flags=(), two_rows=False):
        source = [{
            "brand": "Dolo 650", "form": "tablet", "food_rule": "PC", "raw_pattern": "1-0-1",
            "raw_frequency": None,
            "duration_days": 5, "catalog_id": "drug_01", "crop_base64": "synthetic-crop",
            "requires_blind_entry": True, "triage_flags": list(flags),
        }]
        if two_rows:
            source.append({**source[0], "brand": "Pan-D", "form": "capsule", "food_rule": "AC",
                           "raw_pattern": "1-0-0", "catalog_id": "drug_09", "triage_flags": []})
        rx_id, token, patient_token = save_upload_with_capabilities(
            status, {"upload_status": "success", "is_handwritten": True, "medicines": source},
        )
        self.patient_tokens[rx_id] = patient_token
        claim = {"rx_id": rx_id, "claim_token": token}
        row = {"row_number": 1, "catalog_id": "drug_01", "frequency": "1-0-1", "food_rule": "after_food",
               "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False,
               "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120},
                                "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}
        rows = [row]
        if two_rows:
            rows.append({**row, "row_number": 2, "catalog_id": "drug_09", "frequency": "1-0-0", "food_rule": "before_food",
                         "dispensed_quantity": 5, "slot_anchors": {"morning": row["slot_anchors"]["morning"]}})
        return claim, {**claim, "medicine_count": len(rows), "medicines": rows}

    def status(self, rx_id):
        return self.client.get(f"/api/rx/{rx_id}/status", params={"patient_token": self.patient_tokens[rx_id]})

    def test_conflict_cannot_be_signed_and_rejection_is_audited(self):
        claim, body = self.seed(flags=("CONFLICT_DETECTED",))
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        self.assertEqual(self.client.post("/api/pharmacist/approve", headers=self.headers, json=body).status_code, 400)
        decision = {**claim, "action": "rejected", "pharmacist_id": "untrusted-body-id"}
        self.assertEqual(self.client.post("/api/pharmacist/approve", json=decision).status_code, 401)
        result = self.client.post("/api/pharmacist/approve", headers=self.headers, json=decision)
        self.assertEqual(result.json(), {"status": "rejected"})
        status = self.status(claim["rx_id"]).json()
        self.assertEqual((status["status"], status["signed_plan"]), ("rejected", None))
        self.assertEqual(self.client.post("/api/pharmacist/approve", headers=self.headers, json=body).status_code, 403)
        logs = get_audit_logs_for_rx(claim["rx_id"])
        self.assertEqual([(row["reviewer_id"], row["review_changes"]["action"]) for row in logs], [("reviewer", "rejected")])
        self.assertTrue(verify_audit_chain())

    def test_status_requires_the_patient_capability(self):
        claim, _body = self.seed()
        url = f"/api/rx/{claim['rx_id']}/status"
        self.assertEqual(self.client.get(url).status_code, 422)
        self.assertEqual(self.client.get(f"{url}?patient_token={'x' * 43}").status_code, 404)
        self.assertEqual(self.status(claim["rx_id"]).status_code, 200)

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
        legacy_payload = '{"legacy":true}'
        legacy_signature = sign_raw_payload(legacy_payload.encode("utf-8"))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                ALTER TABLE prescriptions ADD COLUMN approved_plan_json TEXT;
                ALTER TABLE prescriptions ADD COLUMN raw_payload TEXT;
                ALTER TABLE prescriptions ADD COLUMN signature TEXT;
            """)
            db.execute("UPDATE prescriptions SET raw_payload = ?, signature = ? WHERE rx_id = ?",
                       (legacy_payload, legacy_signature, claim["rx_id"]))
            db.execute("""INSERT INTO audit_logs (rx_id, action, reviewer_id, timestamp_utc, original_extraction_json,
                review_changes_json, plan_hash, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (*entry.values(), previous_hash))
        url = f"/api/rx/{claim['rx_id']}"
        self.assertEqual(self.status(claim["rx_id"]).json()["status"], "pending_review")
        self.assertEqual(self.client.get(f"{url}/pdf/card", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        self.assertEqual(self.client.post("/api/pharmacist/approve", headers=self.headers, json=body).status_code, 200)
        self.assertEqual(self.status(claim["rx_id"]).json()["status"], "signed")
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT raw_payload, signature FROM prescriptions").fetchone(),
                             (legacy_payload, legacy_signature))
            self.assertEqual(db.execute("SELECT prev_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone(), (previous_hash,))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE audit_logs SET reviewer_id = 'changed'")
        self.assertTrue(verify_audit_chain())

    def test_clarification_waits_without_exposing_a_plan(self):
        claim, body = self.seed()
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        result = self.client.post("/api/pharmacist/approve", headers=self.headers, json={**body, "action": "needs_clarification"})
        self.assertEqual(result.json(), {"status": "needs_clarification"})
        status = self.status(claim["rx_id"]).json()
        self.assertEqual((status["status"], status["signed_plan"]), ("pending_review", None))

    def test_pattern_only_blind_approval_and_two_sticker_labels_on_original_sqlite_schema(self):
        claim, body = self.seed(two_rows=True)
        approve = "/api/pharmacist/approve"
        stickers_url = f"/api/rx/{claim['rx_id']}/pdf/stickers"
        self.assertEqual(self.client.post("/api/pharmacist/claim", headers=self.headers, json=claim).status_code, 200)
        self.assertEqual(self.client.post(approve, json=body).status_code, 401)
        self.assertEqual(self.client.post(approve, headers=self.other, json=body).status_code, 403)

        morning_and_night, morning = body["medicines"]
        result = self.client.post(approve, headers=self.headers, json={**body, "medicines": [morning, morning_and_night]})
        self.assertEqual(result.status_code, 200, result.text)
        envelope = result.json()
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public)).verify(
            bytes.fromhex(envelope["signature"]), envelope["raw_payload"].encode("utf-8"),
        )
        plan = json.loads(envelope["raw_payload"])
        by_catalogue = {med["catalog_id"]: [(slot["time_slot"], slot["quantity"]) for slot in med["slots"]]
                        for med in plan["medicines"]}
        self.assertEqual(by_catalogue, {"drug_01": [("morning", 1), ("night", 1)], "drug_09": [("morning", 1)]})
        self.assertEqual(self.client.post(approve, headers=self.headers, json=body).json(), envelope)
        changed = {**body, "medicines": [{**morning_and_night, "dispensed_quantity": 11}, morning]}
        self.assertEqual(self.client.post(approve, headers=self.headers, json=changed).status_code, 403)
        self.assertEqual(len(get_audit_logs_for_rx(claim["rx_id"])), 1)

        self.assertEqual(self.client.get(stickers_url, headers=self.other).status_code, 404)
        with patch("backend.print.routes.generate_stickers", wraps=generate_stickers) as render:
            pdf = self.client.get(stickers_url, headers=self.headers)
        self.assertEqual(pdf.status_code, 200, pdf.text if pdf.status_code != 200 else "")
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        render.assert_called_once_with(plan, {"1": ("Dolo 650", "650mg"), "2": ("Pan-D", "40mg/30mg")})
        with closing(sqlite3.connect(self.path)) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(prescriptions)")}
        self.assertTrue({"approved_plan_json", "raw_payload", "signature"}.isdisjoint(columns))

    def test_approval_uses_stored_count_row_set_and_blocking_flags(self):
        claim, body = self.seed(two_rows=True)
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).status_code, 200)
        first, second = body["medicines"]
        for changes in (
            {"medicine_count": 1, "medicines": [first]},
            {"medicines": [first, {**second, "row_number": 1}]},
            {"medicines": [first, {**second, "row_number": 3}]},
            {"medicines": [first, {**second, "catalog_id": "drug_10"}]},
        ):
            with self.subTest(changes=changes):
                rejected = self.client.post("/api/pharmacist/approve", json={**body, **changes}, headers=self.headers)
                self.assertEqual(rejected.status_code, 400, rejected.text)
        for flag in ("CONFLICT_DETECTED", "OUT_OF_SCOPE_SCHEDULE", "UNVERIFIED_FOOD_RULE", "SECONDARY_CONFLICT_DETECTED",
                     "SECONDARY_OUT_OF_SCOPE_ESCALATE", "MISSING_MEDICINE_CROP", "FUTURE_BLOCKING_FLAG"):
            with self.subTest(flag=flag):
                flagged, flagged_body = self.seed(flags=(flag,))
                self.assertEqual(self.client.post("/api/pharmacist/claim", json=flagged, headers=self.headers).status_code, 200)
                response = self.client.post("/api/pharmacist/approve", json=flagged_body, headers=self.headers)
                self.assertEqual(response.status_code, 400, response.text)
                status = self.status(flagged["rx_id"]).json()
                self.assertEqual((status["status"], status["signed_plan"]), ("pending_review", None))

    def test_cors_accepts_authorization_preflight_for_pharmacist_requests(self):
        origin = "http://localhost:5173"
        for method, path in (
            ("POST", "/api/pharmacist/claim"), ("POST", "/api/pharmacist/approve"),
            ("GET", "/api/rx/test/pdf/stickers"),
        ):
            with self.subTest(path=path):
                result = self.client.options(path, headers={"Origin": origin, "Access-Control-Request-Method": method,
                                                           "Access-Control-Request-Headers": "authorization,content-type"})
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.headers["access-control-allow-origin"], origin)
                allowed = {header.strip().lower() for header in result.headers["access-control-allow-headers"].split(",")}
                self.assertTrue({"authorization", "content-type"} <= allowed)
