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
from backend.app.extraction.gemini_client import ExtractionFailed
from backend.app.schemas.prescription import ApprovalRow, GeminiRxExtraction, MedicineExtraction
from backend.app.safety_gate.approval import ApprovalError, approved_slots, json_text
from backend.crypto.signer import generate_keypair
from backend.main import app
from scripts.ai.triage_secondary import CONFLICT, VALID


class ApprovalWorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        private, self.public = generate_keypair()
        self.headers = {"Authorization": f"Bearer {'a' * 32}"}
        self.other = {"Authorization": f"Bearer {'b' * 32}"}
        environment = patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{self.path}",
            "MAATRA_PHARMACIST_KEYS": json.dumps({"reviewer-a": "a" * 32, "reviewer-b": "b" * 32}),
            "ED25519_PRIVATE_KEY_HEX": private, "ED25519_PUBLIC_KEY_HEX": self.public,
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.patient_tokens = {}

    def seed(self, *, blind=True, flags=()):
        rx_id, claim_token, patient_token = save_upload_with_capabilities("pending_review", {
            "is_handwritten": blind, "upload_status": "success", "medicines": [{
                "brand": "Dolo 650", "strength": "650 mg", "form": "tablet", "raw_pattern": "1-0-1",
                "raw_frequency": "BD", "duration_days": 5, "food_rule": "PC", "catalog_id": "drug_01",
                "triage_flags": list(flags), "requires_blind_entry": blind, "crop_base64": "synthetic-crop",
            }],
        })
        self.patient_tokens[rx_id] = patient_token
        claim = {"rx_id": rx_id, "claim_token": claim_token}
        row = {"row_number": 1, "catalog_id": "drug_01", "frequency": "1-0-1", "food_rule": "after_food",
               "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False,
               "slot_anchors": {"morning": {"scheduled_time": "08:30", "grace_minutes": 120},
                                "night": {"scheduled_time": "20:30", "grace_minutes": 120}}}
        return claim, {"rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1, "medicines": [row]}

    def status(self, rx_id):
        return self.client.get(f"/api/rx/{rx_id}/status", params={"patient_token": self.patient_tokens[rx_id]}).json()

    def test_owner_blind_gate_signed_plan_and_audit(self):
        claim, payload = self.seed()
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim).status_code, 401)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers).status_code, 403)
        review = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).json()["medicines"][0]
        self.assertEqual(review["row_number"], 1)
        self.assertFalse({"raw_pattern", "raw_frequency", "raw_instructions", "food_rule", "duration_days"} & review.keys())
        self.assertEqual(review["adaption_triage"], {"status": "not_recorded", "label": None, "reason": None})
        self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim, headers=self.other).status_code, 403)
        for patch_row in ({"frequency": "1-0-0"}, {"food_rule": "before_food"}, {"duration_days": 4},
                          {"dispensed_quantity": 9}, {"confirmed": False}):
            rejected = {**payload, "medicines": [{**payload["medicines"][0], **patch_row}]}
            self.assertEqual(self.client.post("/api/pharmacist/approve", json=rejected, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post("/api/pharmacist/approve", json={**payload, "medicine_count": 2}, headers=self.headers).status_code, 400)
        self.assertIsNone(self.status(claim["rx_id"])["signed_plan"])
        payload["medicines"][0]["dispensed_quantity"] = 11
        approved = self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers)
        self.assertEqual(approved.status_code, 200, approved.text)
        result = approved.json()
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public)).verify(bytes.fromhex(result["signature"]), result["raw_payload"].encode())
        self.assertEqual(result["surplus"], [{"row_number": 1, "required": 10, "dispensed": 11}])
        again = self.client.post("/api/pharmacist/approve", json=payload, headers=self.headers)
        self.assertEqual(again.json(), result)
        rx = claim["rx_id"]
        self.assertEqual(self.status(rx)["signed_plan"]["signature"], result["signature"])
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

    def test_flagged_and_unreadable_uploads_can_be_claimed_and_rejected(self):
        photo = Path(__file__).resolve().parents[2] / "assets/sample_rx/rx_conflict_refusal.jpg"
        syrup = GeminiRxExtraction.model_validate({
            "is_prescription": True, "is_handwritten": True, "medicines": [{
                "brand": "Benadryl Syrup", "form": "syrup", "raw_frequency": "BD", "raw_instructions": "5 mL BD",
                "duration_days": 5, "bounding_boxes": [{"xmin": 100, "ymin": 520, "xmax": 680, "ymax": 660}],
            }],
        })
        unreadable = GeminiRxExtraction(is_prescription=True, is_handwritten=True, medicines=[])
        for extraction, state, flag in [
            (syrup, "flagged_out_of_scope", "OUT_OF_SCOPE_SYRUP"),
            (unreadable, "needs_manual_review", "NO_MEDICINE_ROWS"),
            (ExtractionFailed("synthetic provider failure"), "needs_manual_review", "EXTRACTION_FAILED"),
        ]:
            with self.subTest(flag=flag), patch.dict(os.environ, MAATRA_TRIAGE_BACKEND="off"):
                with patch("backend.app.api.rx.extract_prescription", side_effect=[extraction]):
                    upload = self.client.post("/api/rx/upload", data={"consent": "true"},
                                              files={"file": (photo.name, photo.read_bytes(), "image/jpeg")})
                self.assertEqual(upload.status_code, 200, upload.text)
                self.assertEqual(upload.json()["status"], state)
                claim = {name: upload.json()[name] for name in ("rx_id", "claim_token")}
                self.patient_tokens[claim["rx_id"]] = upload.json()["patient_token"]
                self.assertIsNone(upload.json().get("review_image_base64"))
                self.assertEqual(self.status(claim["rx_id"])["status"], "pending_review")
                self.assertEqual(self.client.post("/api/pharmacist/claim", json=claim).status_code, 401)
                review = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers).json()
                if state == "flagged_out_of_scope":
                    self.assertIn(flag, review["medicines"][0]["triage_flags"])
                    self.assertTrue(review["medicines"][0]["crop_base64"])
                    self.assertNotIn("raw_instructions", review["medicines"][0])
                    self.assertIsNone(review["review_image_base64"])
                else:
                    self.assertEqual(review["medicines"], [])
                    self.assertEqual(review["review_flags"], [flag])
                    self.assertTrue(review["review_image_base64"])
                _, payload = self.seed()
                approval = self.client.post("/api/pharmacist/approve", json={**payload, **claim}, headers=self.headers)
                self.assertEqual(approval.status_code, 400, approval.text)
                declined = self.client.post("/api/pharmacist/approve", json={**claim, "action": "rejected"}, headers=self.headers)
                self.assertEqual(declined.json(), {"status": "rejected"})
                status = self.status(claim["rx_id"])
                self.assertIsNone(status["signed_plan"])
                self.assertEqual(status["status"], "rejected")

    def test_claim_keeps_source_order_and_returns_real_adaption_output(self):
        crop = [{"xmin": 100, "ymin": 100, "xmax": 700, "ymax": 300}]
        extraction = GeminiRxExtraction.model_validate({"is_prescription": True, "is_handwritten": False, "medicines": [
            {"brand": "Pan-D", "form": "capsule", "raw_pattern": "1-0-0", "raw_frequency": "OD",
             "duration_days": 5, "food_rule": "AC", "bounding_boxes": crop},
            {"brand": "Dolo 650", "form": "tablet", "raw_pattern": "1-0-0", "raw_frequency": "BD", "duration_days": 5,
             "raw_instructions": "Person Example 123-456-7890 1-0-0 BD", "bounding_boxes": crop},
            {"brand": "Dolo 650", "form": "tablet", "raw_pattern": "1-0-1", "raw_frequency": "BD",
             "duration_days": 5, "bounding_boxes": crop},
        ]})
        image = Path(__file__).resolve().parents[2] / "assets/sample_rx/rx_conflict_refusal.jpg"
        model_output = [
            json.dumps({"label": VALID, "reason": "FIXED_DAILY"}),
            VALID,
            json.dumps({"label": CONFLICT, "reason": "CONTRADICTORY_DIRECTIONS"}),
        ]
        with (
            patch("backend.app.api.rx.extract_prescription", return_value=extraction),
            patch.dict(os.environ, ADAPTION_TRIAGE_ENDPOINT="http://localhost/classify", ADAPTION_TRIAGE_MODEL="test"),
            patch("scripts.ai.triage_secondary.httpx.post") as secondary,
        ):
            secondary.return_value.json.side_effect = [{"choices": [{"message": {"content": content}}]} for content in model_output]
            result = self.client.post("/api/rx/upload", data={"consent": "true"}, files={"file": (image.name, image.read_bytes(), "image/jpeg")})
        self.assertEqual(result.status_code, 200, result.text)
        upload = result.json()
        self.assertEqual(upload["status"], "flagged_conflict")
        self.assertNotIn("adaption_triage", upload)
        self.assertEqual(secondary.call_count, 3)
        self.assertIn("capsule 1-0-0 OD", secondary.call_args_list[0].kwargs["json"]["messages"][0]["content"])
        prompt = secondary.call_args_list[1].kwargs["json"]["messages"][0]["content"]
        self.assertTrue(prompt.endswith("tablet 1-0-0 BD"))
        self.assertNotIn("Person Example", prompt)
        claim = {"rx_id": upload["rx_id"], "claim_token": upload["claim_token"]}
        result = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.headers["cache-control"], "no-store")
        rows = result.json()["medicines"]
        self.assertEqual([row["row_number"] for row in rows], [1, 2, 3])
        self.assertEqual([row["requires_blind_entry"] for row in rows], [False, True, True])
        self.assertEqual(rows[0]["adaption_triage"], {"status": "classified", "label": VALID, "reason": "FIXED_DAILY"})
        self.assertEqual(rows[0]["raw_pattern"], "1-0-0")
        self.assertEqual(rows[1]["adaption_triage"], {"status": "classified", "label": VALID, "reason": None})
        self.assertIn("CONFLICT_DETECTED", rows[1]["triage_flags"])
        self.assertEqual(rows[2]["adaption_triage"],
                         {"status": "classified", "label": CONFLICT, "reason": "CONTRADICTORY_DIRECTIONS"})
        self.assertIn("SECONDARY_CONFLICT_DETECTED", rows[2]["triage_flags"])
        for row in rows[1:]:
            self.assertFalse({"raw_pattern", "raw_frequency", "raw_instructions", "food_rule", "duration_days"} & row.keys())
        repeated = self.client.post("/api/pharmacist/claim", json=claim, headers=self.headers)
        self.assertEqual(repeated.json(), result.json())
