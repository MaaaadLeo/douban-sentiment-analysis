#!/bin/bash
set -e
cd -- "$(dirname -- "$0")"
export PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/review-lens-pycache"
if ! python3 -c 'import fastapi, uvicorn, requests, bs4, jieba, snownlp, sklearn, playwright' 2>/dev/null; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
  runner=.venv/bin/python
else
  runner=python3
fi
printf '影像回声 http://127.0.0.1:8767\n'
exec "$runner" -m uvicorn app:app --host 127.0.0.1 --port 8767
