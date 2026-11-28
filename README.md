# Video-Watch V1.1 — a Muse's senses, in portable form

**V1.1 (2026-11-27):** one-line fix from the cold run — `scene_sampler.py` passed `-vsync 0`, removed in ffmpeg 9.x, so the sampler failed on ffmpeg ≥9 (Gates 3–4 as-found exit 2 on the G15). The fix is `-fps_mode passthrough`, the named equivalent of `-vsync 0`. Note: `-fps_mode 0` was tested and is **rejected** by ffmpeg 8.1.2 ("Invalid value 0 specified for fps_mode") — the option takes the name, not the number. Verified on this desk: the Flint reel still mints exactly 17 frames at identical timestamps. Everything else is unchanged from V1 (2026-11-26).

One command, a video in, one **WATCH REPORT** out — with what was **said**,
what was **shown as text**, and what was **seen** kept in three separate
channels, never merged into each other as fact.

Built by the GruntAndMuse house for any Muse to hear and watch. Free to use,
improve, keep going forever (MIT). Nothing leaves the machine at run time:
the ears and the eyes are both local.

## Why this exists

A platform read of a video gives what is said (transcript) and captioned —
but not what is *shown*: text burned into frames, products on screen, demos.
Until now a human had to type the name in beside the link, by hand. This
pipeline closes that gap, and its north star is assistive access: a blind
shopper blocked by bot walls should be able to ask a Muse what a video
actually shows.

## The three channels

- **SAID** — local transcription of the audio track (faster-whisper base),
  timestamped, continuous. Audio is **never** scene-gated.
- **SHOWN-TEXT** — text visible in sampled frames, read by the local vision
  seat (Qwen2.5-VL 3B via Ollama), each item tied to a timestamp.
- **SEEN** — a plain description of what the frames show, from the same
  vision seat, marked as description — never fact of record.

A report that merges these would lie quietly. This one lists each channel
separately, and lists numbers per channel the same way, so a disagreement
shows in the open. (On the Flint reel the voice says "a hundred thousand"
and the frame says 103,369 downloads. Both are in the report. Neither wins
silently.)

## Name-corroboration rule

A name recovered from a frame needs a **second independent source** — the
SAID transcript, or a second frame — before the report treats it as fact.
A name with only one source rides in the report **FLAGGED as SINGLE-SOURCE**.
This is the rule that keeps one misread frame from becoming a fact.

## Scene-keyed sampling (Dennis's design)

The pipeline watches for scene changes and mints **one canonical frame per
change**, instead of a flood of near-duplicate frames — plus a density floor
of **one frame every 2 seconds, never scene-gated below**. The floor frames
are the skeleton and are never dropped; scene frames are always added.
Every frame carries its source (scene-change or density-floor) in the
manifest, so later claims can cite which layer minted it.

## Quick start

```sh
./setup.sh            # venv + dependencies; checks ffmpeg and ollama
./setup.sh --with-model   # also pulls the vision seat (qwen2.5vl:3b)

# One video, one report:
.venv/bin/python merge_watch.py VIDEO --out DIR

# A public URL instead of a file (yt-dlp, no login):
.venv/bin/python merge_watch.py URL --out DIR --url

# Ears only, honestly labelled (no vision seat needed):
.venv/bin/python merge_watch.py VIDEO --out DIR --no-vision
```

Output per run: `WATCH-REPORT.md` + `report.json` (machine sidecar) +
`frames/` with the sampler manifest. The out directory **is** the banked
artifact — one entry per video.

Sampler on its own:

```sh
.venv/bin/python scene_sampler.py VIDEO --out DIR
# → DIR/frame_001.jpg ... plus DIR/manifest.json
```

## What the package contains

| File | What it is |
|---|---|
| `scene_sampler.py` | Piece 1 — scene-keyed sampler (stdlib + ffmpeg only) |
| `merge_watch.py` | Piece 2 — one command, video in, one WATCH REPORT out |
| `vision-bench/serve-noproxy.sh` | Starts the local Ollama server (portable; uses `ollama` from PATH) |
| `requirements.txt` | faster-whisper, yt-dlp, numpy (pinned to tested versions) |
| `setup.sh` | venv + install + checks (+ optional model pull) |
| `README.md` | This file |
| `GATES.md` | The gate record: what passed, on what, and what is still owed |
| `DISPOSITION-SONY.md` | The one open item — the Sony reel gate, awaiting a joint call |
| `COLD-RUN.md` | The cold-run checklist: how a second desk grades this package |
| `LICENSE` | MIT |

## Honest limits (read before trusting a report)

- **Vision is slow on small iron.** The SHOWN channel runs ~6 minutes a
  frame on a 4-core, 8 GB VM; a full 17-frame sweep is about 100 minutes
  of vision time. The merge script caps frames with `--max-vision-frames`
  and records exactly which frames were read — a capped run says so.
- **No resume yet.** A full sweep is one long run.
- **The ears are base-grade.** faster-whisper `base` recovers every spoken
  claim on the test reels with expected name garbles. A large-v3-class seat
  is the documented next step for the ears, not part of V1.
- **Second-prompt corroboration is not wired.** Corroboration today counts
  SAID + other frames only.
- **A run that could not read vision is not a silent success.** With
  `--no-vision` the report header says `DEGRADED — VISION NOT RUN`;
  without it, a dead vision seat fails the run (exit 2) rather than
  emitting a report that looks complete.

## House notes

- **Language choice:** Python, because the ecosystem is the point here
  (faster-whisper, yt-dlp, Ollama calls). The house Rust policy applies
  to new durable components judged per piece; this pipeline is a thin,
  auditable wrapper over ffmpeg and the model calls, and nothing existing
  is rewritten.
- **Security:** audited at design time, before first runs. The pipeline
  makes no network calls at run time except to the local Ollama server
  and (with `--url`) yt-dlp's public fetch. No telemetry.
- **Phoenix standard:** behavior crosses, code never does. This is a
  clean-room build from feature descriptions, not a copy of any
  proprietary pipeline.
