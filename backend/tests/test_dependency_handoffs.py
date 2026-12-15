import csv
import json
import os
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from backend.app.extraction.gemini_client import ExtractionFailed, extract_prescription
from backend.crypto.signer import generate_keypair, sign_raw_payload
from backend.print.routes import ApprovedPrintData, print_router
from scripts.ai.maatra_triage import generate
from scripts.ai.triage_secondary import CONFLICT, VALID, classify_secondary, triage_secondary


ROOT = Path(__file__).resolve().parents[2]


class DependencyHandoffsTest(unittest.TestCase):
    def test_gemini_uses_simpler_provider_schema_and_enforces_local_bounds(self):
        with (patch.dict(os.environ, GEMINI_API_KEY="test-key"),
              patch("backend.app.extraction.gemini_client.genai.Client") as factory):
            generate = factory.return_value.__enter__.return_value.models.generate_content
            generate.return_value.text = json.dumps({
                "is_prescription": True, "is_handwritten": True, "medicines": [{
                    "duration_days": 0, "bounding_boxes": [{"xmin": 0, "ymin": 0, "xmax": 1001, "ymax": 50}],
                }],
            })
            with self.assertRaises(ExtractionFailed) as raised:
                extract_prescription(b"synthetic JPEG")
            schema = generate.call_args.kwargs["config"].response_json_schema
            self.assertNotIn("maxItems", schema["properties"]["medicines"])
            self.assertNotIn("maximum", schema["$defs"]["BoundingBox"]["properties"]["xmax"])
            self.assertEqual(schema["$defs"]["BoundingBox"]["properties"]["xmax"]["type"], "integer")
            errors = raised.exception.__cause__.errors(include_input=False)
            self.assertEqual({error["loc"] for error in errors}, {
                ("medicines", 0, "duration_days"), ("medicines", 0, "bounding_boxes", 0, "xmax"),
            })

    def test_signer_rejects_tampered_bytes_and_mismatched_keys(self):
        private, public = generate_keypair()
        payload = '{"message":"தமிழ்"}'.encode()
        with patch.dict(os.environ, ED25519_PRIVATE_KEY_HEX=private, ED25519_PUBLIC_KEY_HEX=public):
            signature = bytes.fromhex(sign_raw_payload(payload))
            key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public))
            key.verify(signature, payload)
            with self.assertRaises(InvalidSignature):
                key.verify(signature, payload + b" ")
        with patch.dict(os.environ, ED25519_PRIVATE_KEY_HEX=private, ED25519_PUBLIC_KEY_HEX="00" * 32):
            with self.assertRaises(ValueError):
                sign_raw_payload(payload)

    def test_print_routes_require_authorized_approval(self):
        plan = json.loads((ROOT / "shared/mocks/mock_clean_approved_plan.json").read_text(encoding="utf-8"))

        def load_approval(rx_id: str, authorization: str = Header(default="")) -> ApprovedPrintData:
            if authorization != "verified-pharmacist":
                raise HTTPException(403)
            if rx_id != "approved-example":
                raise HTTPException(404)
            return ApprovedPrintData(plan, {"med_01": ("Dolo 650", "650 mg"), "med_02": ("Pan-D", "40 mg/30 mg")})

        app = FastAPI()
        app.include_router(print_router(load_approval))
        with TestClient(app) as client:
            for kind in ("card", "stickers"):
                url = f"/api/rx/approved-example/pdf/{kind}"
                self.assertEqual(client.get(url).status_code, 403)
                headers = {"Authorization": "verified-pharmacist"}
                self.assertEqual(client.get(f"/api/rx/pending-example/pdf/{kind}", headers=headers).status_code, 404)
                result = client.get(url, headers=headers)
                self.assertEqual(result.status_code, 200, result.text if result.status_code != 200 else "")
                self.assertEqual(result.headers["cache-control"], "no-store")
                self.assertEqual(result.headers["content-type"], "application/pdf")
                self.assertTrue(result.content.startswith(b"%PDF-"))
            plan["medicines"][0]["slots"][0]["quantity"] = 9
            self.assertEqual(client.get("/api/rx/approved-example/pdf/card", headers=headers).status_code, 422)

    def test_secondary_model_can_only_add_flags(self):
        response = {"choices": [{"message": {"content": CONFLICT}}]}
        with patch.dict(os.environ, MAATRA_TRIAGE_BACKEND="adaption",
                        ADAPTION_TRIAGE_ENDPOINT="http://127.0.0.1:8080/v1/chat/completions",
                        ADAPTION_TRIAGE_MODEL="synthetic-demo"), patch("scripts.ai.triage_secondary.httpx.post") as post:
            post.return_value.json.return_value = response
            self.assertEqual(triage_secondary("synthetic conflict"), ("SECONDARY_CONFLICT_DETECTED",))
            response["choices"][0]["message"]["content"] = VALID
            self.assertEqual(triage_secondary("synthetic in-scope line"), ())
            response["choices"][0]["message"]["content"] = '{"label":"CONFLICT_DETECTED","reason":"Repeat 1-0-1"}'
            self.assertEqual(classify_secondary("synthetic unsafe reason").model_dump(),
                             {"status": "classified", "label": CONFLICT, "reason": None})
            response["choices"] = []
            self.assertEqual(triage_secondary("synthetic unreadable line"), ("SECONDARY_TRIAGE_UNAVAILABLE",))
            self.assertEqual(
                classify_secondary("synthetic missing response").model_dump(),
                {"status": "unavailable", "label": None, "reason": None},
            )
        with patch.dict(os.environ, ADAPTION_TRIAGE_ENDPOINT="", ADAPTION_TRIAGE_MODEL=""):
            self.assertEqual(
                classify_secondary("synthetic unconfigured response").model_dump(),
                {"status": "not_configured", "label": None, "reason": None},
            )

    def test_dataset_splits_are_balanced_and_disjoint(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            generate(path)
            texts = []
            for filename, expected in (("train.csv", 400), ("held-out.csv", 100)):
                with (path / filename).open(encoding="utf-8", newline="") as source:
                    rows = list(csv.DictReader(source))
                self.assertEqual(sorted(Counter(row["response"] for row in rows).values()), [expected] * 3)
                texts.append({row["text"] for row in rows})
                self.assertEqual(len(texts[-1]), len(rows))
            self.assertFalse(texts[0] & texts[1])
