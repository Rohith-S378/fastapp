# MAATRA

MAATRA is a safety-gated, zero-text medication routine system for Indian prescriptions: it turns a photographed Rx into a cryptographically signed, pictogram-and-audio-only routine that patients follow without reading, and that pharmacists review, triage, and print.

Pipeline: upload → Gemini Vision extraction → Indian-notation safety gate → Ed25519-signed plan → zero-text patient PWA (pictograms + offline audio) → pharmacist review portal → ReportLab sticker-sheet / zero-text paper-card print.

## Repository backbone

This repository currently contains the skeleton only: folder structure, `__init__.py` placeholders, `.gitkeep` files, and minimal root config (`.gitignore`, `.env.example`). No application logic has been written yet.

## Team ownership

Five tracks, eight owned folders:

| Team track | Folders owned |
| --- | --- |
| Track 1 — Shared data | `shared/` |
| Track 2 — Safety-gated backend | `backend/core/`, `backend/crypto/` |
| Track 3 — Print pipeline | `backend/print/` |
| Track 4 — Frontend surfaces | `frontend/src/patient/`, `frontend/src/pharmacist/` |
| Track 5 — AI, assets & docs | `scripts/ai/`, `assets/` |
