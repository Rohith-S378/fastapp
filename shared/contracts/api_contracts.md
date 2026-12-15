# MAATRA API contracts

This document defines the HTTP contract shared by the backend and frontend for prescription status polling and pharmacist review.

## `GET /api/rx/{rx_id}/status`

Returns the current patient-facing status of a prescription. When a plan has been approved and signed, the response includes the signed plan.

### Access

The prototype uses the unguessable `rx_id` returned by upload to locate the record. Do not include patient identifiers, claim tokens, prescription crops, or raw extracted text in this response. A production deployment must add patient authentication or an equivalent access control before exposing medication plans.

### Path parameter

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| `rx_id` | UUID string | Yes | Prescription ID returned by `POST /api/rx/upload`. |

### Success response — `200 OK`

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "status": "pending_review",
  "signed_plan": null
}
```

`status` is one of:

- `pending_review`: awaiting pharmacist review or approval.
- `rejected`: rejected; no patient plan is available.
- `signed`: pharmacist-approved plan has been signed and is ready for patient verification.

For `signed`, `signed_plan` contains the approved plan payload and its Ed25519 signature. The patient client must verify the signature over the exact payload bytes before parsing or trusting the plan. For `pending_review` and `rejected`, `signed_plan` is `null`.

### Error responses

| Status | Meaning |
| --- | --- |
| `404 Not Found` | No prescription exists for the supplied ID. |
| `422 Unprocessable Entity` | `rx_id` is not a valid UUID. |
| `503 Service Unavailable` | Prescription status storage is unavailable. |

Errors use FastAPI's standard response shape:

```json
{
  "detail": "Prescription not found"
}
```

### Response headers

- `Cache-Control: no-store` so prescription status and signed plans are not cached by browsers or intermediaries.

### Validation and behavior

- This endpoint is read-only and must not change prescription state.
- A plan is returned only after pharmacist approval and successful signing.
- Blocked or rejected prescriptions must never be represented as `signed`.
- Do not return the pharmacist claim token or unapproved extraction content.

## `POST /api/pharmacist/claim`

Validates the claim token issued with the upload response and returns the stored prescription evidence for pharmacist review. The same valid token may retry the request after a network failure; the transition to `pharmacist_claimed` is idempotent.

### Access

The prototype uses the claim token as a bearer credential. It does not authenticate a pharmacist or verify professional credentials. Do not log or return the token. Production deployment must add pharmacist authentication and authorization.

### Request

- Content type: `application/json`
- No query parameters.

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "claim_token": "token-returned-by-prescription-upload"
}
```

`rx_id` must be a UUID. `claim_token` must be the token returned by `POST /api/rx/upload` for this prescription.

### Success response — `200 OK`

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "status": "claimed",
  "upload_status": "success",
  "is_handwritten": true,
  "medicines": [
    {
      "row_number": 1,
      "name": "Dolo 650",
      "brand": "Dolo 650",
      "strength": "650 mg",
      "form": "tablet",
      "bounding_boxes": [],
      "catalog_id": "drug_01",
      "crop_base64": "base64-encoded-jpeg-crop",
      "triage_flags": [],
      "requires_blind_entry": true
    }
  ]
}
```

Each medicine row includes a stable one-based `row_number`, an optional base64 JPEG crop, triage flags, and whether the row requires blind entry. For blind-entry rows, the response omits `raw_pattern`, `raw_frequency`, `raw_instructions`, `food_rule`, and `duration_days` entirely; the pharmacist enters these from the crop without seeing the extracted values. The response does not imply approval; pharmacist verification and approval are separate steps.

### Error responses

| Status | Meaning |
| --- | --- |
| `403 Forbidden` | Claim token is invalid for this prescription. |
| `404 Not Found` | No prescription exists for the supplied ID. |
| `409 Conflict` | The prescription is rejected, signed, or otherwise unavailable for claim. |
| `422 Unprocessable Entity` | Request body, UUID, or token format is invalid. |
| `503 Service Unavailable` | Claim storage is unavailable or stored review data is incomplete. |

Errors use FastAPI's standard `{"detail": "..."}` response shape.

### Response headers and behavior

- `Cache-Control: no-store` because the response contains prescription information and image crops.
- A successful claim changes `pending_review` to `pharmacist_claimed`.
- Repeating the request with the same valid token returns the same review evidence.
- Rejected prescriptions cannot be claimed.
- The endpoint does not approve, alter, or sign a medication plan.

## `POST /api/pharmacist/approve`

Validates the pharmacist's row confirmations and schedule, checks the claim token and workflow state, signs the approved plan, then atomically stores the signed plan and changes the prescription status to `signed`.

### Access

The prototype uses the upload claim token as a bearer credential. It does not authenticate a pharmacist or verify professional credentials. Production deployment must add pharmacist authentication and authorization. Do not log or return the token.

### Request

- Content type: `application/json`
- No query parameters.
- Submit every claimed medicine row exactly once. `medicine_count` must equal both the submitted row count and the stored source row count.
- `row_number` is the one-based row number returned by the claim endpoint.
- `confirmed` must be `true` for every row.
- `slot_anchors` maps each prescribed daily dose to a time and includes the number of tablets or capsules taken at that time. Supported slot quantities are 1 or 2.
- Frequency and anchors must agree (OD: one, BD: two, TDS: three, HS: bedtime). Where extraction provided a schedule, frequency, food direction, and duration must match it, including on blind-entry rows; the endpoint compares against stored extraction without returning those values to the pharmacist.
- Only in-scope tablet and capsule catalog entries can be approved. Rows with blocking triage flags, conflicts, out-of-scope schedules, missing crops, or a catalog mismatch are rejected.
- Dispensed quantity must cover `duration_days × sum(slot quantity)`. A surplus is returned as an informational quantity note.

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "claim_token": "token-returned-by-prescription-upload",
  "medicine_count": 1,
  "medicines": [
    {
      "row_number": 1,
      "catalog_id": "drug_01",
      "frequency": "BD",
      "food_rule": "after_food",
      "duration_days": 5,
      "dispensed_quantity": 10,
      "confirmed": true,
      "high_risk": false,
      "slot_anchors": {
        "morning": {"scheduled_time": "08:30", "grace_minutes": 120, "quantity": 1},
        "night": {"scheduled_time": "20:30", "grace_minutes": 120, "quantity": 1}
      }
    }
  ]
}
```

### Success response — `200 OK`

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "status": "signed",
  "signed_plan": {
    "raw_payload": "{\"issued_at\":\"2026-12-15T10:00:00Z\",\"medicines\":[{\"dispensed_quantity\":10,\"duration_days\":5,\"form\":\"tablet\",\"high_risk\":false,\"identity_id\":\"blue_circle\",\"med_id\":\"med_01\",\"slots\":[{\"audio_clip_ids\":[\"slot_morning\",\"id_blue_circle\",\"qty_1_tablet\",\"food_after\"],\"food_rule\":\"after_food\",\"grace_minutes\":120,\"quantity\":1,\"scheduled_time\":\"08:30\",\"time_slot\":\"morning\"},{\"audio_clip_ids\":[\"slot_night\",\"id_blue_circle\",\"qty_1_tablet\",\"food_after\"],\"food_rule\":\"after_food\",\"grace_minutes\":120,\"quantity\":1,\"scheduled_time\":\"20:30\",\"time_slot\":\"night\"}]}],\"patient_id\":\"e27653ad-0123-4cde-8abc-1234567890ab\",\"plan_id\":\"9bbd6757-e34c-4cf8-9468-8e85c6c35cb3\"}",
    "signature": "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
  },
  "quantity_notes": []
}
```

`raw_payload` is the exact compact JSON string whose UTF-8 bytes were signed with Ed25519. The plan omits patient-identifying details; because the current upload flow has no patient ID, `patient_id` is the opaque prescription UUID. Clients must verify the signature over the exact payload bytes before parsing or trusting it. `GET /api/rx/{rx_id}/status` returns this same signed envelope once approval is complete.

The all-zero signature above is only a shape placeholder; it is not a valid signature.

### Error responses

| Status | Meaning |
| --- | --- |
| `403 Forbidden` | Claim token is invalid for this prescription. |
| `404 Not Found` | No prescription exists for the supplied ID. |
| `409 Conflict` | Prescription has not been claimed or is not in an approvable state. |
| `422 Unprocessable Entity` | Request schema, row confirmation, medicine count, schedule, quantity, or safety validation failed. |
| `503 Service Unavailable` | Approval storage or signing key is unavailable, or stored approval data is invalid. |

### Response headers and behavior

- `Cache-Control: no-store` because the response contains a signed medication plan.
- The plan signature covers the serialized `raw_payload` bytes. The signature is outside the payload.
- The transition from `pharmacist_claimed` to `signed` and storing the plan happen in one database transaction.
- Repeating a completed approval request with the same valid claim token returns the stored approval result; it does not create or sign another plan.
- The claim token is retained to support safe response retries. It cannot change a signed plan.
