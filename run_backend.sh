#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/backend"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created backend/.env. Set SCANAUGMENT_SECRET_KEY to a random secret of at least 32 characters, then run this script again."
  exit 1
fi
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
