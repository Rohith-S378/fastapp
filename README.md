# MAATRA

MAATRA is a safety-gated, zero-text medication routine system for Indian prescriptions: it turns a photographed Rx into a cryptographically signed, pictogram-and-audio-only routine that patients follow without reading, and that pharmacists review, triage, and print.

Pipeline: upload → Gemini Vision extraction → Indian-notation safety gate → pharmacist review → Ed25519 signing → zero-text patient PWA and PDF card and sticker exports.

## Repository backbone

`backend/app/` contains the FastAPI prescription upload flow. `shared/` holds the API contract, drug catalogue, identity and audio mappings, and mock responses.

## Run the shared frontend

```sh
cd frontend
npm ci
npm run dev
```

Open `/` for the patient language and camera screens or `/pharmacist` for the pharmacist portal. The frontend uses the live API by default. For live reviews, configure reviewer access keys and Ed25519 keys using the [mobile integration guide](docs/mobile-frontend-integration.md). To use synthetic data, set `VITE_USE_MOCKS=true` in `frontend/.env.local` and restart Vite. In mock mode, open either the clean approval or conflict example from the pharmacist claim screen.

The existing patient app uploads a consented photo, presents the claim QR, and polls for a signed routine. The pharmacist can scan the QR or enter the claim manually, check the medicine count and source evidence, and return a verified plan with a patient QR and two PDF downloads. The mock handoff uses a pre-signed sample and sample PDFs. Patient components and the offline dose engine remain under the ownership listed below.

Run `npm test` for the frontend unit tests. For the browser regression, install Chromium with `npx playwright install chromium`, build in mock mode, and serve it with `npm run preview -- --port 4331`. Run `npm run test:browser` in a second terminal. Set `MAATRA_QA_SCREENSHOTS` to save screenshots. See the [pharmacist verification notes](frontend/src/pharmacist/DESIGN.md#verification) for coverage and remaining device checks.

Append `?demo=true` to enable the demo clock. On the patient route in mock mode, choose a language and use the flask icon to load the signed sample routine. Its first dose is one simulated hour away. Use **+1 hour** to reach it. From the frontend directory, run `npm run build` and `npm run preview` to test the production service worker. See the [mobile integration checklist](docs/mobile-frontend-integration.md) for HTTPS, API routing, and Android testing.

## Team ownership

| Owner | Area | Files and folders |
| --- | --- | --- |
| Rohith S | Crypto, PWA setup, integration, regression, and demo | `backend/crypto/`, `backend/tests/`, `frontend/package.json`, `frontend/vite.config.*`, `frontend/src/shared/` |
| Raghul | FastAPI, Gemini extraction, safety gate, and SQLite | `backend/main.py`, `backend/requirements.txt`, `backend/app/` |
| Shyam Shivaji J | Patient PWA and offline dose engine | `frontend/src/patient/` |
| Sharvesh S | Pharmacist portal and Adaption classifier | `frontend/src/pharmacist/`, Adaption work in `scripts/ai/` |
| Yogesh Kumar | PDFs, demo images, and visual and audio QA | `backend/print/`, `assets/`, visual polish in `frontend/public/pictograms/`, `docs/` |

## Implementation checklist

In each checkpoint PR, tick the items it delivers in this README. Tick verification items after the corresponding checks pass.

See the [backend dependency handoffs](docs/backend-dependency-handoffs.md) for signing, pharmacist contracts, triage training, and PDF integration.
See the [shared local and Adaption classifier pipeline](scripts/ai/classifier_pipeline/README.md) for dataset validation, model training, evaluation, and inference commands.

### Shared foundation

- [x] Scaffold the repository and add `.env.example`. (#1)
- [x] Add the shared schema, 28-drug catalogue, identity and pictogram mappings, and clean, conflict, and tampered mocks. (#3)
- [x] Add 20 zero-text SVG pictograms, five color and shape strip SVGs, and the EN, TA, and HI audio manifest, generation script, and offline clips. (#3)

### Rohith S — Crypto, PWA setup, and integration

- [x] Bootstrap Vite, React, Tailwind, and React Router with patient `/` and pharmacist `/pharmacist` routes.
- [x] Configure the PWA service worker to precache pictograms and EN, TA, and HI audio for airplane mode.
- [x] Add `frontend/src/shared/api.js` with the six REST endpoints and the `VITE_USE_MOCKS` switch.
- [x] Add `demoClock.js` with `?demo=true` controls for time advance, repeat, and expiry.
- [x] Add the Ed25519 key generator and `sign_raw_payload()` using keys configured through the environment.
- [x] Verify the raw UTF-8 plan against the pinned public key before parsing JSON. Check that a one-byte edit fails verification.
- [x] Connect both frontends to FastAPI and turn off mock mode for live integration.
- [x] Add and run regression checks for conflict blocking, dispensed-quantity mismatch, signature tampering, acknowledgement-aware repeat, and zero-text screens.
- [x] Run the timed four-scene demo rehearsal with a 3.5-minute target. The local automated rehearsal was recorded.

### Raghul — FastAPI, Gemini extraction, safety gate, and SQLite

- [x] Set up FastAPI, backend dependencies, CORS, and `GET /health`.
- [x] Add structured Gemini extraction and in-memory JPEG crops for medicine rows.
- [x] Add deterministic checks for notation conflicts, unsupported prescriptions, and drug catalogue matches.
- [x] Implement consent-gated `POST /api/rx/upload` and store intake records in SQLite.
- [x] Verify clean, conflicting, and unsupported uploads locally with mocked Gemini.
- [x] Verify live Gemini uploads with `rx_clean_pass.jpg` and `rx_conflict_refusal.jpg`.
- [x] Add `GET /api/rx/{rx_id}/status` for pending, rejected, and signed approved plans.
- [x] Add `POST /api/pharmacist/claim` with token validation, crops, flags, and blind-entry metadata.
- [x] Give flagged and unreadable uploads a QR for authenticated pharmacist review while keeping blocked plans unsigned.
- [x] Add `POST /api/pharmacist/approve` with medicine count, blind-entry matching, quantity checks, and row confirmations.
- [x] Test pharmacist claim, approval, and status APIs with isolated SQLite, including blind-entry redaction, safety and quantity rejections, signing, and retries.
- [x] Assign medicine identities and audio clips, and integrate Rohith's Ed25519 signer.
- [x] Record pharmacist approvals in an append-only, hash-chained SQLite audit log with the previous hash, reviewer ID, and review changes.
- [x] Connect the local LinearSVC baseline as an additive secondary triage signal; deterministic safety blocks remain authoritative.
- [x] Mount Yogesh's card and sticker PDF routes.
- [x] Verify stable source row numbers and blind-entry masking, expose per-row Adaption results, and document approval and rejection.
- [x] Add `POST /api/pharmacist/approve` with medicine count, blind-entry matching, quantity checks, and row confirmations.
- [x] Assign medicine identities and audio clips, and integrate Rohith's Ed25519 signer.
- [x] Record pharmacist approvals in an append-only, hash-chained SQLite audit log with the previous hash, reviewer ID, and review changes.
- [x] Connect Sharvesh's secondary classifier so it can add escalation flags while preserving deterministic blocks.
- [x] Mount Yogesh's card and sticker PDF routes.
- [x] Run synthetic release regressions for pattern-only dosing, sticker labels, approval guards, old SQLite databases, and bearer-auth CORS.
- [ ] Verify the live upload, pharmacist review, approval, and signed plan handoff with the frontend team.

### Shyam Shivaji J — Patient PWA and offline dose engine

- [x] Build the single-screen patient flow and signed routine preview derived from `mock_clean_approved_plan.json`.
- [x] Play offline audio clips in sequence with tap-to-replay and distinct due and repeat chimes.
- [x] Build the zero-text EN, TA, and HI language picker with audio previews.
- [x] Build the camera upload screen with consent and the audio prompt.
- [x] Show the pending claim QR without patient information and poll the prescription status.
- [x] Show the idle Sun-to-Moon arc and next-dose marker.
- [x] Show one due card at a time with dot progress, a color and shape badge, tablet or capsule silhouettes, food icons, replay, and a large confirmation button.
- [x] Store the signed plan and adherence log in IndexedDB. Verify the signature every time the plan loads and show the tampered state when verification fails.
- [x] Implement the absolute-time scheduler for scheduled, due, taken, and expired doses with a separate demo clock in mock mode.
- [x] Add the 10-second visual undo after confirming a dose.
- [x] Add the acknowledgement-aware repeat screen with the “Already taken?” audio prompt.
- [x] Add the expired-dose review screen with tick and cross, no pill quantity, and a separate high-risk audio prompt.
- [x] Add the stop, rejected, and tampered screens with icons and audio.
- [x] Add the read-only, zero-numeral history drawer and distinct haptics for due, repeat, and stop states.

### Sharvesh S — Pharmacist portal and Adaption classifier

- [x] Build the pharmacist claim workspace with QR scanning and manual prescription ID and claim token entry against the demo claim.
- [x] Build the triage-sorted evidence layout with each prescription crop beside its safety flags and catalogue field, starting with `mock_conflict_gate_response.json`.
- [x] Add catalogue autocomplete for drug, generic name, strength, and form.
- [x] Show a pharmacist medicine reference with Gemini summaries, sources, and dosing from verified product labels.
- [x] Search the India medicines dataset for the names, ingredients and pack details of unlisted products.
- [x] Define the claim response and pharmacist approval request fields for backend integration.
- [x] Require the pharmacist to independently count the prescription's medicine lines before unlocking the extracted rows.
- [x] Review one medicine at a time on mobile, tablet, and desktop, preserving source row numbers, safety flags, and catalogue drafts. See the [pharmacist integration notes](frontend/src/pharmacist/DESIGN.md).
- [x] Decode evidence for every source row before signing can proceed, preserve drafts on approval errors, and distinguish local confirmation from server verification. The [pharmacist integration notes](frontend/src/pharmacist/DESIGN.md) describe the live dependencies.
- [x] Refine the pharmacist desktop and mobile review and distinguish demo handoff. Verify clean approval, conflict refusal, return QR, patient navigation, and both mock PDF downloads in the local browser.
- [x] Hide frequency and duration for handwritten or flagged rows, require blind entry, and block mismatches. Prefill clean printed rows and still require count, quantity, and row confirmation.
- [x] Compare the dispensed count with the plan total. Block shortages and show an informational note for surplus.
- [x] Add schedule anchors, grace window, high-risk toggle, and a required confirmation on each row before approval.
- [x] Show the signed state, return QR, and card and sticker downloads after approval.
- [x] Prepare the reproducible 1,500-entry Adaption dataset with 1,200 synthetic training and 300 held-out examples, including OCR-like formatting and deliberate contradictions.
- [x] Expose the escalation-only `triage_secondary(text)` interface and add the Adaption training and evaluation commands.
- [x] Add shared JSONL validation and provider adapters for local LinearSVC and hosted Adaption inference.
- [x] Train and evaluate the local TF-IDF + LinearSVC baseline with grouped training-only CV and held-out reports.
- [ ] Run Adaption fine-tuning and held-out evaluation. Record missed conflicts and the Rule-of-Three bound.

### Yogesh Kumar — PDF outputs, demo prescriptions, and QA

- [x] Prepare labelled synthetic `rx_clean_pass.jpg` and `rx_conflict_refusal.jpg` images for clean and refusal cases.
- [x] Review the 20 pictograms and five color and shape strips in the browser and polish them as needed.
- [x] Spot-check EN, TA, and HI audio for pronunciation and clipped endings. Refreshed six synthetic prompts after local speech recognition and waveform checks.
- [x] Generate the one-page zero-text fallback card from an approved plan, with time-of-day, medicine identity, pill quantity, food, and pharmacist icons.
- [x] Generate the color and shape sticker sheet with drug names and strengths on the peel-off backing margin.
- [x] Implement and test the PDF routes with an authorized approval loader. Mounting in FastAPI depends on the live approval store.
- [ ] Run a five-person blind pictogram comprehension test, record the results, and update at least one icon from feedback.
- [x] Prepare and visually check the demo card and sticker PDFs for tablet viewing.
- [x] Audit patient screens for zero visible text and numerals and test browser offline mode. Physical Android airplane mode is tracked in the mobile integration checklist.

### Team checkpoints

- [x] **Hour 0.5** Ship the frontend shell and start both frontend flows against mocks.
- [ ] **Hour 2.5** Verify live uploads for both demo prescriptions, patient Idle and Due screens with mocks, and the pharmacist review screen with mocks.
- [x] **Hour 4.5** Switch both frontends to FastAPI, verify Ed25519 signing end to end, and connect the PDF downloads. Verified locally with synthetic OCR.
- [x] **Hour 6.0** Verify blind entry, quantity checks, tamper rejection, offline audio in all three languages, repeat and expiry behaviour, and demo-clock controls end to end.
- [x] **Hours 6.5–7.0** Complete the five regression checks, the desktop browser offline test, and the zero-text audit.
- [x] **Hour 7.5** Rehearse all four demo scenes in under four minutes and capture the backup recording. Verified in the local automated rehearsal.
