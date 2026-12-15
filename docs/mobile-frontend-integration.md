# Mobile frontend integration

The patient route, `/`, supports language selection, consent-gated prescription uploads, a claim QR, and an offline routine after signature verification. The pharmacist portal is at `/pharmacist`. The patient scheduler uses the demo clock only in mock mode. Live mode uses the phone's actual time.

Patient intake has four screens. Pick a distinct audio tile to preview English, Tamil, or Hindi, then confirm the language. Use the camera or gallery to choose a photo. The preview shows the original image and lets the patient retake it, replay consent, or send it. The upload receipt advances to the claim QR automatically or when the patient taps the cloud. Polling starts as soon as the upload succeeds. The interface uses symbols and spoken prompts, with accessible labels for assistive technology.

## Routing and HTTPS

- **Rohith** arranges an HTTPS frontend origin reachable from Android Chrome, including a valid certificate on the phone. A laptop's plain HTTP LAN address may load the page while blocking camera access and service workers.
- **Rohith and Raghul** use a same-origin `/api` reverse proxy when possible. The Vite development and preview servers proxy `/api` to `127.0.0.1:8000` on the laptop. Configure the same mapping on the HTTPS host for production, including when the phone is used for testing.
- For a separate backend origin, set `VITE_API_BASE_URL` before building to an HTTPS URL the phone can reach. The phone resolves `localhost` to itself. On FastAPI, set `CORS_ORIGINS` to the complete frontend origin, including scheme and port if used. Restart FastAPI after changing this setting.
- Serve the build from the origin root and fall back to `index.html` for frontend navigation so `/pharmacist` works when opened directly. Route `/api` to FastAPI before applying that fallback.
- Set `MAATRA_PHARMACIST_KEYS` on FastAPI to a JSON object mapping reviewer IDs to unique, randomly generated secrets of at least 32 characters. Set `ED25519_PRIVATE_KEY_HEX` on FastAPI and build the frontend with the corresponding `VITE_ED25519_PUBLIC_KEY_HEX`. The pharmacist enters the reviewer key in the claim form.

## Acceptance on Android Chrome

- [ ] Load the HTTPS pharmacist page, grant camera permission, and scan a claim QR. Check that manual entry works if permission is denied.
- [ ] On the patient page, confirm that the camera button opens the rear camera or image picker. Replay the consent in each language. Check that cancelling sends no photo and confirming sends it once.
- [ ] In live mode, test a claim and an approval against FastAPI from the phone. The pharmacist workflow requires a network connection.
- [ ] Scan the return QR from the signed review on the phone. Open the downloaded card and stickers in Android Chrome and verify both PDFs.
- [ ] Load the production patient route online and let the service worker finish installing. Load a signed plan and then switch to airplane mode. Reload `/` and check saved medication, history, pictograms, and playback in EN, TA, and HI.
- [ ] Check due, repeat, expiry, and undo on Android with the signed mock routine. Check the distinct vibration patterns for due, repeat, and stop on a device that supports vibration.
- [ ] Confirm the live API fails offline and approval data is absent from Cache Storage. The service worker precaches bundled assets and serves the offline patient shell. It does not store live prescription data.

## Shared client and demo fixtures

The shared `api` exposes upload, status, pharmacist claim, pharmacist approval, and two PDF downloads that return `Blob` objects. The mock switch is build-time, and mock uploads accept the two files in `assets/sample_rx/`. Mock approval status is shared across tabs on the same browser origin. Mock approval returns a pre-signed demo plan and fixed PDF fixtures. Live approval signs and exports the verified review.

The claim QR opens the pharmacist route with the prescription ID and claim token. The signed review's return QR opens the patient route with just the prescription ID. Live status polling requires the patient token from upload. The uploading browser remembers the latest prescription ID and patient token so its return link also works in a new tab. The return link alone cannot retrieve status on a different browser. The live status API uses `pending_review`, `rejected`, and `signed`. For `signed`, the exact `{raw_payload, signature}` envelope is in `signed_plan`. The mock client uses `approved` with a flat envelope. A future `stopped` response must carry a signature over a payload with `status: "stopped"`, `plan_id`, and `issued_at`.

The scheduler interprets the plan's `HH:MM` times in Asia/Kolkata. It skips occurrences before `issued_at` and closes a dose window by the next scheduled occurrence of the same medicine. The patient can review recent expired doses without seeing pill quantities. IndexedDB stores the signed envelope and local adherence records separately from the mock routine. The screen re-verifies the envelope when it loads the stored routine.

Use the production build for service-worker tests. The Vite dev server serves the UI without registering the worker.

The `patient_consent`, `patient_upload_sent`, and revised `state_repeat_q` recordings were generated with eSpeak NG from the shared audio manifest. Check pronunciation with native speakers before the live demo.

[Camera permissions and secure contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) · [FastAPI CORS configuration](https://fastapi.tiangolo.com/tutorial/cors/)
