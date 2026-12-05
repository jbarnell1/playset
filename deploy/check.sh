#!/bin/sh
# Passes when the app answers. Hub and speaker being away is not a failure of the app.
cd "$(dirname "$0")" &&
docker compose exec -T playset /app/.venv/bin/python -c "
import json, os, urllib.request
port = os.environ.get('PLAYSET_PORT', '8080')
d = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=5))
raise SystemExit(0 if d['ok'] else 1)" </dev/null
