---
name: youtube-role-transcript
description: Create role-labeled verbatim transcripts from YouTube links or local audio files. Use when the user asks to transcribe YouTube/mp3 into text, distinguish speakers/roles, export timestamped transcript files, or run a fast subtitle-first workflow with fallback ASR+speaker clustering when subtitles are unavailable.
---

# YouTube Role Transcript

## Overview

Run a subtitle-first workflow to generate timestamped role transcripts quickly, and fallback to local ASR + speaker clustering when subtitles are missing.

## Workflow Decision Tree

1. If input is a YouTube URL, run `scripts/run_workflow.sh --url ...`.
2. If subtitle files exist (`zh` + `en-orig`), build transcript from subtitles.
3. If subtitles do not exist, download MP3 and run local fallback diarization.
4. If input is local audio (`.mp3/.wav/...`), run fallback diarization directly.

## Fast Path (YouTube Subtitle-Based)

Use when the video has auto subtitles and speed is important.

```bash
cd <skill-dir>
bash scripts/run_workflow.sh \
  --url "https://www.youtube.com/watch?v=VIDEO_ID" \
  --out-dir "/abs/output/dir"
```

What this does:

1. Download `zh` + `en-orig` auto subtitle VTT files via `yt-dlp`.
2. Parse and de-duplicate rolling captions.
3. Use `en-orig` `>>` markers as role hints.
4. Emit role transcript files.

Outputs:

- `*.role.txt` (human readable)
- `*.role.json` (structured segments)

## Fallback Path (Local ASR + Speaker Clustering)

Use when no subtitles exist or when source is local audio.

```bash
cd <skill-dir>
bash scripts/run_workflow.sh \
  --audio "/abs/path/audio.mp3" \
  --fallback-model medium
```

Or direct script:

```bash
python3 scripts/transcribe_with_roles.py "/abs/path/audio.mp3" --model medium --language zh --threads 8
```

Outputs:

- `*.whisper.raw.json`
- `*.role.segments.json`
- `*.role.txt`

## Role Semantics

- Subtitle path:
  - `角色2`: subtitle lines matching speaker marker pattern (e.g. `>> ...`)
  - `角色1`: default for other lines
- ASR fallback path:
  - `角色1..N`: unsupervised cluster labels from speaker embeddings

Treat labels as technical placeholders. Rename labels to real names only after manual review.

## Quality Checks

1. Verify transcript language and punctuation are consistent with user request.
2. Scan for rolling-caption duplication and remove obvious repeats.
3. Confirm role switches are plausible at dialogue boundaries.
4. Report that subtitle-driven roles are heuristic, not biometric identification.

## Resources

- `scripts/run_workflow.sh`: one-command entrypoint.
- `scripts/build_role_transcript_from_subs.py`: subtitle parser + role attribution.
- `scripts/transcribe_with_roles.py`: Whisper + speaker embedding clustering fallback.
- `references/dependencies.md`: installation requirements.
- `references/troubleshooting.md`: common failures and fixes.
