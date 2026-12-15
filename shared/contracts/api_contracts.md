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

## Upload and QR handoff

After consent, a successful `POST /api/rx/upload` returns a prescription ID and claim token even when the image needs review. The patient QR encodes those two values. The patient workflow stays in `pending_review` until a pharmacist approves or rejects the claim.

Upload status distinguishes `success`, `flagged_conflict`, `flagged_out_of_scope`, and `needs_manual_review`. The last state covers images the extractor could not recognize or read. A file that cannot be decoded as a supported image still returns HTTP 422.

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
  "claim_token": "use-the-claim-token-returned-by-upload"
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
      "triage_flags": ["CONFLICT_DETECTED", "SECONDARY_CONFLICT_DETECTED"],
      "adaption_triage": {
        "status": "classified",
        "label": "CONFLICT_DETECTED",
        "reason": "CONTRADICTORY_DIRECTIONS"
      },
      "requires_blind_entry": true
    }
  ]
}
```

Each medicine row includes its original 1-based `row_number`, an optional base64 JPEG crop, safety flags, and whether blind entry is required. Keep that row number when sorting the portal and submitting a review. Clean printed rows include `raw_pattern`, `raw_frequency`, `food_rule`, and `duration_days` and may carry nulls. On blind-entry rows those keys are absent, including when underlying values are null. Free-text OCR instructions are excluded from every claim response.

Document-level reasons appear in `review_flags`. If no rows could be extracted or a crop is missing, `review_image_base64` supplies a resized copy of the uploaded photo to the authenticated reviewer. A manual review can contain an empty `medicines` array. Unsupported medicines and unresolved flags block signing while leaving the rejection action available.

Every row also has `adaption_triage`. For `classified`, `label` is the actual provider label and `reason` is the provider's reason code or `null` if the model returned only a label or supplied an invalid reason. For `not_configured`, `unavailable`, and `not_recorded` (old uploads), both `label` and `reason` are `null`. Display the classifier result separately from `triage_flags`. A `VALID_IN_SCOPE` classifier result leaves all deterministic flags in effect. The [review schema](pharmacist_review.json) lists the supported reason codes.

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

## `GET /api/pharmacist/catalogue/{catalog_id}/reference`

Send the pharmacist bearer key. The response contains the catalogue ID, source links, reference scope, optional formulation note and optional label dosing. Gemini reads the linked references and can return a summary of uses, precautions and side effects. If Gemini cannot read the references or return a usable summary, the API still returns the sources and any verified product label dosing.

The request uses only the catalogue ID. The lookup sends no prescription fields, images or reviewer credentials to Gemini. The reference does not enter the approval payload or signed plan. Numeric dosing is shown only from the curated label for the exact product. Ingredient references and uncertain formulations provide sources for independent review.

## `POST /api/pharmacist/catalogue/search`

Send the pharmacist bearer key and a JSON body with a `name` field. This local search returns up to eight name prefix matches from the India medicines CSV, with the recorded composition, manufacturer and pack size. Results are for manual identification and do not become approval catalogue entries.

## `POST /api/pharmacist/approve`

Send the assigned reviewer's bearer key with the JSON body below. Confirm each original row once and submit its claim `row_number`. The order of the submitted rows can differ from the claim. Times use Asia/Kolkata. If the prescription uses a frequency abbreviation without a numeric dose pattern, each slot needs an explicit pill quantity.

```json
{
  "rx_id": "e27653ad-0123-4cde-8abc-1234567890ab",
  "claim_token": "use-the-claim-token-returned-by-upload",
  "action": "approved",
  "medicine_count": 1,
  "medicines": [
    {
      "row_number": 1,
      "catalog_id": "drug_01",
      "frequency": "1-0-1",
      "food_rule": "after_food",
      "duration_days": 5,
      "dispensed_quantity": 10,
      "confirmed": true,
      "high_risk": false,
      "slot_anchors": {
        "morning": {"scheduled_time": "08:30", "grace_minutes": 120},
        "night": {"scheduled_time": "20:30", "grace_minutes": 120}
      }
    }
  ]
}
```

The default `action` is `approved`. The full [request schema](pharmacist_review.json) defines the accepted fields.

Successful approval returns HTTP 200 with `status: "approved"`, `raw_payload`, `signature`, and a `surplus` array. Each surplus entry carries `row_number`, `required`, and `dispensed`. A frequency, duration, or recorded food-rule mismatch, a shortage, or a blocking safety flag returns HTTP 400 with a `detail` message. Mismatch messages identify the affected row without returning the withheld OCR value. The claim stays open for correction and no plan is signed. Invalid request types or missing required fields return HTTP 422. An identical retry by the signing reviewer returns the stored result. A different approval submitted after signing returns HTTP 409.

For rejection or clarification, send the same bearer key and only `rx_id`, `claim_token`, and `action`. Use `"rejected"` or `"needs_clarification"`. Rejection closes the claim and returns HTTP 200 with `{"status":"rejected"}`. Patient status becomes `rejected` with `signed_plan: null`. Clarification returns its own status and keeps the patient in `pending_review` without a plan. The bearer key supplies the audit reviewer ID. The legacy `pharmacist_id` field has no effect on reviewer identity.

## Approved PDFs

`GET /api/rx/{rx_id}/pdf/card` and `GET /api/rx/{rx_id}/pdf/stickers` return `application/pdf` after the server verifies the stored signature. Supply the signing reviewer's bearer key. An unavailable or inaccessible approval returns HTTP 404. Both routes send `Cache-Control: no-store`.
