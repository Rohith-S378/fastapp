# MAATRA API contracts

This document defines the HTTP contract shared by the backend and frontend. The first endpoint is prescription status polling.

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
  "upload_status": "flagged_conflict",
  "is_handwritten": true,
  "medicines": [
    {
      "name": "Dolo 650",
      "brand": "Dolo 650",
      "strength": "650 mg",
      "form": "tablet",
      "raw_pattern": "1-0-1",
      "raw_frequency": "BD",
      "raw_instructions": null,
      "food_rule": "after food",
      "duration_days": 5,
      "bounding_boxes": [],
      "catalog_id": "drug_01",
      "crop_base64": "base64-encoded-jpeg-crop",
      "triage_flags": ["CONFLICT_DETECTED"],
      "requires_blind_entry": true
    }
  ]
}
```

Each medicine row includes the extracted evidence, an optional base64 JPEG crop, deterministic triage flags, and whether the row requires blind entry. The response must not imply approval; pharmacist verification and approval are separate steps.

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
