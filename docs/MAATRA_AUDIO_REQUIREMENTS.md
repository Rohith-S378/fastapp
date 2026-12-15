# MAATRA Patient Audio & Accessibility Requirements

## 1. Audio Requirements

- **Speaker Button Locations**:
  - Present on major operational screens: `RoutineScreen`, barrier screens (Stopped, Rejected, Tampered), and confirmation states.
  - Automatically triggered on state transitions (e.g., when a dose becomes due, repeat prompt, or expiry alert).
- **Spoken Content**:
  - Audio clips map directly to zero-text semantics: state announcements, dose time confirmation, food instructions, repeat questions, and high-risk expiry alerts.
  - Replay buttons allow repeating the exact operational cue without visual reading.
- **Automatic vs. Press Play**:
  - Audio plays automatically with synthesized chimes upon state changes (e.g., `due` chime + due clip; `repeat` chime + repeat clip).
  - Speaker icons allow manual replay at any time.

## 2. Language Support & Storage

- **Supported Languages**:
  - English (`en`)
  - Tamil (`ta`)
  - Hindi (`hi`)
- **Language Persistence**:
  - Selected language is stored in `localStorage` under `maatra-patient-language` and dictates the folder path for MP3 clip fetches (`/audio/{language}/{clip}.mp3`).

## 3. Existing Audio Implementation

- **Player Engine**: `frontend/src/patient/audio/player.js` using Web Audio API (`AudioContext`, oscillator chimes, and sequential MP3 buffer decoding).
- **Storage**: Audio files are stored under `frontend/public/audio/{en,ta,hi}/` as `.mp3` clips.
- **Integration**: `PatientApp.jsx` and `RoutineScreen.jsx` manage state transition audio triggers and vibration feedback.
