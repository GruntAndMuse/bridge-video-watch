#!/bin/bash
# serve-noproxy.sh — start Ollama for the bridge vision seat.
#
# Portable version (Video-Watch V1 package). Uses `ollama` from PATH and
# whatever OLLAMA_MODELS the machine already has (default: ~/.ollama/models).
# Unsets proxies so the local server is reached directly, and binds the
# same port the merge script expects by default (127.0.0.1:11435).
#
# The original on this desk's VM hard-codes a bundled Ollama binary and
# model directory; this version deliberately does not — the package ships
# code, not a 14 GB model. Install Ollama (https://ollama.com), then:
#   ollama pull qwen2.5vl:3b
# ...or run setup.sh --with-model and let it do that step.
set -e
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11435}"
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY
exec ollama serve
