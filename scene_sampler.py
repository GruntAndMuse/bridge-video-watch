#!/usr/bin/env python3
# scene_sampler.py — Video-Watch scene-keyed sampler (bridge V1, piece 1)
#
# MIT License — GruntAndMuse. Free to use, improve, keep going forever.
#
# Dennis's design (adopted into the Video-Watch spec 2026-10-25): the
# pipeline watches for scene/background changes and mints ONE canonical
# frame per change, instead of a flood of near-duplicate frames. Two
# layers: ffmpeg frame-difference for hard cuts here, plus the vision
# seat judging semantic changes against noise and deduplicating later.
#
# Rules enforced here, from the spec and the joint settlements:
#   * Density floor: 1 frame per 2 seconds, NEVER scene-gated below.
#     The floor frames are the skeleton and are never dropped; scene
#     frames are always added. A scene change landing near a floor tick
#     costs one extra vision call, never a gap over the floor.
#   * Audio is NEVER scene-gated. This tool touches frames only; the
#     merge script handles audio separately.
#   * Every frame carries its source (scene-change or density-floor) in
#     the manifest, so later claims can cite which layer minted it.
#
# Language choice (house Rust policy, 2026-11-20): Python, because the
# ecosystem is the point here — the bridge pipeline is Python
# (faster-whisper, yt-dlp, Ollama calls) and this tool is a thin,
# auditable wrapper over ffmpeg/ffprobe. No new dependencies beyond
# ffmpeg and the Python standard library.
#
# Usage:
#   scene_sampler.py VIDEO --out DIR [--scene-threshold 0.4]
#                          [--floor 2.0] [--quality 2]
# Output: DIR/frame_001.jpg ... plus DIR/manifest.json.
# Exit 0 on success, 2 on usage/dependency/input error.

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SHOWINFO_RE = re.compile(r"pts_time:([0-9.]+)")


def fail(msg):
    """Die with a message on stderr and exit code 2."""
    print(f"scene_sampler: {msg}", file=sys.stderr)
    sys.exit(2)


def run(cmd, what):
    """Run a command, return CompletedProcess; die cleanly on failure."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        fail(f"{what} failed — {cmd[0]} not found on PATH")
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        fail(f"{what} failed:\n" + "\n".join(tail))
    return proc


def extract_pass(video, out_dir, filter_chain, quality):
    """One ffmpeg pass: select frames by filter, return [(time, Path)].

    Timestamps come from showinfo pts_time, parsed in output order —
    the Nth showinfo line is the Nth frame written, so no frame-number
    or fps assumption is ever made.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(out_dir / "pass_%03d.jpg")
    cmd = [
        "ffmpeg", "-hide_banner", "-y", "-v", "info",
        "-i", str(video),
        "-vf", f"{filter_chain},showinfo",
        "-fps_mode", "passthrough", "-q:v", str(quality), pattern,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        fail("ffmpeg pass failed — ffmpeg not found on PATH")
    if proc.returncode != 0:
        # A select filter that matches nothing makes ffmpeg exit
        # non-zero with "Nothing was written into output file" — that
        # is a valid empty result (e.g. a static video has no cuts),
        # not a failure. Anything else is a real error.
        if "Nothing was written into output file" in (proc.stderr or ""):
            return []
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        fail(f"ffmpeg pass ({filter_chain}) failed:\n" + "\n".join(tail))
    times = [float(m.group(1)) for m in SHOWINFO_RE.finditer(proc.stderr)]
    files = sorted(out_dir.glob("pass_*.jpg"))
    if len(times) != len(files):
        fail(
            f"showinfo lines ({len(times)}) != frames "
            f"written ({len(files)}) for pass ({filter_chain}) — refusing "
            "to guess the pairing"
        )
    return list(zip(times, files))


def main():
    ap = argparse.ArgumentParser(
        description="Mint canonical scene-keyed frames from a video: "
        "one per scene change plus a density floor of one frame per "
        "N seconds, never scene-gated below."
    )
    ap.add_argument("video", type=Path, help="input video file")
    ap.add_argument("--out", type=Path, required=True,
                    help="output directory (created if missing)")
    ap.add_argument("--scene-threshold", type=float, default=0.4,
                    help="ffmpeg scene-change threshold 0..1 (default 0.4)")
    ap.add_argument("--floor", type=float, default=2.0,
                    help="density floor: one frame per N seconds "
                    "(default 2.0; never scene-gated below)")
    ap.add_argument("--quality", type=int, default=2,
                    help="JPEG quality 1..31, lower is better (default 2)")
    args = ap.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        fail("ffmpeg and ffprobe must be on PATH")
    if not args.video.is_file():
        fail(f"no such file: {args.video}")
    if not (0.0 < args.scene_threshold <= 1.0):
        fail("--scene-threshold must be in (0, 1]")
    if args.floor <= 0:
        fail("--floor must be > 0")
    if not (1 <= args.quality <= 31):
        fail("--quality must be in 1..31")

    proc = run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(args.video)],
        "ffprobe duration",
    )
    try:
        duration = float(proc.stdout.strip())
    except ValueError:
        fail("ffprobe returned no duration")
    if duration <= 0:
        fail("video has zero duration")

    tmp = args.out / ".tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    scene_dir = tmp / "scene"
    floor_dir = tmp / "floor"

    scene = [(t, p) for t, p in extract_pass(
        args.video, scene_dir,
        f"select='gt(scene,{args.scene_threshold})'", args.quality)]
    floor = [(t, p) for t, p in extract_pass(
        args.video, floor_dir,
        f"fps=1/{args.floor}", args.quality)]

    # Merge: floor frames are the skeleton and are never dropped;
    # scene frames are always added. No dedupe in v1 — the vision seat
    # dedups semantically downstream, and dropping a floor frame to
    # "save" a near-duplicate could open a gap over the floor.
    frames = sorted(
        [(t, p, "scene") for t, p in scene]
        + [(t, p, "floor") for t, p in floor]
    )
    if not any(abs(t) < 1e-6 for t, _, _ in frames):
        fail("no frame at t=0 — refusing to emit a "
             "manifest without the first frame")

    args.out.mkdir(parents=True, exist_ok=True)
    manifest_frames = []
    for i, (t, src_path, source) in enumerate(frames, start=1):
        name = f"frame_{i:03d}.jpg"
        shutil.copyfile(src_path, args.out / name)
        manifest_frames.append({
            "index": i, "file": name,
            "time": round(t, 3), "source": source,
        })
    shutil.rmtree(tmp)

    # Verify the floor holds on the emitted set.
    times = [f["time"] for f in manifest_frames]
    gaps = [round(b - a, 3) for a, b in zip(times, times[1:])]
    max_gap = max(gaps) if gaps else 0.0
    floor_ok = max_gap <= args.floor + 1e-6

    manifest = {
        "video": str(args.video),
        "duration": round(duration, 3),
        "scene_threshold": args.scene_threshold,
        "floor_seconds": args.floor,
        "frames": manifest_frames,
        "frame_count": len(manifest_frames),
        "scene_count": sum(1 for f in manifest_frames
                           if f["source"] == "scene"),
        "floor_count": sum(1 for f in manifest_frames
                           if f["source"] == "floor"),
        "max_gap_seconds": max_gap,
        "floor_holds": floor_ok,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n")

    print(f"scene_sampler: {len(manifest_frames)} frames "
          f"({manifest['scene_count']} scene, {manifest['floor_count']} floor) "
          f"from {duration:.2f}s of video -> {args.out}")
    print(f"scene_sampler: max gap {max_gap:.3f}s "
          f"(floor {args.floor}s) — floor holds: {floor_ok}")
    if not floor_ok:
        fail("density floor violated — see manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
