#!/bin/bash
# setup.sh — prepare a machine to run Video-Watch V1.
#
#   ./setup.sh [--with-model]
#
# What it does:
#   1. Checks ffmpeg and ffprobe are on PATH (the sampler needs both).
#   2. Creates .venv here and installs requirements.txt into it.
#   3. Checks for `ollama` on PATH. With --with-model it also pulls the
#      vision seat (qwen2.5vl:3b, ~2 GB); without it, it prints the
#      pull command for later. The vision model is NOT bundled with
#      this package — the package ships code, not models.
#   4. Prints the first commands to try (see COLD-RUN.md).
#
# Nothing here touches the network except pip and (with --with-model)
# the Ollama model pull. Nothing leaves the machine at run time: the
# ears and the eyes are both local.
set -e
cd "$(dirname "$0")"
WITH_MODEL=0
[ "${1:-}" = "--with-model" ] && WITH_MODEL=1

command -v ffmpeg >/dev/null || { echo "setup: ffmpeg not found on PATH — install it first (e.g. apt install ffmpeg)."; exit 2; }
command -v ffprobe >/dev/null || { echo "setup: ffprobe not found on PATH — it ships with ffmpeg."; exit 2; }
echo "setup: ffmpeg + ffprobe found."

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
    echo "setup: created .venv."
fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
echo "setup: Python dependencies installed."

if command -v ollama >/dev/null; then
    echo "setup: ollama found."
    if [ "$WITH_MODEL" = "1" ]; then
        ollama pull qwen2.5vl:3b
        echo "setup: vision seat pulled (qwen2.5vl:3b)."
    else
        echo "setup: vision model not pulled yet — run: ollama pull qwen2.5vl:3b"
        echo "       (or re-run this script with --with-model)"
    fi
else
    echo "setup: ollama NOT found on PATH — install it from https://ollama.com,"
    echo "       then: ollama pull qwen2.5vl:3b"
    echo "       Until then, merge_watch.py still runs with --no-vision and"
    echo "       marks its report DEGRADED — VISION NOT RUN."
fi

echo ""
echo "Try it:"
echo "  .venv/bin/python scene_sampler.py <video> --out /tmp/frames-test"
echo "  .venv/bin/python merge_watch.py <video> --out /tmp/watch-test --no-vision"
echo "Full cold-run checklist: COLD-RUN.md"
