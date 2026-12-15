# Backend dependency handoffs

## Rohith's signing interface

`backend.crypto.signer.generate_keypair()` returns `(private_hex, public_hex)`. Provision the private seed in `ED25519_PRIVATE_KEY_HEX` on the server. Set `ED25519_PUBLIC_KEY_HEX` on the server to check for mismatched deployment keys and pin the same public key in the client build via `VITE_ED25519_PUBLIC_KEY_HEX`.

Serialize the approved plan once. Call `sign_raw_payload(raw_payload.encode("utf-8"))`, then store and deliver `{raw_payload, signature}`. The signature is 128 hexadecimal characters. The patient app can call `await verifyPlan(envelope)` from `frontend/src/shared/verifyPlan.js` in a secure browser context. It validates the original string before parsing it. The private seed belongs only on the signing server.

## Sharvesh's review and classifier interfaces

The claim and approval fields are in [pharmacist_review.json](../shared/contracts/pharmacist_review.json). The claim response follows the `PharmacistPortal` review shape. Return 1-based source row numbers before triage sorting. For a blind-entry row, omit extracted dosing instructions, food rule, and duration from the response and include the prescription crop for transcription. The prototype approval endpoint validates the upload claim token; pharmacist authentication, role checks, and reviewer identity capture remain production requirements. The endpoint checks the original row set, conflicts, schedule, and quantities server side before signing.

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

`triage_secondary(text)` accepts one redacted medicine line and returns only additional flags. Append those flags to the deterministic gate's existing result. An empty result has no effect. The evaluator reports actual and missed conflicts. It reports `3 / actual_conflicts` only when zero conflict cases were missed. This bound describes the synthetic holdout and cannot establish clinical performance.

## Yogesh's demo images and PDF exports

The two JPEGs under [assets/sample_rx](../assets/sample_rx) are labelled synthetic and contain no patient data. The clean image contains two in-scope medicine rows. The refusal image contains one contradictory schedule and one syrup. Use these files to run the live OCR checkpoint when `GEMINI_API_KEY` is configured.

The [print router](../backend/print/routes.py) exposes `/api/rx/{rx_id}/pdf/card` and `/api/rx/{rx_id}/pdf/stickers` after it is mounted with the app's authorized approval loader. The loader must provide the approved plan and a mapping from `med_id` to verified `(brand, strength)` for sticker backing labels. It must reject a missing, unauthorized, or unapproved record before any PDF is generated. Use `print_router(load_authorized_approval)` as the router to include in FastAPI once the approval store and access checks are available.

The card uses the existing vector pictograms, preserves the separate night and bedtime slots, and renders no words or numerals. The sticker sheet uses the same plan identities and places medicine names and strengths in the backing band below the cut line.
