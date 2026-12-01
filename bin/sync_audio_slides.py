#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "google-genai",
# ]
# ///
"""Generate waveform-accurate .srt subtitles and semantic photo timeline.json (v2)
for Jekyll diary posts using ffmpeg silence detection + Gemini multimodal audio.

Usage:
  ./bin/sync_audio_slides.py 2026-02-07 2026-02-08
  ./bin/sync_audio_slides.py --all
"""
import argparse
import glob
import html
import json
import os
import re
import subprocess
import sys
from google import genai
from google.genai import types

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SITE_DIR = os.path.join(REPO_ROOT, "jekyll-site")
POSTS_DIR = os.path.join(SITE_DIR, "_posts")


def strip_front_matter(md: str) -> str:
    return re.sub(r"\A---\s*\n.*?\n---\s*\n", "", md, count=1, flags=re.S)


def extract_post_slides(post_path: str) -> list[dict]:
    """Extract slides in the exact same DOM order & deduplication as audio_story.html."""
    raw = open(post_path, encoding="utf-8").read()
    body = strip_front_matter(raw)

    # Pre-resolve {% capture NAME %}...{% endcapture %} variables for mosaic blocks
    captures: dict[str, str] = {}
    for m in re.finditer(r"\{%\s*capture\s+(\w+)\s*%\}(.*?)\{%\s*endcapture\s*%\}", body, flags=re.S):
        captures[m.group(1)] = m.group(2)

    token_re = re.compile(
        r"\{%\s*include\s+(captionizer\.html|mosaic\.html)\s+([^%]+)%\}",
        flags=re.S,
    )

    seen: set[str] = set()
    slides: list[dict] = []

    for m in token_re.finditer(body):
        kind = m.group(1)
        attrs = m.group(2)
        # Surrounding markdown text (~260 chars before the include) for semantic context
        ctx_start = max(0, m.start() - 280)
        ctx_before = re.sub(r"\{%.*?%\}", " ", body[ctx_start:m.start()], flags=re.S)
        ctx_before = re.sub(r"\s+", " ", ctx_before).strip()[-200:]

        if kind == "captionizer.html":
            orig_m = re.search(r'(?:original|image2)="([^"]+)"', attrs)
            pix_m = re.search(r'(?:pixar|image1)="([^"]+)"', attrs)
            cap_m = re.search(r'caption="([^"]*)"', attrs)
            pixar = pix_m.group(1) if pix_m else ""
            orig = orig_m.group(1) if orig_m else ""
            caption = html.unescape(cap_m.group(1)).strip() if cap_m else ""
            key = pixar or orig
            if key and key not in seen:
                seen.add(key)
                slides.append({
                    "slide": len(slides),
                    "pixar": pixar or orig,
                    "orig": orig or pixar,
                    "caption": caption,
                    "context": ctx_before,
                })
        elif kind == "mosaic.html":
            items_m = re.search(r"items=(\w+)", attrs)
            if not items_m:
                continue
            block = captures.get(items_m.group(1), "")
            for line in block.splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = [p.strip() for p in line.split("|")]
                orig = parts[0] if len(parts) > 0 else ""
                pixar = parts[1] if len(parts) > 1 else ""
                caption = html.unescape(parts[2]).strip() if len(parts) > 2 else ""
                key = pixar or orig
                if key and key not in seen:
                    seen.add(key)
                    slides.append({
                        "slide": len(slides),
                        "pixar": pixar or orig,
                        "orig": orig or pixar,
                        "caption": caption,
                        "context": ctx_before,
                    })
    return slides


def extract_audio_paths(post_path: str) -> dict[str, str]:
    raw = open(post_path, encoding="utf-8").read()
    m = re.search(r"\{%\s*include\s+audio_story\.html\s+([^%]+)%\}", raw)
    if not m:
        return {}
    attrs = m.group(1)
    out: dict[str, str] = {}
    for lang in ("it", "en"):
        lm = re.search(rf'{lang}=["\']([^"\']+)["\']', attrs)
        if lm:
            out[lang] = lm.group(1)
    return out


def ffprobe_duration(mp3_path: str) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            mp3_path,
        ],
        text=True,
    ).strip()
    return round(float(out), 2)


def detect_speech_windows(mp3_path: str, duration: float) -> list[dict]:
    """Use ffmpeg silencedetect on clean TTS audio to get drift-free speech windows."""
    proc = subprocess.run(
        [
            "ffmpeg", "-i", mp3_path,
            "-af", "silencedetect=noise=-38dB:d=0.18",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    log = proc.stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", log)]

    silences = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else duration
        silences.append((s, e))

    windows = []
    cur = 0.0
    for s, e in silences:
        if s - cur >= 0.45:
            windows.append((round(cur, 2), round(s, 2)))
        cur = e
    if duration - cur >= 0.45:
        windows.append((round(cur, 2), round(duration, 2)))

    # Merge tiny windows (< 1.8s) into neighbor and split very long windows (> 11s) evenly
    merged: list[tuple[float, float]] = []
    for w in windows:
        if merged and (w[1] - w[0] < 1.8) and (w[1] - merged[-1][0] <= 9.5):
            merged[-1] = (merged[-1][0], w[1])
        else:
            merged.append(w)

    refined: list[dict] = []
    for s, e in merged:
        span = e - s
        if span > 11.0:
            parts = max(2, int(round(span / 7.5)))
            step = span / parts
            for k in range(parts):
                ws = round(s + k * step, 2)
                we = round(s + (k + 1) * step, 2) if k < parts - 1 else e
                refined.append({"id": len(refined), "start": ws, "end": we})
        else:
            refined.append({"id": len(refined), "start": s, "end": e})
    return refined


def format_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    m = rem // 60_000
    rem %= 60_000
    s = rem // 1000
    ms = rem % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(subtitles: list[dict], srt_path: str) -> None:
    lines: list[str] = []
    for idx, cue in enumerate(subtitles, 1):
        lines.append(str(idx))
        lines.append(f"{format_srt_ts(cue['start'])} --> {format_srt_ts(cue['end'])}")
        lines.append(cue["text"].strip())
        lines.append("")
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def sync_track_with_gemini(
    client: genai.Client,
    model: str,
    mp3_path: str,
    lang: str,
    duration: float,
    windows: list[dict],
    slides: list[dict],
) -> tuple[list[dict], list[dict]]:
    mp3_bytes = open(mp3_path, "rb").read()
    slides_brief = [
        {
            "slide": s["slide"],
            "caption": s["caption"],
            "context": s["context"],
            "file": os.path.basename(s["pixar"]),
        }
        for s in slides
    ]

    lang_name = "Italian" if lang == "it" else "English"
    prompt = f"""You are synchronizing a {lang_name} family travel-diary audio narration (exact duration: {duration:.2f}s) with its {len(slides)} ordered blog photos.

INPUT 1 - EXACT WAVEFORM SPEECH WINDOWS (detected via ffmpeg silencedetect):
{json.dumps(windows, ensure_ascii=False)}

INPUT 2 - ORDERED BLOG SLIDES (indices 0 to {len(slides) - 1}):
{json.dumps(slides_brief, ensure_ascii=False, indent=1)}

TASKS:
1. `subtitles`: Listen carefully to the audio and transcribe the exact {lang_name} words spoken inside EACH waveform window (`id` 0..{len(windows) - 1}), keeping each window's `start` and `end` timestamps accurate (you may adjust boundaries by +/-0.3s only if a phrase clearly crosses a split window). Every spoken sentence in the audio must be covered in order without omissions.
2. `slides`: Create the photo slideshow cue list `[{{"start": float, "slide": int, "note": "short reason"}}]` so the viewer sees the exact photo being talked about at each moment!
   - MUST start at `{{"start": 0.0, "slide": 0, ...}}`.
   - Include ALL {len(slides)} slides (`0` through `{len(slides) - 1}`) at least once, generally following narrative order, using the exact second (`start`) when the narrator starts mentioning that scene/animal/person!
   - When multiple photos depict the same moment (e.g. two giant chess photos, or multiple elephant/zebra/boma photos), split that moment's time window naturally across those photos (e.g. 5s + 5s).
   - AVOID long static freezes (> 12 seconds on a single photo): during opening intros or long lists of animals where some species have no dedicated photo, cut dynamically to relevant landscape/safari-jeep/binoculars slides every 5-8 seconds so the visual story stays lively!
   - Timestamps MUST be strictly increasing (`0.0 <= start < {duration - 0.5:.2f}`).

Return ONLY valid JSON with schema:
{{
  "subtitles": [{{"start": 0.0, "end": 4.2, "text": "..."}}],
  "slides": [{{"start": 0.0, "slide": 0, "note": "..."}}]
}}"""

    data = None
    last_err = None
    for attempt in range(1, 4):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=mp3_bytes, mime_type="audio/mpeg"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                    max_output_tokens=8192,
                ),
            )
            data = json.loads(resp.text)
            if isinstance(data, list) and data and isinstance(data[0], dict):
                data = data[0]
            if not isinstance(data, dict):
                raise ValueError(f"Expected JSON object, got {type(data).__name__}")
            break
        except Exception as exc:
            last_err = exc
            print(f"    ⚠️ attempt {attempt}/3 failed ({type(exc).__name__}: {exc}), retrying...", file=sys.stderr)
            import time
            time.sleep(2 * attempt)
    if data is None:
        raise RuntimeError(f"Failed to sync {mp3_path} after 3 attempts: {last_err}")

    # Sanitize & clamp subtitles
    raw_subs = data.get("subtitles") or []
    clean_subs: list[dict] = []
    prev_end = 0.0
    for c in raw_subs:
        txt = str(c.get("text", "")).strip()
        if not txt:
            continue
        st = round(max(prev_end, min(duration - 0.1, float(c.get("start", prev_end)))), 2)
        en = round(max(st + 0.25, min(duration, float(c.get("end", st + 2.0)))), 2)
        clean_subs.append({"start": st, "end": en, "text": txt})
        prev_end = st + 0.05

    # Sanitize & enforce monotonic slides starting at 0.0
    raw_slides = sorted(data.get("slides") or [], key=lambda x: float(x.get("start", 0.0)))
    clean_slides: list[dict] = []
    max_idx = len(slides) - 1
    for s in raw_slides:
        idx = min(max_idx, max(0, int(s.get("slide", 0))))
        st = round(max(0.0, min(duration - 0.3, float(s.get("start", 0.0)))), 2)
        note = str(s.get("note", "")).strip()
        if not clean_slides:
            st = 0.0
        elif st <= clean_slides[-1]["start"]:
            if idx == clean_slides[-1]["slide"]:
                continue
            st = round(min(duration - 0.2, clean_slides[-1]["start"] + 0.8), 2)
        clean_slides.append({"start": st, "slide": idx, "note": note})

    if not clean_slides:
        clean_slides = [
            {"start": round((i * duration) / len(slides), 2), "slide": i, "note": "equidistant fallback"}
            for i in range(len(slides))
        ]

    return clean_subs, clean_slides


def find_post_for_day(day_str: str) -> str | None:
    norm = day_str.replace("-", "")
    if len(norm) == 8:
        iso = f"{norm[:4]}-{norm[4:6]}-{norm[6:8]}"
    else:
        iso = day_str
    matches = sorted(glob.glob(os.path.join(POSTS_DIR, f"{iso}-*.md")))
    return matches[0] if matches else None


def process_post(client: genai.Client, model: str, post_path: str) -> None:
    basename = os.path.basename(post_path)
    date_iso = basename[:10]
    audio_map = extract_audio_paths(post_path)
    if not audio_map:
        print(f"⏭️  Skipping {basename} (no audio_story.html)")
        return

    slides = extract_post_slides(post_path)
    if not slides:
        print(f"⏭️  Skipping {basename} (no slides found)")
        return

    print(f"🎬 Syncing {basename} ({len(slides)} slides, langs={list(audio_map.keys())})...")
    tracks_out: dict[str, dict] = {}
    audio_dir_abs = ""

    for lang, rel_audio in audio_map.items():
        mp3_abs = os.path.join(SITE_DIR, rel_audio.lstrip("/"))
        if not os.path.exists(mp3_abs):
            raise FileNotFoundError(f"Missing audio file: {mp3_abs}")
        audio_dir_abs = os.path.dirname(mp3_abs)
        dur = ffprobe_duration(mp3_abs)
        windows = detect_speech_windows(mp3_abs, dur)
        print(f"  🎙️ [{lang.upper()}] duration={dur:.2f}s, {len(windows)} acoustic windows -> calling {model}...")
        subs, slide_cues = sync_track_with_gemini(client, model, mp3_abs, lang, dur, windows, slides)

        srt_name = "racconto-it.srt" if lang == "it" else "story-en.srt"
        srt_abs = os.path.join(audio_dir_abs, srt_name)
        write_srt(subs, srt_abs)
        rel_srt = "/" + os.path.relpath(srt_abs, SITE_DIR).replace(os.sep, "/")

        covered = len({c["slide"] for c in slide_cues})
        print(f"  ✅ [{lang.upper()}] wrote {srt_name} ({len(subs)} cues) & {len(slide_cues)} slide transitions ({covered}/{len(slides)} unique photos)")

        tracks_out[lang] = {
            "duration": dur,
            "srt": rel_srt,
            "slides": slide_cues,
            "subtitles": subs,
        }

    timeline_abs = os.path.join(audio_dir_abs, "timeline.json")
    payload = {
        "version": 2,
        "date": date_iso,
        "post": basename,
        "slidesCount": len(slides),
        "tracks": tracks_out,
    }
    with open(timeline_abs, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"💾 Saved {os.path.relpath(timeline_abs, REPO_ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate .srt + timeline.json (v2) for Jekyll audio posts")
    parser.add_argument("days", nargs="*", help="Dates like 2026-02-07 or 20260208")
    parser.add_argument("--all", action="store_true", help="Process all posts that include audio_story.html")
    parser.add_argument("--model", default=os.environ.get("SYNC_MODEL", "gemini-3.5-flash"), help="Gemini multimodal model")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: GEMINI_API_KEY is not set", file=sys.stderr)
        sys.exit(1)

    if args.all:
        targets = sorted(glob.glob(os.path.join(POSTS_DIR, "*.md")))
    elif args.days:
        targets = []
        for d in args.days:
            p = find_post_for_day(d)
            if not p:
                print(f"ERROR: No post found for day '{d}'", file=sys.stderr)
                sys.exit(1)
            targets.append(p)
    else:
        parser.error("Specify at least one date (e.g. 2026-02-07) or --all")

    client = genai.Client(api_key=api_key)
    for post_path in targets:
        process_post(client, args.model, post_path)


if __name__ == "__main__":
    main()
