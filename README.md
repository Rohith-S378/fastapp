# MAATRA

MAATRA is a safety-gated, zero-text medication routine system for Indian prescriptions: it turns a photographed Rx into a cryptographically signed, pictogram-and-audio-only routine that patients follow without reading, and that pharmacists review, triage, and print.

Pipeline: upload → Gemini Vision extraction → Indian-notation safety gate → Ed25519-signed plan → zero-text patient PWA (pictograms + offline audio) → pharmacist review portal → ReportLab sticker-sheet / zero-text paper-card print.

## Repository backbone

`backend/app/` contains the FastAPI prescription upload flow. `shared/` holds the API contract, drug catalogue, identity and audio mappings, and mock responses.

## Team ownership

Five tracks, eight owned folders:

| Team track | Folders owned |
| --- | --- |
| Track 1 — Shared data | `shared/` |
| Track 2 — Safety-gated backend | `backend/main.py`, `backend/app/`, `backend/crypto/` |
| Track 3 — Print pipeline | `backend/print/` |
| Track 4 — Frontend surfaces | `frontend/src/patient/`, `frontend/src/pharmacist/` |
| Track 5 — AI, assets & docs | `scripts/ai/`, `assets/` |

## Raghul's backend checklist

In each backend checkpoint PR, update this checklist and tick the items delivered by that PR. Tick verification items after running the corresponding checks.

### Hour 2.5 — Prescription upload

- [x] Set up FastAPI, backend dependencies, CORS, and `GET /health`.
- [x] Add structured Gemini extraction and in-memory JPEG crops for medicine rows.
- [x] Add deterministic checks for notation conflicts, unsupported prescriptions, and drug catalogue matches.
- [x] Implement consent-gated `POST /api/rx/upload` and store intake records in SQLite.
- [x] Verify clean, conflicting, and unsupported uploads locally with mocked Gemini.
- [ ] Verify live Gemini uploads with `rx_clean_pass.jpg` and `rx_conflict_refusal.jpg`.

### Hours 4.5–6 — Pharmacist review and approval

- [ ] Add `GET /api/rx/{rx_id}/status` for pending, rejected, and signed approved plans.
- [ ] Add `POST /api/pharmacist/claim` with token validation, crops, flags, and blind-entry metadata.
- [ ] Add `POST /api/pharmacist/approve` with medicine count, blind-entry matching, quantity checks, and row confirmations.
- [ ] Assign medicine identities and audio clips, and integrate Rohith's Ed25519 signer.
- [ ] Record pharmacist approvals in an append-only, hash-chained SQLite audit log.

### Integration before code freeze

- [ ] Connect Sharvesh's secondary classifier so it can add escalation flags while preserving deterministic blocks.
- [ ] Mount Yogesh's card and sticker PDF routes.
- [ ] Verify the live upload, pharmacist review, approval, and signed plan handoff with the frontend team.
