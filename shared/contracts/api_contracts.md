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

Validates the claim token from the upload response and returns prescription evidence for pharmacist review. The reviewer who claimed the prescription may retry with the same token after a network failure.

### Access

Send `Authorization: Bearer <reviewer-key>` in addition to the claim token in the request body. The server maps the key to a reviewer ID through `MAATRA_PHARMACIST_KEYS` and assigns that reviewer to the claim. Deployers provision keys for reviewers whose professional credentials they have verified. Keep both credentials out of logs and responses.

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
      "row_number": 1,
      "name": "Dolo 650",
      "brand": "Dolo 650",
      "catalog_id": "drug_01",
      "crop_base64": "base64-encoded-jpeg-crop",
      "triage_flags": ["CONFLICT_DETECTED"],
      "requires_blind_entry": true
    }
  ]
}
```

Each medicine row includes its source row number, an optional base64 JPEG crop, safety flags, and whether blind entry is required. For clean printed rows the API can also return `raw_pattern`, `raw_frequency`, `food_rule`, and `duration_days`. These fields are omitted for blind-entry rows.

### Error responses

| Status | Meaning |
| --- | --- |
| `401 Unauthorized` | Reviewer key is missing or invalid. |
| `403 Forbidden` | The claim token is invalid or another reviewer owns the claim. |
| `404 Not Found` | No prescription exists for the supplied ID. |
| `409 Conflict` | The prescription is rejected, signed, or otherwise unavailable for claim. |
| `422 Unprocessable Entity` | Request body, UUID, or token format is invalid. |
| `503 Service Unavailable` | Reviewer access or claim storage is unavailable, or stored review data is incomplete. |

Errors use FastAPI's standard `{"detail": "..."}` response shape.

### Response headers and behavior

- `Cache-Control: no-store` because the response contains prescription information and image crops.
- A successful claim changes `pending_review` to `pharmacist_claimed`.
- Repeating the request as the same reviewer with the same valid token returns the same review evidence until approval.
- Rejected prescriptions cannot be claimed.
- The endpoint does not approve, alter, or sign a medication plan.

## `POST /api/pharmacist/approve`

Send the assigned reviewer's bearer key with the JSON body defined by [ApproveRequest](pharmacist_review.json). Confirm every original row and include the medicine count, verified catalogue IDs, dispensing quantities, and schedule anchors. Times use Asia/Kolkata. If the prescription uses a frequency abbreviation without a numeric dose pattern, each slot also needs an explicit pill quantity.

Successful approval returns HTTP 200 with `status: "approved"`, `raw_payload`, `signature`, and a `surplus` array. Each surplus entry carries `row_number`, `required`, and `dispensed`. Shortages, unresolved safety flags, and discrepancies return HTTP 400. An identical retry by the signing reviewer returns the stored result. A different approval submitted after signing returns HTTP 409. The patient status endpoint exposes the signed envelope once the approval transaction completes.

The assigned reviewer can also submit `action: "rejected"` or `action: "needs_clarification"`. These decisions return their status without an envelope. The patient sees `rejected` or `pending_review`, respectively. The bearer key supplies the audit reviewer ID. The legacy `pharmacist_id` field has no effect on reviewer identity.

## Approved PDFs

`GET /api/rx/{rx_id}/pdf/card` and `GET /api/rx/{rx_id}/pdf/stickers` return `application/pdf` after the server verifies the stored signature. Supply the signing reviewer's bearer key. An unavailable or inaccessible approval returns HTTP 404. Both routes send `Cache-Control: no-store`.
