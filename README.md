# youtube-role-transcript-skill

YouTube / MP3 转逐字稿并区分角色的 Codex Skill。

## 功能

- 输入 YouTube 链接，优先走“自动字幕”快速路径生成逐字稿。
- 无字幕时自动降级到本地 ASR + 说话人聚类。
- 输入本地音频（`mp3/wav`）直接转写并输出角色稿。
- 输出时间戳 + `角色1/角色2...` 标注文本。

## 目录结构

```text
SKILL.md
agents/openai.yaml
scripts/
  run_workflow.sh
  build_role_transcript_from_subs.py
  transcribe_with_roles.py
references/
  dependencies.md
  troubleshooting.md
```

## 依赖

核心依赖见 `references/dependencies.md`，主要包括：

- `yt-dlp`
- `ffmpeg`
- Python 环境（建议 venv）及 `openai-whisper`、`torch`、`librosa`、`scikit-learn`、`resemblyzer`

## 快速使用

### 1) YouTube 链接

```bash
cd youtube-role-transcript-skill
bash scripts/run_workflow.sh \
  --url "https://www.youtube.com/watch?v=VIDEO_ID" \
  --out-dir "/abs/output/dir"
```

### 2) 本地音频

```bash
cd youtube-role-transcript-skill
bash scripts/run_workflow.sh \
  --audio "/abs/path/audio.mp3"
```

## 输出文件

根据路径不同会生成以下文件：

- `*.role.txt`：可读逐字稿（含时间戳 + 角色）
- `*.role.json` / `*.role.segments.json`：结构化分段
- `*.whisper.raw.json`：Whisper 原始结果（ASR 降级路径）

## 说明

- 字幕快速路径里的角色识别是“字幕线索驱动”规则法，不是声纹鉴别。
- 无字幕降级路径是本地模型推理，耗时会明显更长。

