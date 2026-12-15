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
