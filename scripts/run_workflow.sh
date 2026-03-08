#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  run_workflow.sh --url <youtube_url> [--out-dir <dir>] [--lang zh-Hans] [--fallback-model medium]
  run_workflow.sh --audio <audio_path> [--fallback-model medium]

Behavior:
  1) URL mode:
     - Try downloading auto subtitles (zh + en-orig).
     - If subtitle files exist, generate role transcript from subtitles.
     - If subtitles missing, download MP3 and run local Whisper+speaker clustering fallback.
  2) Audio mode:
     - Run local Whisper+speaker clustering fallback directly.
EOF
}

URL=""
AUDIO=""
OUT_DIR=""
LANG="${LANG:-zh-Hans}"
FALLBACK_MODEL="medium"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --url)
      URL="$2"; shift 2;;
    --audio)
      AUDIO="$2"; shift 2;;
    --out-dir)
      OUT_DIR="$2"; shift 2;;
    --lang)
      LANG="$2"; shift 2;;
    --fallback-model)
      FALLBACK_MODEL="$2"; shift 2;;
    -h|--help)
      usage; exit 0;;
    *)
      echo "Unknown arg: $1" >&2
      usage
      exit 1;;
  esac
done

if [[ -z "$URL" && -z "$AUDIO" ]]; then
  echo "Either --url or --audio is required." >&2
  usage
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_SCRIPT="$SCRIPT_DIR/build_role_transcript_from_subs.py"
FALLBACK_SCRIPT="$SCRIPT_DIR/transcribe_with_roles.py"

if [[ -n "$AUDIO" ]]; then
  AUDIO_ABS="$(cd "$(dirname "$AUDIO")" && pwd)/$(basename "$AUDIO")"
  if [[ ! -f "$AUDIO_ABS" ]]; then
    echo "Audio not found: $AUDIO_ABS" >&2
    exit 1
  fi
  python3 "$FALLBACK_SCRIPT" "$AUDIO_ABS" --model "$FALLBACK_MODEL" --language zh --threads 8
  exit 0
fi

# URL mode
if ! command -v yt-dlp >/dev/null 2>&1; then
  echo "yt-dlp is required in PATH." >&2
  exit 1
fi

VIDEO_ID="$(yt-dlp --print id --skip-download "$URL" | head -n 1)"
if [[ -z "$VIDEO_ID" ]]; then
  echo "Failed to resolve video id for: $URL" >&2
  exit 1
fi

if [[ -z "$OUT_DIR" ]]; then
  OUT_DIR="$PWD/$VIDEO_ID"
fi
mkdir -p "$OUT_DIR"

pushd "$OUT_DIR" >/dev/null

echo "[1/4] Downloading subtitles if available..."
yt-dlp \
  --cookies-from-browser chrome \
  --skip-download \
  --write-auto-sub \
  --sub-format vtt \
  --sub-langs "${LANG},en-orig,en" \
  -o "%(id)s.%(ext)s" \
  "$URL"

ZH_VTT="$(ls -1 "${VIDEO_ID}.${LANG}.vtt" 2>/dev/null || true)"
EN_VTT="$(ls -1 "${VIDEO_ID}.en-orig.vtt" 2>/dev/null || true)"

if [[ -n "$ZH_VTT" && -n "$EN_VTT" ]]; then
  echo "[2/4] Building role transcript from subtitles..."
  python3 "$BUILD_SCRIPT" --zh "$ZH_VTT" --en "$EN_VTT" --out-prefix "${VIDEO_ID}.${LANG}"
  echo "[3/4] Done (subtitle path used)."
  echo "Output: $OUT_DIR/${VIDEO_ID}.role.txt"
  popd >/dev/null
  exit 0
fi

echo "[2/4] Subtitles missing, downloading mp3 for fallback ASR..."
yt-dlp \
  --cookies-from-browser chrome \
  --no-playlist \
  -f ba \
  --extract-audio \
  --audio-format mp3 \
  --audio-quality 0 \
  -o "%(title)s [%(id)s].%(ext)s" \
  "$URL"

MP3_FILE="$(ls -1 *.mp3 | head -n 1)"
if [[ -z "$MP3_FILE" ]]; then
  echo "Failed to produce mp3 fallback asset." >&2
  popd >/dev/null
  exit 1
fi

echo "[3/4] Running fallback ASR + speaker clustering..."
python3 "$FALLBACK_SCRIPT" "$OUT_DIR/$MP3_FILE" --model "$FALLBACK_MODEL" --language zh --threads 8

echo "[4/4] Done (fallback path used)."
echo "Output: $OUT_DIR/${MP3_FILE%.mp3}.role.txt"
popd >/dev/null
