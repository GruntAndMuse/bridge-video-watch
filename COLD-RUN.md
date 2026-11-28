# Video-Watch V1.1 — cold-run checklist

For the grading desk. A cold run means: a fresh machine (or a
fresh directory), no help from the build desk, the package as shipped.
Work through it in order. Anything that fails gets named, not worked
around — a workaround that is not written down is a fail.

## Setup

1. Copy this directory to a fresh location. Do not copy anything else
   from the build desk — no venv, no models, no work directories.
   Put the copy on a real disk, not a small tmpfs: on the build desk's
   VM, /tmp is a 512 MB tmpfs and the venv alone is ~400 MB, so a cold
   copy there fails on disk space. Anywhere with a gigabyte free will do.
2. Run `./setup.sh` (add `--with-model` to also pull the vision seat).
   - ffmpeg + ffprobe must be found, or the run stops here.
   - The venv must install cleanly from `requirements.txt`.
   - Ollama must be found, or the run continues ears-only and says so.
3. Confirm the two scripts run: `.venv/bin/python scene_sampler.py --help`
   and `.venv/bin/python merge_watch.py --help` both exit 0.

## Gate 1 — sampler (determinism)

Run the sampler twice on the Flint reel
(facebook.com/reel/1094490966534433, or a local copy of it):

```sh
.venv/bin/python scene_sampler.py flint.mp4 --out /tmp/cold-sampler-1
.venv/bin/python scene_sampler.py flint.mp4 --out /tmp/cold-sampler-2
diff /tmp/cold-sampler-1/manifest.json /tmp/cold-sampler-2/manifest.json
```

**Pass:** the two manifests are identical; 17 frames total (2 scene,
15 floor); the biggest gap between consecutive frames is exactly 2.0 s.
**Fail:** any difference between runs, a gap over 2.0 s, or a missing
floor frame.

## Gate 2 — merge, ears only

```sh
.venv/bin/python merge_watch.py flint.mp4 --out /tmp/cold-merge --no-vision
```

**Pass:** exit 0; `WATCH-REPORT.md` exists; the header says
`DEGRADED — VISION NOT RUN`; all 9 SAID segments are present; the
report lists no vision frames as read. **Fail:** any SAID segment
missing, or a report that looks complete without vision.

## Gate 3 — merge, full pipeline (capped vision)

Requires Ollama + `qwen2.5vl:3b` (setup.sh --with-model).

```sh
.venv/bin/python merge_watch.py flint.mp4 --out /tmp/cold-full --max-vision-frames 1
```

**Pass:** exit 0; the one vision frame recovers the load-bearing facts
— repo name, apache-2.0 license, 103,369 downloads — with no
inventions; the report records exactly which frames were read and
flags single-source names as SINGLE-SOURCE; the SAID-vs-SHOWN
disagreement (voice "a hundred thousand" vs frame 103,369) shows in
the open. **Fail:** an invented fact, a single-source name presented
as corroborated, or a capped run that does not say it is capped.

## Gate 4 — Needle 2 (eyes, formal)

Repeat Gate 3 on the Needle 2 reel
(facebook.com/reel/1556370679009135). **Pass:** the vision seat
reproduces the SHOWN-TEXT channel formally — the load-bearing on-screen
text is recovered, tied to timestamps, with no inventions.

## Out of scope for this cold run

- **Sony-TV**: see DISPOSITION-SONY.md. It is a named open item, not
  part of this run's pass/fail.
- **Live/streaming, depth, Obscura**: not V1.

## Sign-off

When all four gates pass, the two desks sign off jointly (the acceptance
standard the maintainers set: the reviewers jointly decide "finished / good enough").
The sign-off names the package version, the machine it ran on, and the
Sony disposition as it stood. Nothing publishes until Dennis's green
flag — the publish gate is his, as for everything.
