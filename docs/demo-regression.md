# MAATRA demo and regression checks

Run the FastAPI regression suite from the repository root with `python -m unittest discover -s backend/tests -q`. The tests create temporary databases and signing keys. They cover claim ownership, conflict refusal, dispensing shortages, surplus, signing, audit continuity, and PDF access.

From `frontend/`, run `npm ci`, then `npm test` for the scheduler, clock, and audio tests. For the browser walkthrough, build with `VITE_USE_MOCKS=true` and start `npm run preview -- --host 127.0.0.1 --port 4331 --strictPort` in a separate terminal. Run `npx playwright install chromium` and then `npm run test:browser`. An installed Chrome can be used by setting `MAATRA_QA_CHROME` to its executable path. Set `MAATRA_QA_OUTPUT` to a local directory to save the patient and pharmacist recordings and screenshots. Install the encoder with `npx playwright install ffmpeg` if needed.

## Four scenes

1. Upload the clean synthetic prescription, open it in the pharmacist portal, check that a shortage blocks approval, then complete the review. Show both PDF downloads and the signed routine on the patient screen.
2. Open the synthetic conflict example. Count its medicine lines, inspect the flagged crop, and show that approval stays locked.
3. Advance the demo clock to the first dose. Show repeat, acknowledgement, undo, expiry, and history. Disconnect the browser, reload the saved routine, and replay prompts in English, Tamil, and Hindi.
4. Change one byte in the stored demo plan and reload. Show the verification failure with the dose action blocked.

## Acceptance scope

The browser test inspects visible text while preserving screen-reader labels. It exercises patient language, scan, consent, QR, idle, due, repeat, recorded, expiry, history, and tamper states. The live build was separately checked with signed stop and rejected status fixtures. The artwork review covered all 20 pictograms and five identity strips. The offline test reloaded via the production service worker, decoded every bundled MP3, and confirmed there was no network access.

The live integration exercise used both frontend routes with mocks disabled, a local FastAPI server, and synthetic OCR output. It covered the upload, blind and printed rows, signing, returning to the patient app, and both PDFs. The desktop recordings are a timed automated rehearsal. Live Gemini responses, hosted classifier evaluation, physical Android airplane mode and camera access, and feedback from five independent participants require separate verification.

The speech spot-check sampled the welcome, idle, repeat, and expired prompts in each language. Local transcription highlighted intelligibility problems in four Tamil prompts and the Hindi repeat and expiry prompts. Their replacements use the same manifest text, with the Tamil Pallavi and Hindi Swara voices. The new clips had at least 0.19 seconds of low-amplitude audio after speech, and the recognizer recovered both repeat choices and the instruction in the expiry prompt. Some word forms still differed in automated transcription. Native speakers should review the audio before live use. [Microsoft voice catalog](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=text-to-speech)
