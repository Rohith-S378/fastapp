# Pharmacist portal design

The portal follows the Stitch claim, count, and review layouts. Use an off-white work surface, deep green for primary actions, amber for items that need attention, and red for blocking flags. Use the system sans stack for text and monospace for prescription IDs and safety codes.

## Layout

- Stack the QR action and manual form on phones. Pair them at wider widths. A camera error leaves manual entry available.
- Ask the pharmacist to count lines on the original prescription before showing the extracted total or mounting the review. A mismatch asks for a recount. Returning to claim clears the count and all review drafts.
- Show one active crop, its safety flags, and its catalogue field. Put the crop beside the review fields on tablet and desktop, and add the medicine queue on desktop. Keep the original row number when triage changes the order. Keep flags visible after catalogue selection and retain each medicine's draft when moving between rows.

## Shell and API integration

- The shared `/pharmacist` route passes `claimPrescription` and `isDemo` to `PharmacistPortal`. Use `VITE_USE_MOCKS=true` in the shared frontend to test with synthetic claims. The standalone `/pharmacist/` preview uses its bundled demo.
- The claim handler accepts `rx_id` and `claim_token` and returns the matching `rx_id` and the complete `medicines` array from [the pharmacist review contract](../../../shared/contracts/pharmacist_review.json). Return all source lines, including blocked and unsupported lines, with unique 1-based `row_number` values. Return `crop_base64`, `triage_flags`, and `requires_blind_entry` for every row. The backend must withhold the extracted dosing fields specified by the contract for blind-entry rows.
- The count gate is a client-side workflow check. The future approval endpoint must verify `medicine_count` and the source row set against the stored prescription before signing. Live use depends on the backend claim endpoint. This checkpoint ends at evidence review.
- Camera scanning requires HTTPS or localhost. Keep the claim response and credentials out of persistent client storage. Use the shared API's same-origin `/api` path or its configured `VITE_API_BASE_URL`.

## Demo evidence

The JPEGs in `fixtures/` are synthetic prescription excerpts created for the portal preview. Each crop is labelled as synthetic. The preview uses these fixtures with the shared conflict mock. Camera and manual entry feed the same claim handler.
