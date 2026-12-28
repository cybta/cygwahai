#!/bin/sh
# Starts Cygwah on a Mac: the model (port 5001) and the chat page (http://127.0.0.1:5002).
# Ctrl+C stops what this script started. A model already running on 5001 is reused.
cd "$(dirname "$0")" || exit 1
if ! curl -s -m 2 http://127.0.0.1:5001/api/v1/model >/dev/null; then
  # Each model's settings are in profiles/mac/. Click the model name in the page to switch.
  ./koboldcpp-mac-arm64 --config profiles/mac/everyday.kcpps &
  trap 'kill $! 2>/dev/null' EXIT INT TERM
fi
(sleep 3 && open http://127.0.0.1:5002/) &
.venv/bin/python bridge/server.py
