# Pharmacist portal design

The portal follows the Stitch claim, count, and review layouts. Use an off-white work surface, deep green for primary actions, amber for items that need attention, and red for blocking flags. Use the system sans stack for text and monospace for prescription IDs and safety codes.

## Layout

- Stack the QR action and manual form on phones. Pair them at wider widths. Camera feedback distinguishes startup, scanning, and denied permission. Manual entry stays available and reads the visible fields, including values filled by the browser.
- Before an approval review, ask the pharmacist to count lines on the original prescription. A mismatch asks for a recount. Flagged claims open directly to evidence and refusal controls so a count mismatch or missing rows cannot hide safety findings. Returning to claim clears the count and all review drafts.
- Show one active crop, its safety flags, and its catalogue field. Put the crop beside the review fields on tablet and desktop, and add the medicine queue on desktop. Keep the original row number when triage changes the order. Keep flags visible after catalogue selection and retain each medicine's draft when moving between rows.
- Decode every claimed crop by source row after the count gate. Missing, invalid, pending, or failed evidence blocks approval even before that row is visited. A render failure clears the affected confirmation. Returning to claim clears evidence state along with the drafts.
- Keep row navigation and the local progress summary above the review. Local confirmation requires readable evidence and a complete draft with sufficient dispensed quantity. Blocking flags and unreadable evidence require clarification without an override. Pre-approval surplus feedback describes what will be recorded if approval succeeds.
- Pair navigation with the review progress bar on desktop and stack the toolbar on phones. The active row and desktop queue show pending, confirmed, or blocked status. The native crop dialog returns focus to the crop button when dismissed. Approval feedback explains readiness and keeps drafts available for retry.

## Shell and API integration

- The shared `/pharmacist` route passes the FastAPI client and pinned signing key to `PharmacistPortal`. Use `VITE_USE_MOCKS=true` to test with synthetic claims. The standalone preview uses the demo client.
- The claim handler accepts `rx_id` and `claim_token` and returns the matching `rx_id` and the complete `medicines` array from [the pharmacist review contract](../../../shared/contracts/pharmacist_review.json). Return all source lines, including blocked and unsupported lines, with unique 1-based `row_number` values. Return `crop_base64`, `triage_flags`, and `requires_blind_entry` for every row. The backend must withhold the extracted dosing fields specified by the contract for blind-entry rows.
- The count gate unlocks the row review. The agreed backend contract verifies `medicine_count`, the source row set, dosing, and dispensing quantities before signing. On an approval error, keep every entered draft and give guidance based on the HTTP status. Navigate only if the client supplies a valid, explicit `row_number` on the error. The backend currently sends a text `detail`, and the shared API client drops structured error metadata, so live errors currently appear at prescription level. The review never displays raw approval error text or infers row identity from it.
- The pharmacist portal verifies the signature before showing the patient QR, PDF actions, and colour-and-shape identities. Identities come from the signed plan and the shared patient pictograms. The signed screen displays only structured server-returned `surplus` entries.
- The signed screen keeps the patient link available while it generates the return QR. Each download shows which PDF is loading. **New prescription** clears the pharmacist session and returns to claim.
- The patient QR carries only the claim credentials. The reviewer sees row flags and document-level OCR issues after authenticating. A claim without extracted rows can show the original photo and the reason for manual review. Such claims can be rejected without drafting dosing fields.
- Camera scanning requires HTTPS or localhost. Keep the claim response and credentials out of persistent client storage. Use the shared API's same-origin `/api` path or its configured `VITE_API_BASE_URL`.

## Demo evidence

The JPEGs in `fixtures/` and the shared clean example are synthetic prescription excerpts. The clean demo uses a pre-signed plan and fixed PDFs, which the signed screen identifies as demo material. The conflict upload JPEG has two lines, while the mock claim returns three source rows and opens directly to review. Camera and manual entry feed the same claim handler.

## Verification

Both production modes built successfully. Seven frontend unit tests passed. Chromium fed the patient-generated claim QR to the scanner through a synthetic video stream. Mock review at 360, 390, 768 and 1366 px covered crop dismissal, approval retry, signed handoff, conflict refusal, offline audio and tamper rejection. The API-mode browser check used a stub claim response for permission-denied fallback, bearer authentication and missing-evidence blocking. FastAPI started against isolated SQLite, and 16 backend tests passed with synthetic data. Physical camera use, printing and deployed Android acceptance remain open.
