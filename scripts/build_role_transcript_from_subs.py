#!/usr/bin/env python3
import argparse
import html
import json
import re
from pathlib import Path


TIME_RE = re.compile(
    r"(?P<sh>\d{2}):(?P<sm>\d{2}):(?P<ss>\d{2})\.(?P<sms>\d{3})\s*-->\s*"
    r"(?P<eh>\d{2}):(?P<em>\d{2}):(?P<es>\d{2})\.(?P<ems>\d{3})"
)


def to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def hhmmss(sec: float) -> str:
    x = max(0, int(round(sec)))
    h = x // 3600
    m = (x % 3600) // 60
    s = x % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def clean_caption_text(raw: str) -> str:
    t = html.unescape(raw)
    t = re.sub(r"<\d{2}:\d{2}:\d{2}\.\d{3}>", "", t)
    t = re.sub(r"</?c[^>]*>", "", t)
    t = re.sub(r"</?[^>]+>", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def collapse_inline_repeats(text: str) -> str:
    t = text.strip()
    if not t:
        return t
    # Collapse immediate repeated chunks caused by rolling captions.
    # Example: "欢迎 欢迎" / long repeated phrases.
    for _ in range(6):
        nt = re.sub(r"(.{2,120}?)\s+\1", r"\1", t)
        if nt == t:
            break
        t = nt
    t = re.sub(r"\s+", " ", t).strip()
    return t


def parse_vtt(path: Path):
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    cues = []
    i = 0
    while i < len(lines):
        m = TIME_RE.search(lines[i])
        if not m:
            i += 1
            continue
        start = to_seconds(m.group("sh"), m.group("sm"), m.group("ss"), m.group("sms"))
        end = to_seconds(m.group("eh"), m.group("em"), m.group("es"), m.group("ems"))
        i += 1
        buf = []
        while i < len(lines) and lines[i].strip() != "":
            buf.append(lines[i])
            i += 1
        text = collapse_inline_repeats(clean_caption_text(" ".join(buf)))
        cues.append({"start": start, "end": end, "text": text})
        i += 1
    return cues


def dedupe_and_compact(cues):
    out = []
    for c in cues:
        txt = c["text"].strip()
        if not txt:
            continue
        if not out:
            out.append(c.copy())
            continue

        p = out[-1]
        # Same text repeated by rolling captions.
        if txt == p["text"] and c["start"] - p["start"] < 2.0:
            p["end"] = max(p["end"], c["end"])
            continue
        # Rolling caption update: current extends previous text.
        if txt.startswith(p["text"]) and c["start"] - p["start"] < 2.0:
            p["text"] = txt
            p["end"] = max(p["end"], c["end"])
            continue
        # Current is truncated rollback of previous; skip it.
        if p["text"].startswith(txt) and c["start"] - p["start"] < 1.5:
            continue
        out.append(c.copy())
    return out


def role_from_en_text(txt: str) -> str:
    return "角色2" if txt.startswith(">>") else "角色1"


def main():
    p = argparse.ArgumentParser(description="Build role transcript from YouTube auto subtitles")
    p.add_argument("--zh", required=True, help="zh-Hans VTT path")
    p.add_argument("--en", required=True, help="en-orig VTT path")
    p.add_argument("--out-prefix", required=True, help="output prefix path")
    args = p.parse_args()

    zh_cues = dedupe_and_compact(parse_vtt(Path(args.zh)))
    en_cues = dedupe_and_compact(parse_vtt(Path(args.en)))
    if not zh_cues:
        raise RuntimeError("No zh cues parsed")
    if not en_cues:
        raise RuntimeError("No en cues parsed")

    # Build index for quick nearest lookup by start time.
    en_times = [c["start"] for c in en_cues]
    merged = []
    j = 0
    for z in zh_cues:
        while j + 1 < len(en_cues) and en_cues[j + 1]["start"] <= z["start"]:
            j += 1
        role = role_from_en_text(en_cues[j]["text"])
        cur = {"start": z["start"], "end": z["end"], "role": role, "text": z["text"]}
        if (
            merged
            and merged[-1]["role"] == cur["role"]
            and cur["start"] - merged[-1]["end"] <= 1.2
        ):
            merged[-1]["end"] = max(merged[-1]["end"], cur["end"])
            prev_text = merged[-1]["text"]
            cur_text = cur["text"]
            if cur_text in prev_text:
                pass
            elif prev_text in cur_text and len(cur_text) >= len(prev_text):
                merged[-1]["text"] = cur_text
            else:
                merged[-1]["text"] = f"{prev_text} {cur_text}".strip()
            merged[-1]["text"] = collapse_inline_repeats(merged[-1]["text"])
        else:
            cur["text"] = collapse_inline_repeats(cur["text"])
            merged.append(cur)

    out_prefix = Path(args.out_prefix)
    out_json = out_prefix.with_suffix(".role.json")
    out_txt = out_prefix.with_suffix(".role.txt")
    out_json.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    with out_txt.open("w", encoding="utf-8") as f:
        for seg in merged:
            f.write(f"[{hhmmss(seg['start'])}] {seg['role']}: {seg['text']}\n")

    print(f"Saved: {out_json}")
    print(f"Saved: {out_txt}")
    print(f"Segments: {len(merged)}")


if __name__ == "__main__":
    main()
