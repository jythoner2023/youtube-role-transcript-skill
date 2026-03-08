## Required Tools

- `yt-dlp`
- `ffmpeg` / `ffprobe`
- Python 3.10+ (tested on 3.14)

## Python Packages (venv recommended)

```bash
pip install openai-whisper torch librosa scikit-learn soundfile resemblyzer "setuptools<81"
```

`resemblyzer` depends on `webrtcvad`, which still imports `pkg_resources`.
Pinning `setuptools<81` keeps `pkg_resources` available.

## Optional

- Chrome login cookies for YouTube anti-bot checks:
  - the workflow uses `yt-dlp --cookies-from-browser chrome`

