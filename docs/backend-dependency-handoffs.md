# Backend dependency handoffs

## Rohith's signing interface

`backend.crypto.signer.generate_keypair()` returns `(private_hex, public_hex)`. Provision the private seed in `ED25519_PRIVATE_KEY_HEX` on the server. Set `ED25519_PUBLIC_KEY_HEX` on the server to check for mismatched deployment keys and pin the same public key in the client build via `VITE_ED25519_PUBLIC_KEY_HEX`.

Serialize the approved plan once. Call `sign_raw_payload(raw_payload.encode("utf-8"))`, then store and deliver `{raw_payload, signature}`. The signature is 128 hexadecimal characters. The patient app can call `await verifyPlan(envelope)` from `frontend/src/shared/verifyPlan.js` in a secure browser context. It validates the original string before parsing it. The private seed belongs only on the signing server.

## Sharvesh's review and classifier interfaces

The claim and approval fields are in [pharmacist_review.json](../shared/contracts/pharmacist_review.json). The claim response includes 1-based source row numbers before triage sorting. Blind-entry rows include prescription crops for transcription and omit extracted dosing instructions, food rule, and duration. The approval endpoint checks claim ownership, original rows, conflicts, and dispensing quantities before signing. The [API contract](../shared/contracts/api_contracts.md) covers the reviewer access key and approval retry behavior.

Generate the synthetic training and evaluation CSVs from the root directory.

```sh
python -m scripts.ai.maatra_triage generate .venv/maatra-triage
```

This creates 1,200 training rows and 300 held-out rows with balanced labels, different drug names and schedule patterns between splits, and multiple OCR-like formats. Keep the held-out CSV separate from training. AutoScientist accepts the training CSV through the `adaption` SDK. Install `adaption>=0.7,<1` and configure `ADAPTION_API_KEY` before starting the training run.

```sh
python -m scripts.ai.maatra_triage train .venv/maatra-triage/train.csv .venv/maatra-triage/checkpoint.tgz
```

Serve the resulting checkpoint behind a Chat Completions endpoint. Set `ADAPTION_TRIAGE_ENDPOINT` to its full `/v1/chat/completions` URL, `ADAPTION_TRIAGE_MODEL` to the served model name, and `ADAPTION_TRIAGE_TOKEN` if the service requires authentication. Run the evaluator against the held-out CSV.

```sh
python -m scripts.ai.maatra_triage evaluate .venv/maatra-triage/held-out.csv
```

`classify_secondary(text)` accepts one redacted medicine line and requests a model label and an allowlisted reason code. The stored result is returned per row as `adaption_triage` in the pharmacist claim. Older label-only models still contribute their actual label and report a null reason. `triage_secondary(text)` exposes the same additive flags to callers that only need flags. The evaluator reports actual and missed conflicts. It reports `3 / actual_conflicts` only when zero conflict cases were missed. This bound describes the synthetic holdout and cannot establish clinical performance.

## Yogesh's demo images and PDF exports

The two JPEGs under [assets/sample_rx](../assets/sample_rx) are labelled synthetic and contain no patient data. The clean image contains two in-scope medicine rows. The refusal image contains one contradictory schedule and one syrup. Use these files to run the live OCR checkpoint when `GEMINI_API_KEY` is configured.

FastAPI mounts the [print router](../backend/print/routes.py) at `/api/rx/{rx_id}/pdf/card` and `/api/rx/{rx_id}/pdf/stickers`. The loader checks the signing reviewer and stored signature before rendering either PDF. It looks up brand and strength from each signed medicine's catalogue ID for the sticker backing labels.

The card uses the existing vector pictograms, preserves the separate night and bedtime slots, and renders no words or numerals. The sticker sheet uses the same plan identities and places medicine names and strengths in the backing band below the cut line.

## Pharmacist release verification

Use the backend from [PR #16](https://github.com/shyamdotexe/MAATRA/pull/16) or later. It restores PR #14's approval rules, reviewer authentication, and signed-plan and PDF handling while retaining rejection and clarification. The targeted checks run with `python -m unittest backend.tests.test_priority1_wiring -v`. They use synthetic rows and isolated SQLite databases.

The original SQLite schema can run the restored backend without adding the three columns introduced by PR #15. Existing PR #15 columns and audit records are preserved. An older `approved` record from the alternate router is served as `pending_review` until a reviewer claims and approves it through the restored flow. The backend issues PDFs only for a verified, reviewer-bound approval.

For split-origin deployments, use the frontend's exact origin in `CORS_ORIGINS`. Confirm browser preflight permits `Authorization` and, after deployment, repeat the synthetic upload, pharmacist review, signed patient handoff, and sticker export against that environment. [FastAPI CORS configuration](https://fastapi.tiangolo.com/tutorial/cors/)
