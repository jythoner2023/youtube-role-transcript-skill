## Common Issues

### 1) `Sign in to confirm you’re not a bot`

Use browser cookies:

```bash
yt-dlp --cookies-from-browser chrome ...
```

If Chrome is not logged into YouTube, authenticate in browser first.

### 2) Subtitle files look repetitive

YouTube rolling captions often repeat partial lines.  
`build_role_transcript_from_subs.py` already applies de-duplication, but results may still need light manual cleanup.

### 3) No subtitles available

Use fallback script:

```bash
python3 scripts/transcribe_with_roles.py "<audio.mp3>" --model medium --language zh --threads 8
```

This path is slower but works without subtitle tracks.

### 4) `ModuleNotFoundError: pkg_resources`

Pin setuptools:

```bash
pip install "setuptools<81"
```

