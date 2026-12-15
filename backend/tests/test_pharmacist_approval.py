import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient

from backend.app.db.base import get_upload_status, save_upload
from backend.app.safety_gate.validator import catalog
from backend.crypto.signer import generate_keypair
from backend.main import app


class PharmacistApprovalApiTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        database_path = Path(self.temporary_directory.name) / "approval.sqlite3"
        self.database_environment = patch.dict(
            os.environ,
            DATABASE_URL=f"sqlite:///{database_path.as_posix()}",
        )
        self.database_environment.start()
        self.addCleanup(self.database_environment.stop)
        self.client = TestClient(app)
        self.private_key, self.public_key = generate_keypair()

    def create_pending_prescription(self, *, triage_flags=None):
        drug = catalog()[0]
        review_data = {
            "upload_status": "success",
            "is_handwritten": True,
            "medicines": [
                {
                    "name": drug["brand_name"],
                    "brand": drug["brand_name"],
                    "strength": drug["strength"],
                    "form": drug["form"],
                    "raw_pattern": "1-0-1",
                    "raw_frequency": "BD",
                    "raw_instructions": "after food",
                    "food_rule": "after food",
                    "duration_days": 5,
                    "bounding_boxes": [],
                    "catalog_id": drug["id"],
                    "crop_base64": "dGVzdC1jcm9w",
                    "triage_flags": triage_flags or [],
                    "requires_blind_entry": True,
                }
            ],
        }
        return (*save_upload("pending_review", review_data), drug)

    def approval_body(self, rx_id, claim_token, *, dispensed_quantity=10, confirmed=True):
        drug = catalog()[0]
        return {
            "rx_id": rx_id,
            "claim_token": claim_token,
            "medicine_count": 1,
            "medicines": [
                {
                    "row_number": 1,
                    "catalog_id": drug["id"],
                    "frequency": "BD",
                    "food_rule": "after_food",
                    "duration_days": 5,
                    "dispensed_quantity": dispensed_quantity,
                    "confirmed": confirmed,
                    "high_risk": bool(drug["default_high_risk"]),
                    "slot_anchors": {
                        "morning": {
                            "scheduled_time": "08:30",
                            "grace_minutes": 120,
                            "quantity": 1,
                        },
                        "night": {
                            "scheduled_time": "20:30",
                            "grace_minutes": 120,
                            "quantity": 1,
                        },
                    },
                }
            ],
        }

    def claim(self, rx_id, claim_token):
        return self.client.post(
            "/api/pharmacist/claim",
            json={"rx_id": rx_id, "claim_token": claim_token},
        )

    def test_claim_redacts_blind_fields_and_approval_signs_atomically(self):
        rx_id, claim_token, _ = self.create_pending_prescription()

        unclaimed = self.client.post(
            "/api/pharmacist/approve",
            json=self.approval_body(rx_id, claim_token),
        )
        self.assertEqual(unclaimed.status_code, 409, unclaimed.text)

        claimed = self.claim(rx_id, claim_token)
        self.assertEqual(claimed.status_code, 200, claimed.text)
        row = claimed.json()["medicines"][0]
        self.assertEqual(row["row_number"], 1)
        self.assertEqual(row["crop_base64"], "dGVzdC1jcm9w")
        for field in (
            "raw_pattern",
            "raw_frequency",
            "raw_instructions",
            "food_rule",
            "duration_days",
        ):
            self.assertNotIn(field, row)
        self.assertEqual(claimed.headers["cache-control"], "no-store")

        with patch.dict(
            os.environ,
            ED25519_PRIVATE_KEY_HEX=self.private_key,
            ED25519_PUBLIC_KEY_HEX=self.public_key,
        ):
            too_few = self.client.post(
                "/api/pharmacist/approve",
                json=self.approval_body(rx_id, claim_token, dispensed_quantity=9),
            )
            self.assertEqual(too_few.status_code, 422, too_few.text)

            approved = self.client.post(
                "/api/pharmacist/approve",
                json=self.approval_body(rx_id, claim_token),
            )
            self.assertEqual(approved.status_code, 200, approved.text)
            self.assertEqual(approved.headers["cache-control"], "no-store")
            envelope = approved.json()["signed_plan"]
            payload_bytes = envelope["raw_payload"].encode("utf-8")
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public_key)).verify(
                bytes.fromhex(envelope["signature"]),
                payload_bytes,
            )
            payload = json.loads(envelope["raw_payload"])
            self.assertEqual(payload["patient_id"], rx_id)
            self.assertEqual(payload["medicines"][0]["dispensed_quantity"], 10)
            self.assertEqual(
                [slot["quantity"] for slot in payload["medicines"][0]["slots"]],
                [1, 1],
            )

            retry = self.client.post(
                "/api/pharmacist/approve",
                json=self.approval_body(rx_id, claim_token),
            )
            self.assertEqual(retry.status_code, 200, retry.text)
            self.assertEqual(retry.json(), approved.json())

            status = self.client.get(f"/api/rx/{rx_id}/status")
            self.assertEqual(status.status_code, 200, status.text)
            self.assertEqual(status.json()["status"], "signed")
            self.assertEqual(status.json()["signed_plan"], envelope)

        stored_status, stored_review = get_upload_status(rx_id)
        self.assertEqual(stored_status, "signed")
        self.assertEqual(stored_review["signed_plan"], envelope)

    def test_invalid_token_confirmation_and_blocking_flags_are_rejected(self):
        rx_id, claim_token, _ = self.create_pending_prescription()
        invalid_token = self.claim(rx_id, "x" * 43)
        self.assertEqual(invalid_token.status_code, 403, invalid_token.text)
        self.assertEqual(self.claim(rx_id, claim_token).status_code, 200)

        unconfirmed = self.client.post(
            "/api/pharmacist/approve",
            json=self.approval_body(rx_id, claim_token, confirmed=False),
        )
        self.assertEqual(unconfirmed.status_code, 422, unconfirmed.text)

        flagged_rx_id, flagged_token, _ = self.create_pending_prescription(
            triage_flags=["CONFLICT_DETECTED"]
        )
        self.assertEqual(self.claim(flagged_rx_id, flagged_token).status_code, 200)
        with patch.dict(
            os.environ,
            ED25519_PRIVATE_KEY_HEX=self.private_key,
            ED25519_PUBLIC_KEY_HEX=self.public_key,
        ):
            blocked = self.client.post(
                "/api/pharmacist/approve",
                json=self.approval_body(flagged_rx_id, flagged_token),
            )
        self.assertEqual(blocked.status_code, 422, blocked.text)

