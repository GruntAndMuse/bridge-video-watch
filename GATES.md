# Video-Watch V1.1 — gate record

Frozen with the V1.1 package, 2026-11-27 (V1, 2026-11-26, plus the ffmpeg 9 fix: `-vsync 0` → `-fps_mode passthrough` in `scene_sampler.py`, line 76). The living record is
`video-watch-gates.md` on the build desk; this file is what the package
claims, and the cold run grades against it.

## What passed, on what

| Gate | What it covers | Result |
|---|---|---|
| G1 — Acquisition | yt-dlp pulls the file, no login | **PASS.** Flint reel, 2026-10-25: 3.69 MiB HD. |
| Ears | Local faster-whisper `base` transcription | **PROVEN in substance.** Flint reel, 2026-11-08: recovered every spoken claim, with only expected base-grade name garbles. Also proven as a checker of outgoing voice notes. Not yet a transcriber of record — a large-v3-class seat is still owed (outside V1). |
| G3 — Eyes, formal | Local vision seat (Qwen2.5-VL 3B via Ollama) reproducing the SHOWN-TEXT channel | **PASS on Needle 2**, 2026-11-10. On Flint, the seat recovered the exact load-bearing facts (repo name, apache-2.0 license, 103,369 downloads) with no inventions; RSS ≤ 5.24 GB. |
| Sampler (piece 1) | Scene-keyed sampler as real code | **PASS**, 2026-11-25. Flint reel: 17 frames (2 scene, 15 floor), biggest gap exactly 2.0 s; deterministic, identical manifest on re-run; synthetic hard cut caught at exactly 3.0 s; still videos hold the floor. |
| Merge (piece 2) | One command, video in, one WATCH REPORT out | **PASS**, 2026-11-25. Flint test: ears recovered all 9 SAID segments; sampler minted 17 frames; vision read 1 of 17 (capped) and recovered the exact repo name, license, and 103,369 downloads — the same load-bearing facts as the first watch. |

## Ground-truth reels

- **Flint** — facebook.com/reel/1094490966534433
- **Needle 2** — facebook.com/reel/1556370679009135
- **Sony-TV** — facebook.com/reel/1561361696026562 (see DISPOSITION-SONY.md)

## Still owed (not in V1, or open)

- **Sony disposition** — the gate as written cannot pass on the Sony reel
  (a 44-frame sweep verified it contains no load-bearing on-screen name).
  Joint call with the grading desk; see DISPOSITION-SONY.md. The cold run does not
  wait on it.
- **Large-v3-class Whisper seat** — strains an 8 GB VM; V1 ships the
  proven base ears with the seat ladder documented.
- **Second-prompt corroboration** — named in the settlement, not wired;
  corroboration counts SAID + other frames only.
- **Resume for long vision sweeps** — a full sweep is one long run.
- **Obscura web eye** — benched PASS with an asterisk, 2026-11-09;
  adoption is a separate joint call, not part of V1.
- **Live/streaming tiers and depth (ArduCam ToF)** — out of V1 scope.

## Bugs found and fixed in the build (kept here so the cold run need not re-find them)

- faster-whisper 1.2.1 decodes through PyAV, and this venv's PyAV rejects
  the call even for a plain WAV. Fix: decode the WAV with stdlib `wave` +
  numpy and hand the model a float32 array; no PyAV in the audio path.
  (ffmpeg pre-decode to 16 kHz mono WAV stays as the banked intermediate.)
- The numbers-by-channel list used `findall` on a regex with a capture
  group, which returns the group instead of the match. Fix: non-capturing
  group, plus a stop-list for UI-label words so the name table reads as
  names, not vocabulary.
- ffmpeg's select pass exits non-zero with "Nothing was written" when a
  video has zero scene changes — a valid empty result, now handled, not a
  failure.
