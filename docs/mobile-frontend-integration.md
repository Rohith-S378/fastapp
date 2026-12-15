# Mobile frontend integration

The patient route, `/`, supports language selection, consent-gated prescription uploads, and a signed routine preview in mock mode. The pharmacist portal is at `/pharmacist`. The demo controls emit local clock events. The patient scheduler will consume those events when it is integrated.

## Routing and HTTPS

- **Rohith** arranges an HTTPS frontend origin reachable from Android Chrome, including a valid certificate on the phone. A laptop's plain HTTP LAN address may load the page while blocking camera access and service workers.
- **Rohith and Raghul** use a same-origin `/api` reverse proxy when possible. The Vite development and preview servers proxy `/api` to `127.0.0.1:8000` on the laptop. Configure the same mapping on the HTTPS host for production, including when the phone is used for testing.
- For a separate backend origin, set `VITE_API_BASE_URL` before building to an HTTPS URL the phone can reach. The phone resolves `localhost` to itself. On FastAPI, set `CORS_ORIGINS` to the complete frontend origin, including scheme and port if used. Restart FastAPI after changing this setting.
- Serve the build from the origin root and fall back to `index.html` for frontend navigation so `/pharmacist` works when opened directly. Route `/api` to FastAPI before applying that fallback.

## Acceptance on Android Chrome

- [ ] Load the HTTPS pharmacist page, grant camera permission, and scan a claim QR. Check that manual entry works if permission is denied.
- [ ] On the patient page, confirm that the camera button opens the rear camera or image picker. Replay the consent in each language. Check that cancelling sends no photo and confirming sends it once.
- [ ] In live mode, test a claim and an approval against FastAPI from the phone. The pharmacist workflow requires a network connection.
- [ ] Download the approved card and stickers on the phone. Open both files and verify they are valid PDFs. The live approval loader and PDF mounting remain prerequisites.
- [ ] Load the production patient route online and let the service worker finish installing. Switch to airplane mode, reload `/`, and check pictograms and playback in EN, TA, and HI. On a fresh installation, assets become available offline after this first online load.
- [ ] Confirm the live API fails offline and approval data is absent from Cache Storage. The service worker precaches bundled assets and serves the offline patient shell. It does not store live prescription data.

## Shared client and demo fixtures

The shared `api` exposes upload, status, pharmacist claim, pharmacist approval, and two PDF downloads that return `Blob` objects. The live HTTP paths match the backend contract. The mock switch is build-time, and mock uploads accept the two files in `assets/sample_rx/`. The mock status transition is local to the current browser tab. A separate, bundled demo public key verifies the mock approved plan. The live build uses `VITE_ED25519_PUBLIC_KEY_HEX` for verification.

Use the production build for service-worker tests. The Vite dev server serves the UI without registering the worker.

The `patient_consent` and `patient_upload_sent` recordings were generated with eSpeak NG from the shared audio manifest. Check pronunciation with native speakers before the live demo.

[Camera permissions and secure contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) · [FastAPI CORS configuration](https://fastapi.tiangolo.com/tutorial/cors/)
