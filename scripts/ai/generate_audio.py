"""Generate offline EN/TA/HI ElevenLabs .mp3 clips for MAATRA.

Reads shared/catalog/audio_manifest.json and writes
frontend/public/audio/{lang}/{clip_id}.mp3 files.

The ElevenLabs API key is loaded from .env via python-dotenv and is
never hardcoded.
"""

import argparse
import os
import sys
import time

import requests
from dotenv import load_dotenv

API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
DEFAULT_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"
MODEL_ID = "eleven_multilingual_v2"
VOICE_SETTINGS = {
    "stability": 0.65,
    "similarity_boost": 0.75,
    "style": 0.15,
    "use_speaker_boost": True,
}
SUPPORTED_LANGS = ["en", "ta", "hi"]

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST_PATH = os.path.join(REPO_ROOT, "shared", "catalog", "audio_manifest.json")
AUDIO_ROOT = os.path.join(REPO_ROOT, "frontend", "public", "audio")
MIN_FILE_BYTES = 1024


def load_manifest():
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        data = f.read()
    import json
    return json.loads(data)


def parse_args():
    parser = argparse.ArgumentParser(description="Generate MAATRA offline audio clips via ElevenLabs.")
    parser.add_argument("--langs", default="en,ta,hi", help="Comma-separated language filter (default: en,ta,hi)")
    parser.add_argument("--force", action="store_true", help="Regenerate existing non-empty files")
    parser.add_argument("--dry-run", action="store_true", help="Print planned work without calling the API")
    args = parser.parse_args()
    langs = [l.strip() for l in args.langs.split(",") if l.strip() in SUPPORTED_LANGS]
    if not langs:
        print(f"Error: no valid languages in --langs (supported: {', '.join(SUPPORTED_LANGS)})")
        sys.exit(1)
    return args, langs


def main():
    args, langs = parse_args()
    manifest = load_manifest()
    clips = manifest["clips"]

    if args.dry_run:
        print(f"[dry-run] No API calls will be made. Languages: {', '.join(langs)}")
        for lang in langs:
            total_chars = sum(len(clip[lang]) for clip in clips if lang in clip)
            print(f"  {lang}: {len(clips)} files to generate, {total_chars} total characters")
        return

    load_dotenv()
    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        print("Error: ELEVENLABS_API_KEY is not set. Add it to .env and retry.")
        sys.exit(1)
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", DEFAULT_VOICE_ID)
    headers = {
        "xi-api-key": api_key,
        "Accept": "audio/mpeg",
        "Content-Type": "application/json",
    }

    summary = {lang: {"generated": 0, "skipped": 0, "failed": []} for lang in langs}

    for clip in clips:
        clip_id = clip["clip_id"]
        for lang in langs:
            if lang not in clip:
                continue
            out_dir = os.path.join(AUDIO_ROOT, lang)
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{clip_id}.mp3")

            if not args.force and os.path.exists(out_path) and os.path.getsize(out_path) > MIN_FILE_BYTES:
                summary[lang]["skipped"] += 1
                print(f"[skip] {lang}/{clip_id}.mp3 already exists ({os.path.getsize(out_path)} bytes)")
                continue

            payload = {"text": clip[lang], "model_id": MODEL_ID, "voice_settings": VOICE_SETTINGS}
            try:
                resp = requests.post(API_URL.format(voice_id=voice_id), headers=headers, json=payload, timeout=120)
                if resp.status_code != 200:
                    err = resp.text[:200]
                    print(f"[FAIL] {lang}/{clip_id}.mp3 -> HTTP {resp.status_code}: {err}")
                    summary[lang]["failed"].append((clip_id, resp.status_code, err))
                else:
                    with open(out_path, "wb") as f:
                        f.write(resp.content)
                    summary[lang]["generated"] += 1
                    print(f"[ok] {lang}/{clip_id}.mp3 ({len(resp.content)} bytes)")
            except requests.RequestException as e:
                print(f"[FAIL] {lang}/{clip_id}.mp3 -> request error: {e}")
                summary[lang]["failed"].append((clip_id, "REQ_ERROR", str(e)))
            time.sleep(0.3)

    total_size_mb = 0
    for lang in langs:
        total_size_mb += sum(
            os.path.getsize(os.path.join(AUDIO_ROOT, lang, f))
            for f in os.listdir(os.path.join(AUDIO_ROOT, lang))
            if f.endswith(".mp3")
        )
    total_size_mb /= 1024 / 1024

    print("\n=== Summary ===")
    print(f"{'lang':<6}{'generated':>10}{'skipped':>10}{'failed':>8}")
    for lang in langs:
        s = summary[lang]
        print(f"{lang:<6}{s['generated']:>10}{s['skipped']:>10}{len(s['failed']):>8}")
        for clip_id, code, err in s["failed"]:
            print(f"       failed: {clip_id} ({code}) {err[:120]}")
    print(f"Total audio folder size: {total_size_mb:.2f} MB")


if __name__ == "__main__":
    main()
