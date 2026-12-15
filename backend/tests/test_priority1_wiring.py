import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient
from PIL import Image
from io import BytesIO

db_fd, db_path = tempfile.mkstemp(suffix=".db")
os.close(db_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
# Generate a proper Ed25519 keypair for testing
os.environ["ED25519_PRIVATE_KEY_HEX"] = "0a1602124dc116d74efc278ecd8bcf139776f7d3ee1cdb85ee74e808798d7b5c"
os.environ["ED25519_PUBLIC_KEY_HEX"] = "13a6a552e172952b3e17d905986c220b4a9c520a466656ff2d03d7d137df2db2"

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.main import app
from backend.crypto.signer import generate_keypair, sign_raw_payload
from backend.app.db.audit import verify_audit_chain, get_audit_logs_for_rx
from backend.app.db.base import init_db
from backend.app.schemas.prescription import GeminiRxExtraction, MedicineExtraction, BoundingBox
from scripts.ai.triage_secondary import CONFLICT, VALID, triage_secondary

client = TestClient(app)

# Create a minimal valid JPEG for testing
def create_test_jpeg() -> bytes:
    img = Image.new('RGB', (100, 100), color='white')
    buf = BytesIO()
    img.save(buf, format='JPEG')
    return buf.getvalue()

# Create a proper mock extraction
def create_mock_extraction():
    return GeminiRxExtraction(
        is_prescription=True,
        is_handwritten=False,
        medicines=[
            MedicineExtraction(
                name="Dolo 650",
                brand="Dolo 650",
                strength="650mg",
                form="tablet",
                raw_pattern="1-0-1",
                raw_frequency="BD",
                raw_instructions="after food",
                food_rule="after food",
                duration_days=5,
                bounding_boxes=[BoundingBox(ymin=100, xmin=100, ymax=200, xmax=200)],
            )
        ],
    )

# Initialize DB before tests
init_db()


def test_full_mocked_flow():
    test_image = create_test_jpeg()
    with patch("backend.app.api.rx.extract_prescription") as mock_extract:
        mock_extract.return_value = create_mock_extraction()
        resp = client.post("/api/rx/upload", files={"file": ("test.jpg", test_image, "image/jpeg")}, data={"consent": "true"})
        assert resp.status_code == 200, resp.text
        upload = resp.json()
        rx_id = upload["rx_id"]
        claim_token = upload["claim_token"]

    resp = client.post("/api/pharmacist/claim", json={"rx_id": rx_id, "claim_token": claim_token})
    assert resp.status_code == 200
    claim = resp.json()

    approve_req = {
        "rx_id": rx_id,
        "claim_token": claim_token,
        "medicine_count": 1,
        "medicines": [{
            "row_number": 1,
            "catalog_id": "drug_01",
            "frequency": "BD",
            "food_rule": "after_food",
            "duration_days": 5,
            "dispensed_quantity": 10,
            "confirmed": True,
            "high_risk": False,
            "slot_anchors": {
                "morning": {"scheduled_time": "08:00", "grace_minutes": 120},
                "night": {"scheduled_time": "20:00", "grace_minutes": 120},
            },
        }],
        "action": "approved",
        "pharmacist_id": "test_pharmacist",
    }
    resp = client.post("/api/pharmacist/approve", json=approve_req)
    assert resp.status_code == 200, resp.text
    approve = resp.json()
    assert approve["status"] == "approved"
    assert approve["raw_payload"] is not None
    assert approve["signature"] is not None
    assert len(approve["signature"]) == 128

    resp = client.get(f"/api/rx/{rx_id}/status")
    assert resp.status_code == 200
    status = resp.json()
    assert status["status"] == "approved"
    assert status["raw_payload"] == approve["raw_payload"]
    assert status["signature"] == approve["signature"]

    raw_bytes = approve["raw_payload"].encode("utf-8")
    sig_bytes = bytes.fromhex(approve["signature"])
    public_hex = os.environ["ED25519_PUBLIC_KEY_HEX"]
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
    key.verify(sig_bytes, raw_bytes)

    with pytest.raises(InvalidSignature):
        key.verify(sig_bytes, raw_bytes + b" ")


def test_hard_blocks():
    test_image = create_test_jpeg()
    with patch("backend.app.api.rx.extract_prescription") as mock_extract:
        mock_extract.return_value = create_mock_extraction()
        resp = client.post("/api/rx/upload", files={"file": ("test.jpg", test_image, "image/jpeg")}, data={"consent": "true"})
        assert resp.status_code == 200, resp.text
        rx_id = resp.json()["rx_id"]
        claim_token = resp.json()["claim_token"]

    client.post("/api/pharmacist/claim", json={"rx_id": rx_id, "claim_token": claim_token})

    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 2,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}}}],
        "action": "approved", "pharmacist_id": "p1"
    })
    assert resp.status_code == 400, resp.text

    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 5, "confirmed": True, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}, "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}],
        "action": "approved", "pharmacist_id": "p1"
    })
    assert resp.status_code == 400, resp.text
    assert "shortage" in resp.text.lower()

    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 15, "confirmed": True, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}, "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}],
        "action": "approved", "pharmacist_id": "p1"
    })
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["surplus_notes"]) > 0

    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 10, "confirmed": False, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}, "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}],
        "action": "approved", "pharmacist_id": "p1"
    })
    assert resp.status_code == 422, resp.text


def test_rejection_flow():
    test_image = create_test_jpeg()
    with patch("backend.app.api.rx.extract_prescription") as mock_extract:
        mock_extract.return_value = create_mock_extraction()
        resp = client.post("/api/rx/upload", files={"file": ("test.jpg", test_image, "image/jpeg")}, data={"consent": "true"})
        assert resp.status_code == 200, resp.text
        rx_id = resp.json()["rx_id"]
        claim_token = resp.json()["claim_token"]

    client.post("/api/pharmacist/claim", json={"rx_id": rx_id, "claim_token": claim_token})

    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}, "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}],
        "action": "rejected", "pharmacist_id": "p1"
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"

    resp = client.get(f"/api/rx/{rx_id}/status")
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"


def test_audit_chain():
    assert verify_audit_chain() == True
    logs = get_audit_logs_for_rx("nonexistent")
    assert logs == []


def test_secondary_triage_escalation_only():
    from backend.app.safety_gate.validator import validate_medicine
    from backend.app.schemas.prescription import MedicineExtraction

    row = MedicineExtraction(
        name="Test", brand="Test", strength="100mg", form="tablet",
        raw_pattern="1-0-1", raw_frequency="OD", raw_instructions="", food_rule="after food", duration_days=5
    )
    _, flags = validate_medicine(row)
    assert "CONFLICT_DETECTED" in flags


def test_pdf_routes():
    test_image = create_test_jpeg()
    with patch("backend.app.api.rx.extract_prescription") as mock_extract:
        mock_extract.return_value = create_mock_extraction()
        resp = client.post("/api/rx/upload", files={"file": ("test.jpg", test_image, "image/jpeg")}, data={"consent": "true"})
        assert resp.status_code == 200, resp.text
        rx_id = resp.json()["rx_id"]
        claim_token = resp.json()["claim_token"]

    client.post("/api/pharmacist/claim", json={"rx_id": rx_id, "claim_token": claim_token})
    resp = client.post("/api/pharmacist/approve", json={
        "rx_id": rx_id, "claim_token": claim_token, "medicine_count": 1,
        "medicines": [{"row_number": 1, "catalog_id": "drug_01", "frequency": "BD", "food_rule": "after_food", "duration_days": 5, "dispensed_quantity": 10, "confirmed": True, "high_risk": False, "slot_anchors": {"morning": {"scheduled_time": "08:00", "grace_minutes": 120}, "night": {"scheduled_time": "20:00", "grace_minutes": 120}}}],
        "action": "approved", "pharmacist_id": "p1"
    })
    assert resp.status_code == 200, resp.text

    resp = client.get(f"/api/rx/{rx_id}/pdf/card", headers={"Authorization": "test"})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")

    resp = client.get(f"/api/rx/{rx_id}/pdf/stickers", headers={"Authorization": "test"})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")

    resp = client.get(f"/api/rx/{rx_id}/pdf/card")
    assert resp.status_code == 403

    resp = client.get(f"/api/rx/nonexistent/pdf/card", headers={"Authorization": "test"})
    assert resp.status_code == 404