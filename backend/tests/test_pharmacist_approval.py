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

from backend.app.db.audit import verify_audit_chain
from backend.app.db.base import save_upload_with_capabilities
from backend.app.schemas.prescription import ApprovalRow, GeminiRxExtraction, MedicineExtraction
from backend.app.safety_gate.approval import ApprovalError, approved_slots, json_text
from backend.crypto.signer import generate_keypair
from backend.main import app


class ApprovalWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.db"
        private, self.public = generate_keypair()
        self.headers = {"Authorization": f"Bearer {'a' * 32}"}
        self.other = {"Authorization": f"Bearer {'b' * 32}"}
        self.enterContext(patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{self.path}",
            "MAATRA_PHARMACIST_KEYS": json.dumps({"reviewer-a": "a" * 32, "reviewer-b": "b" * 32}),
            "ED25519_PRIVATE_KEY_HEX": private, "ED25519_PUBLIC_KEY_HEX": self.public,
        }))
        self.client = self.enterContext(TestClient(app))

    def seed(self, *, blind=True, flags=()):
        rx_id, claim_token, patient_token = save_upload_with_capabilities("pending_review", {
            "is_handwritten": blind, "upload_status": "success", "medicines": [{
                "brand": "Dolo 650", "strength": "650 mg", "form": "tablet", "raw_pattern": "1-0-1",
                "raw_frequency": "BD", "duration_days": 5, "food_rule": "PC", "catalog_id": "drug_01",
                "triage_flags": list(flags), "requires_blind_entry": blind, "crop_base64": "synthetic-crop",
            }],
        })
        claim = {"rx_id": rx_id, "claim_token": claim_token, "patient_token": patient_token}
        row = {"row_number": 1, "catalog_id": "drug_01", "frequency": "1-0-1", "food_rule": "after_food",
               "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False,
               "slot_anchors": {"morning": {"scheduled_time": "08:30", "grace_minutes": 120},
                                "night": {"scheduled_time": "20:30", "grace_minutes": 120}}}
        return claim, {"rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1, "medicines": [row]}

    def test_owner_blind_gate_signed_plan_and_audit(self):
        claim, payload = self.seed()
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim).status_code, 401)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers).status_code, 403)
        review = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).json()["medicines"][0]
        self.assertEqual(review["row_number"], 1)
        self.assertFalse({"raw_pattern", "raw_frequency", "raw_instructions", "food_rule", "duration_days"} & review.keys())
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim, headers=self.other).status_code, 403)
        for patch_row in ({"frequency": "1-0-0"}, {"duration_days": 4}, {"dispensed_quantity": 9}, {"confirmed": False}):
            rejected = {**payload, "medicines": [{**payload["medicines"][0], **patch_row}]}
            self.assertEqual(self.client.post("/api/pharmacist/approve", json=rejected, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json={**payload, "medicine_count": 2}, headers=self.headers).status_code, 400)
        payload["medicines"][0]["dispensed_quantity"] = 11
        approved = self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers)
        self.assertEqual(approved.status_code, 200, approved.text)
        result = approved.json()
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public)).verify(bytes.fromhex(result["signature"]), result["raw_payload"].encode())
        self.assertEqual(result["surplus"], [{"row_number": 1, "required": 10, "dispensed": 11}])
        again = self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers)
        self.assertEqual(again.json(), result)
        rx = claim["rx_id"]
        self.assertEqual(self.client.get(f"/api/rx/{rx}/status?patient_token={claim['patient_token']}").json()["signed_plan"]["signature"], result["signature"])
        for kind in ("card", "stickers"):
            url = f"/api/rx/{rx}/pdf/{kind}"
            pdf = self.client.get(url, headers=self.headers)
            self.assertEqual(pdf.status_code, 200, pdf.text if pdf.status_code != 200 else "")
            self.assertTrue(pdf.content.startswith(b"%PDF"))
            self.assertEqual(self.client.get(url, headers=self.other).status_code, 404)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT rx_id, reviewer_id, created_at, diff_json, prev_hash, entry_hash FROM audit_logs").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertTrue(verify_audit_chain())
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM audit_logs")
        next_claim, next_payload = self.seed()
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=next_claim, headers=self.other).status_code, 200)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json=next_payload, headers=self.other).status_code, 200)
        with closing(sqlite3.connect(self.path)) as db:
            previous = db.execute("SELECT prev_hash FROM audit_logs WHERE rx_id = ?", (next_claim["rx_id"],)).fetchone()
            self.assertEqual(previous, (rows[0][5],))

    def test_printed_fields_and_secondary_hard_block(self):
        claim, payload = self.seed(blind=False, flags=("SECONDARY_CONFLICT_DETECTED",))
        review = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).json()["medicines"][0]
        self.assertTrue(review["requires_blind_entry"])
        self.assertNotIn("raw_pattern", review)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers).status_code, 400)
        claim, _payload = self.seed(blind=False)
        printed = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).json()["medicines"][0]
        self.assertFalse(printed["requires_blind_entry"])
        self.assertEqual(printed["raw_pattern"], "1-0-1")

    def test_bedtime_abbreviation_preserves_written_dose(self):
        _, payload = self.seed()
        source = MedicineExtraction(raw_pattern="0-0-2", raw_frequency="HS")
        row = ApprovalRow.model_validate({
            **payload["medicines"][0], "frequency": "HS",
            "slot_anchors": {"bedtime": {"scheduled_time": "22:00", "grace_minutes": 120, "quantity": 2}},
        })
        identity = {"audio_clip_id": "id_1"}
        slot = approved_slots(row, source, identity, "tablet")[0]
        self.assertEqual((slot["time_slot"], slot["quantity"]), ("bedtime", 2))
        row.slot_anchors["bedtime"].quantity = 1
        with self.assertRaises(ApprovalError):
            approved_slots(row, source, identity, "tablet")

    def test_secondary_cannot_clear_conflict_and_only_sees_notation(self):
        extraction = GeminiRxExtraction.model_validate({"is_prescription": True, "is_handwritten": True, "medicines": [{
            "brand": "Dolo 650", "form": "tablet", "raw_pattern": "1-0-0", "raw_frequency": "BD", "duration_days": 5,
            "raw_instructions": "Person Example 123-456-7890 1-0-0 BD",
            "bounding_boxes": [{"xmin": 100, "ymin": 100, "xmax": 700, "ymax": 300}],
        }]})
        image = Path(__file__).resolve().parents[2] / "assets/sample_rx/rx_conflict_refusal.jpg"
        with patch("backend.app.api.rx.extract_prescription", return_value=extraction), patch(
            "backend.app.safety_gate.validator.triage_secondary", return_value=(),
        ) as secondary:
            result = self.client.post("/api/rx/upload", data={"consent": "true"}, files={"file": (image.name, image.read_bytes(), "image/jpeg")})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["status"], "flagged_conflict")
        secondary.assert_called_once_with("tablet 1-0-0 BD")
