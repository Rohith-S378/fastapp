# Pharmacist portal design

The portal follows the Stitch claim, count, and review layouts. Use an off-white work surface, deep green for primary actions, amber for items that need attention, and red for blocking flags. Use the system sans stack for text and monospace for prescription IDs and safety codes.

## Layout

- Stack the QR action and manual form on phones. Pair them at wider widths. A camera error leaves manual entry available.
- Before an approval review, ask the pharmacist to count lines on the original prescription. A mismatch asks for a recount. Flagged claims open directly to evidence and refusal controls so a count mismatch or missing rows cannot hide safety findings. Returning to claim clears the count and all review drafts.
- Show one active crop, its safety flags, and its catalogue field. Put the crop beside the review fields on tablet and desktop, and add the medicine queue on desktop. Keep the original row number when triage changes the order. Keep flags visible after catalogue selection and retain each medicine's draft when moving between rows.

## Shell and API integration

- The shared `/pharmacist` route passes the FastAPI client and pinned signing key to `PharmacistPortal`. Use `VITE_USE_MOCKS=true` to test with synthetic claims. The standalone preview uses the demo client.
- The claim handler accepts `rx_id` and `claim_token` and returns the matching `rx_id` and the complete `medicines` array from [the pharmacist review contract](../../../shared/contracts/pharmacist_review.json). Return all source lines, including blocked and unsupported lines, with unique 1-based `row_number` values. Return `crop_base64`, `triage_flags`, and `requires_blind_entry` for every row. The backend must withhold the extracted dosing fields specified by the contract for blind-entry rows.
- The count gate unlocks the row review. On approval, FastAPI verifies `medicine_count`, the source row set, dosing, and dispensing quantities before signing. The pharmacist portal verifies the signature before showing the patient QR and PDF downloads.
- Camera scanning requires HTTPS or localhost. Keep the claim response and credentials out of persistent client storage. Use the shared API's same-origin `/api` path or its configured `VITE_API_BASE_URL`.

## Demo evidence

The JPEGs in `fixtures/` and the shared clean example are synthetic prescription excerpts. The preview uses these fixtures to exercise both a conflict refusal and a successful mock approval. Camera and manual entry feed the same claim handler.
