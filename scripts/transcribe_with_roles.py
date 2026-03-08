#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

import librosa
import torch
import whisper
from resemblyzer import VoiceEncoder, preprocess_wav
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import silhouette_score


def hhmmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def choose_speaker_count(embeddings, max_speakers: int) -> int:
    n = len(embeddings)
    if n < 2:
        return 1

    upper = min(max_speakers, n - 1 if n > 2 else 2)
    if upper < 2:
        return 1

    best_k = 1
    best_score = -1.0
    for k in range(2, upper + 1):
        try:
            labels = AgglomerativeClustering(
                n_clusters=k, metric="cosine", linkage="average"
            ).fit_predict(embeddings)
            score = silhouette_score(embeddings, labels, metric="cosine")
            if score > best_score:
                best_score = score
                best_k = k
        except Exception:
            continue

    # If separation is weak, treat it as single speaker to reduce wrong role switches.
    return best_k if best_score >= 0.10 else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate verbatim transcript with speaker roles."
    )
    parser.add_argument("audio", help="Path to input audio file")
    parser.add_argument(
        "--model",
        default="medium",
        help="Whisper model name (tiny/base/small/medium/large-v3/turbo)",
    )
    parser.add_argument("--language", default="zh", help="Language code")
    parser.add_argument("--threads", type=int, default=8, help="CPU threads for Whisper")
    parser.add_argument("--max-speakers", type=int, default=6, help="Max speakers to detect")
    args = parser.parse_args()

    audio_path = Path(args.audio).expanduser().resolve()
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    out_dir = audio_path.parent
    stem = audio_path.stem
    raw_json_path = out_dir / f"{stem}.whisper.raw.json"
    role_json_path = out_dir / f"{stem}.role.segments.json"
    role_txt_path = out_dir / f"{stem}.role.txt"

    print(f"[1/5] Loading Whisper model: {args.model}", flush=True)
    torch.set_num_threads(max(1, args.threads))
    whisper_model = whisper.load_model(args.model)
    print("[2/5] Running transcription (this is the longest step)...", flush=True)
    result = whisper_model.transcribe(
        str(audio_path),
        language=args.language,
        task="transcribe",
        temperature=0,
        beam_size=5,
        best_of=5,
        condition_on_previous_text=False,
        word_timestamps=True,
        no_speech_threshold=0.3,
        fp16=False,
        verbose=False,
    )

    raw_json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[3/5] Whisper JSON saved: {raw_json_path}", flush=True)

    segments = result.get("segments", [])
    if not segments:
        role_txt_path.write_text("", encoding="utf-8")
        role_json_path.write_text("[]", encoding="utf-8")
        print(f"Saved: {role_txt_path}")
        return

    print("[4/5] Running speaker embedding + clustering...", flush=True)
    wav, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    encoder = VoiceEncoder()

    embeddings = []
    valid_idx = []

    for i, seg in enumerate(segments):
        start = max(0.0, float(seg.get("start", 0.0)))
        end = max(start, float(seg.get("end", start)))
        if end - start < 0.4:
            continue

        s = int(start * sr)
        e = int(end * sr)
        chunk = wav[s:e]
        if chunk.size < int(0.4 * sr):
            continue

        # Use center slice for very long segments to stabilize speaker embedding.
        max_len = int(8.0 * sr)
        if chunk.size > max_len:
            mid = chunk.size // 2
            half = max_len // 2
            chunk = chunk[max(0, mid - half) : mid + half]

        try:
            processed = preprocess_wav(chunk, source_sr=sr)
            if processed.size < int(0.3 * sr):
                continue
            emb = encoder.embed_utterance(processed)
            embeddings.append(emb)
            valid_idx.append(i)
        except Exception:
            continue

    labels_by_seg = [None] * len(segments)
    if len(valid_idx) < 2:
        for i in range(len(segments)):
            labels_by_seg[i] = "角色1"
    else:
        n_speakers = choose_speaker_count(embeddings, args.max_speakers)
        if n_speakers == 1:
            for i in range(len(segments)):
                labels_by_seg[i] = "角色1"
        else:
            raw_labels = AgglomerativeClustering(
                n_clusters=n_speakers, metric="cosine", linkage="average"
            ).fit_predict(embeddings)

            # Remap cluster ids by first appearance to keep labels stable: 角色1, 角色2...
            ordered = []
            for lb in raw_labels:
                if lb not in ordered:
                    ordered.append(lb)
            label_map = {lb: f"角色{idx + 1}" for idx, lb in enumerate(ordered)}

            for seg_i, lb in zip(valid_idx, raw_labels):
                labels_by_seg[seg_i] = label_map[lb]

            # Fill missing labels by nearest known segment.
            last = None
            for i in range(len(labels_by_seg)):
                if labels_by_seg[i] is None:
                    labels_by_seg[i] = last
                else:
                    last = labels_by_seg[i]
            nxt = None
            for i in range(len(labels_by_seg) - 1, -1, -1):
                if labels_by_seg[i] is None:
                    labels_by_seg[i] = nxt
                else:
                    nxt = labels_by_seg[i]
            for i in range(len(labels_by_seg)):
                if labels_by_seg[i] is None:
                    labels_by_seg[i] = "角色1"

    role_segments = []
    for seg, role in zip(segments, labels_by_seg):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        role_segments.append(
            {
                "start": float(seg.get("start", 0.0)),
                "end": float(seg.get("end", 0.0)),
                "role": role,
                "text": text,
            }
        )

    merged = []
    for seg in role_segments:
        if not merged:
            merged.append(seg)
            continue
        prev = merged[-1]
        if seg["role"] == prev["role"] and seg["start"] - prev["end"] <= 1.0:
            prev["end"] = max(prev["end"], seg["end"])
            prev["text"] = (prev["text"] + " " + seg["text"]).strip()
        else:
            merged.append(seg)

    role_json_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = []
    for seg in merged:
        ts = hhmmss(seg["start"])
        lines.append(f"[{ts}] {seg['role']}: {seg['text']}")
    role_txt_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("[5/5] Done", flush=True)
    print(f"Saved: {raw_json_path}")
    print(f"Saved: {role_json_path}")
    print(f"Saved: {role_txt_path}")
    print(f"Segments: {len(segments)}, merged: {len(merged)}")


if __name__ == "__main__":
    main()
