#!/usr/bin/env python3
# merge_watch.py — Video-Watch merge script (bridge V1, piece 2)
#
# MIT License — GruntAndMuse. Free to use, improve, keep going forever.
#
# One command, video in, one WATCH REPORT out. The three channels stay
# SEPARATE in the report, exactly as the Video-Watch spec demands:
#   SAID       — local transcription of the audio track (faster-whisper),
#                timestamped, continuous. Audio is NEVER scene-gated.
#   SHOWN-TEXT — text visible in sampled frames, read by the local vision
#                seat (Qwen2.5-VL 3B via Ollama), each item tied to a
#                timestamp. Never merged into SAID as fact.
#   SEEN       — plain description of what the frames show, from the same
#                vision seat, marked as description — never fact of record.
#
# Name-corroboration rule (joint settlement, video-watch-gates.md): a
# frame-recovered name needs a second independent source — the SAID
# transcript, or a second frame — before the report treats it as fact.
# A name with only one source rides in the report FLAGGED as
# SINGLE-SOURCE. Numbers are listed per channel the same way, so a
# SAID-vs-SHOWN disagreement (the Flint "$100,000 a month" vs the
# frame's 103,369 downloads) shows up in the open instead of silently
# winning.
#
# Corpus banking (spec): the --out directory IS the banked artifact —
# frames + manifest + report + JSON sidecar, one entry per video.
#
# Language choice (house Rust policy, 2026-11-20): Python, because the
# ecosystem is the point — faster-whisper, yt-dlp and the Ollama calls
# are all Python, and this script is a thin, auditable wrapper over
# ffmpeg and the scene sampler (piece 1). No new dependencies beyond
# what the bridge venv already carries.
#
# Usage:
#   merge_watch.py VIDEO --out DIR [--url] [--no-vision]
#       [--max-vision-frames N] [--whisper-model base]
#       [--vision-model qwen2.5vl:3b]
#       [--ollama-host http://127.0.0.1:11435]
#       [--scene-threshold 0.4] [--floor 2.0]
#   VIDEO is a local file, or a URL with --url (yt-dlp, public, no login).
# Output: DIR/WATCH-REPORT.md + DIR/report.json + DIR/frames/*.
# Exit 0 on success, 2 on usage/dependency/input error. A run that
# could not read vision is NOT a silent success: with --no-vision the
# report header says DEGRADED — VISION NOT RUN; without it, a dead
# vision seat fails the run (exit 2) rather than emitting a report
# that looks complete.

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLER = HERE / "scene_sampler.py"
SERVE_SCRIPT = HERE / "vision-bench" / "serve-noproxy.sh"

SHOWN_PROMPT = ("List all the text visible in this image, exactly as "
                "written, line by line. Do not add any text that is not "
                "visible in the image.")
SEEN_PROMPT = ("Describe what you see in this image in plain language: "
               "the scene, objects, and layout. Do not transcribe text.")

NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.\-/]*[A-Za-z0-9]")
# UI-label words that are not names, even capitalized on screen.
NAME_STOPLIST = {"Free", "Follow", "Text", "Generation", "Hardware",
                 "Architecture", "License"}
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def fail(msg):
    """Die with a message on stderr and exit code 2."""
    print(f"merge_watch: {msg}", file=sys.stderr)
    sys.exit(2)


def run(cmd, what, timeout=None):
    """Run a command; die cleanly on failure."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout)
    except FileNotFoundError:
        fail(f"{what} failed — {cmd[0]} not found on PATH")
    except subprocess.TimeoutExpired:
        fail(f"{what} timed out after {timeout}s")
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        fail(f"{what} failed:\n" + "\n".join(tail))
    return proc


def ollama_up(host):
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=5) as r:
            json.loads(r.read())
        return True
    except Exception:
        return False


def ollama_generate(host, model, prompt, img_b64, timeout=1200):
    body = json.dumps({
        "model": model, "prompt": prompt, "images": [img_b64],
        "stream": False, "options": {"temperature": 0},
    }).encode()
    req = urllib.request.Request(host + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    return {
        "wall_s": round(time.time() - t0, 2),
        "load_s": round(data.get("load_duration", 0) / 1e9, 2),
        "eval_s": round(data.get("eval_duration", 0) / 1e9, 2),
        "response": data.get("response", ""),
    }


def start_ollama(host, log_path):
    """Start the bundled Ollama server; wait until /api/tags answers."""
    if not SERVE_SCRIPT.is_file():
        fail("Ollama is down and the bundled serve script is missing: "
             f"{SERVE_SCRIPT}")
    log = open(log_path, "a")
    subprocess.Popen(["bash", str(SERVE_SCRIPT)], stdout=log, stderr=log,
                     start_new_session=True)
    for _ in range(90):
        if ollama_up(host):
            return True
        time.sleep(1)
    return False


def extract_names(text):
    """Candidate proper-name tokens from a SHOWN-TEXT read.

    Repo-like slash tokens (unsloth/flint-GGUF) and capitalized words.
    Sentence-initial filler is not filtered here — corroboration is the
    filter: a word that appears in only one source rides flagged.
    """
    found = set()
    for tok in NAME_RE.findall(text or ""):
        if tok in NAME_STOPLIST:
            continue
        if "/" in tok or (tok[0].isupper() and len(tok) >= 3
                          and not tok.isupper()):
            found.add(tok)
    return found


def main():
    ap = argparse.ArgumentParser(
        description="Merge a video into one three-channel WATCH REPORT: "
        "SAID (transcription), SHOWN-TEXT and SEEN (local vision seat).")
    ap.add_argument("video", help="input video file, or a URL with --url")
    ap.add_argument("--out", type=Path, required=True,
                    help="output directory (created if missing)")
    ap.add_argument("--url", action="store_true",
                    help="treat VIDEO as a URL; download with yt-dlp first")
    ap.add_argument("--no-vision", action="store_true",
                    help="skip the vision seat; report is marked DEGRADED")
    ap.add_argument("--max-vision-frames", type=int, default=None,
                    help="cap how many frames the vision seat reads "
                    "(default: all). A capped run says so in the report.")
    ap.add_argument("--whisper-model", default="base",
                    help="faster-whisper model (default base)")
    ap.add_argument("--vision-model", default="qwen2.5vl:3b",
                    help="Ollama vision model (default qwen2.5vl:3b)")
    ap.add_argument("--ollama-host", default="http://127.0.0.1:11435",
                    help="Ollama server (default http://127.0.0.1:11435)")
    ap.add_argument("--scene-threshold", type=float, default=0.4,
                    help="sampler scene-change threshold (default 0.4)")
    ap.add_argument("--floor", type=float, default=2.0,
                    help="sampler density floor seconds (default 2.0)")
    args = ap.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        fail("ffmpeg and ffprobe must be on PATH")
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        fail("faster_whisper is not importable — run this script with "
             "the bridge venv python (~/workspace/bridge/venv/bin/python)")

    args.out.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    # 1. Resolve the input.
    if args.url:
        ytdlp = HERE / "venv" / "bin" / "yt-dlp"
        if not ytdlp.is_file():
            ytdlp = Path(shutil.which("yt-dlp") or "")
        if not ytdlp or not Path(ytdlp).is_file():
            fail("yt-dlp not found — cannot fetch a URL")
        dl = args.out / "source.mp4"
        run([str(ytdlp), "-f", "best[ext=mp4]/best", "-o", str(dl),
             "--no-playlist", args.video], "yt-dlp acquisition")
        video = dl
        source = args.video
    else:
        video = Path(args.video)
        if not video.is_file():
            fail(f"no such file: {video}")
        source = str(video)

    proc = run(["ffprobe", "-v", "error", "-show_entries",
                "format=duration", "-of", "csv=p=0", str(video)],
               "ffprobe duration")
    try:
        duration = float(proc.stdout.strip())
    except ValueError:
        fail("ffprobe returned no duration")

    # 2. SAID — ffmpeg pre-decode to 16 kHz mono WAV (house design:
    # PyAV breaks faster-whisper direct MP4 decode), then transcribe.
    wav = args.out / "audio-16k.wav"
    run(["ffmpeg", "-hide_banner", "-y", "-v", "error", "-i", str(video),
         "-vn", "-ac", "1", "-ar", "16000", str(wav)], "audio extract")
    from faster_whisper import WhisperModel
    model = WhisperModel(args.whisper_model, device="cpu",
                         compute_type="int8")
    # faster-whisper decodes its input through PyAV, and this venv's
    # PyAV rejects the call (metadata_errors) even for a plain WAV —
    # the same break the house ffmpeg pre-decode was meant to dodge.
    # So decode the WAV ourselves (stdlib wave + numpy) and hand the
    # model a float32 array; no PyAV in the path at all.
    import wave
    import numpy as np
    with wave.open(str(wav), "rb") as wf:
        n = wf.getnframes()
        audio = np.frombuffer(wf.readframes(n), dtype=np.int16)
        audio = audio.astype(np.float32) / 32768.0
    segments, info = model.transcribe(audio, beam_size=5)
    said = [{"start": round(s.start, 2), "end": round(s.end, 2),
             "text": s.text.strip()}
            for s in segments if s.text.strip()]
    said_text = " ".join(s["text"] for s in said)
    said_language = getattr(info, "language", None)
    said_prob = round(getattr(info, "language_probability", 0.0), 3)

    # 3. Frames — the scene-keyed sampler (piece 1), reused as-is.
    frames_dir = args.out / "frames"
    run([sys.executable, str(SAMPLER), str(video), "--out", str(frames_dir),
         "--scene-threshold", str(args.scene_threshold),
         "--floor", str(args.floor)], "scene sampler")
    manifest = json.loads((frames_dir / "manifest.json").read_text())
    frames = manifest["frames"]

    # 4. Vision — SHOWN-TEXT and SEEN per frame, from the local seat.
    vision = {"model": args.vision_model, "frames_read": 0,
              "frames_total": len(frames), "capped": False, "errors": []}
    reads = {}
    if args.no_vision:
        vision["status"] = "NOT RUN"
    else:
        if not ollama_up(args.ollama_host):
            print("merge_watch: Ollama is down — starting the bundled "
                  "server …", flush=True)
            if not start_ollama(args.ollama_host,
                                args.out / "ollama-serve.log"):
                fail("Ollama did not come up at "
                     f"{args.ollama_host} — refusing to emit a report "
                     "that looks complete without eyes")
        cap = args.max_vision_frames
        todo = frames if cap is None else frames[:cap]
        vision["capped"] = cap is not None and cap < len(frames)
        for fr in todo:
            path = frames_dir / fr["file"]
            img_b64 = base64.b64encode(path.read_bytes()).decode()
            entry = {"time": fr["time"], "source": fr["source"]}
            for kind, prompt in (("shown", SHOWN_PROMPT),
                                 ("seen", SEEN_PROMPT)):
                try:
                    res = ollama_generate(args.ollama_host,
                                          args.vision_model, prompt, img_b64)
                    entry[kind] = res["response"].strip()
                    entry[kind + "_s"] = res["wall_s"]
                except Exception as e:
                    entry[kind] = ""
                    entry[kind + "_error"] = str(e)[:200]
                    vision["errors"].append(
                        f"frame {fr['index']} {kind}: {str(e)[:120]}")
            reads[str(fr["index"])] = entry
            vision["frames_read"] += 1
            print(f"merge_watch: vision frame {fr['index']}/"
                  f"{len(frames)} done", flush=True)
        vision["status"] = ("PARTIAL" if vision["errors"] else "COMPLETE")

    # 5. Name corroboration — a frame-recovered name needs a second
    # independent source (the SAID transcript, or a second frame).
    name_sources = {}
    for idx, entry in reads.items():
        for name in extract_names(entry.get("shown", "")):
            name_sources.setdefault(name, set()).add(f"frame {idx}")
    for name in list(name_sources):
        if name.lower() in said_text.lower():
            name_sources[name].add("said")
    corroboration = []
    for name in sorted(name_sources):
        sources = sorted(name_sources[name])
        corroboration.append({
            "name": name, "sources": sources,
            "status": ("CORROBORATED" if len(sources) >= 2
                       else "SINGLE-SOURCE"),
        })
    said_numbers = sorted(set(NUMBER_RE.findall(said_text)))
    shown_numbers = sorted(set(
        NUMBER_RE.findall(" ".join(
            e.get("shown", "") for e in reads.values()))))
    single_channel_numbers = {
        "said_only": [n for n in said_numbers if n not in shown_numbers],
        "shown_only": [n for n in shown_numbers if n not in said_numbers],
    }

    total_s = round(time.time() - t_start, 1)
    degraded = args.no_vision or vision["status"] in ("PARTIAL",)
    report = {
        "source": source, "duration_s": round(duration, 2),
        "whisper_model": args.whisper_model,
        "whisper_language": said_language,
        "whisper_language_probability": said_prob,
        "vision": vision,
        "said_segments": said,
        "frame_reads": reads,
        "name_corroboration": corroboration,
        "numbers_by_channel": single_channel_numbers,
        "degraded": degraded,
        "elapsed_s": total_s,
    }
    (args.out / "report.json").write_text(
        json.dumps(report, indent=2) + "\n")

    # 6. The human report — same shape as the Flint watch report.
    vision_line = (f"SHOWN-TEXT / SEEN: {args.vision_model} via "
                   f"local Ollama" if not args.no_vision else
                   "SHOWN-TEXT / SEEN: not run (see DEGRADED note below)")
    lines = [f"# WATCH REPORT — {source}",
             "",
             f"First-hand watch, merged {time.strftime('%Y-%m-%d %H:%M %Z')}. "
             f"Duration {duration:.1f} s. SAID: faster-whisper "
             f"{args.whisper_model} (language {said_language}, "
             f"p={said_prob}). {vision_line}. Frames: {len(frames)} sampled "
             f"({manifest['scene_count']} scene, {manifest['floor_count']} "
             f"floor, max gap {manifest['max_gap_seconds']} s). "
             f"Vision read {vision['frames_read']} of {len(frames)} frames"
             + (" (capped)" if vision["capped"] else "") + ".",
             ""]
    if args.no_vision:
        lines += ["**DEGRADED — VISION NOT RUN.** This report has ears "
                  "only: no SHOWN-TEXT, no SEEN, no name corroboration.",
                  ""]
    elif vision["status"] == "PARTIAL":
        lines += ["**DEGRADED — VISION PARTIAL.** Some frames failed to "
                  "read; their entries are empty below and the errors are "
                  "listed at the end. Do not treat this report as complete.",
                  ""]
    lines += ["## SAID (transcribed locally, timestamps s)"]
    if said:
        for s in said:
            lines.append(f"- {s['start']}–{s['end']} \"{s['text']}\"")
    else:
        lines.append("- (no speech recovered)")
    lines += ["", "## SHOWN-TEXT (frames; NOT in the spoken track)"]
    if not reads:
        lines.append("- (vision not run)")
    for idx in sorted(reads, key=int):
        e = reads[idx]
        text = e.get("shown", "") or "(no read)"
        err = f" [error: {e['shown_error']}]" if "shown_error" in e else ""
        lines.append(f"- Frame {idx} @ {e['time']} s "
                     f"({e['source']}): {text}{err}")
    lines += ["", "## SEEN"]
    if not reads:
        lines.append("- (vision not run)")
    for idx in sorted(reads, key=int):
        e = reads[idx]
        text = e.get("seen", "") or "(no read)"
        err = f" [error: {e['seen_error']}]" if "seen_error" in e else ""
        lines.append(f"- Frame {idx} @ {e['time']} s: {text}{err}")
    lines += ["", "## Name corroboration (frame-recovered names)"]
    if not corroboration:
        lines.append("- No names recovered from frames.")
    for c in corroboration:
        flag = "" if c["status"] == "CORROBORATED" else \
            " — SINGLE-SOURCE, treat as unverified"
        lines.append(f"- {c['name']}: {c['status']} "
                     f"({', '.join(c['sources'])}){flag}")
    lines += ["", "## Numbers by channel"]
    lines.append(f"- Said only: "
                 f"{', '.join(single_channel_numbers['said_only']) or '—'}")
    lines.append(f"- Shown only: "
                 f"{', '.join(single_channel_numbers['shown_only']) or '—'}")
    if vision["errors"]:
        lines += ["", "## Vision errors"]
        lines += [f"- {e}" for e in vision["errors"]]
    lines += ["", f"Elapsed: {total_s} s. Report sidecar: report.json. "
              f"Frames + manifest: frames/."]
    (args.out / "WATCH-REPORT.md").write_text("\n".join(lines) + "\n")

    print(f"merge_watch: {len(said)} SAID segments, {len(frames)} frames, "
          f"vision {vision['frames_read']}/{len(frames)} "
          f"({vision['status'] if not args.no_vision else 'NOT RUN'}), "
          f"{len(corroboration)} names, {total_s}s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
