#!/usr/bin/env bash
set -euo pipefail
export COMPOSE_PROJECT_NAME=paydesk-private
export STRIPE_SECRET_KEY=''
: "${DB_PASSWORD:?Set DB_PASSWORD}"
[[ "$DB_PASSWORD" =~ ^[a-fA-F0-9]{48,}$ ]]
export JWT_SIGNING_KEY="$(openssl rand -hex 48)"
docker compose build assistant worker
docker compose up -d --wait db cache ollama
for model in nomic-embed-text qwen2.5:3b; do
  docker compose exec -T ollama ollama pull "$model"
done
docker compose run --rm -T assistant python -c 'import app; app.local_index()'
hashes=$(python3 - <<'PY' | docker compose run --rm -T assistant python provision.py
import os,json
a,b=os.environ['ANALYST_CODE'],os.environ['REVIEWER_CODE']
assert a!=b and min(len(a),len(b))>=24
print(json.dumps(dict(analyst=a,reviewer=b)))
PY
)
ANALYST_HASH=$(python3 -c 'import json,sys;print(json.load(sys.stdin)["ANALYST_HASH"])' <<<"$hashes")
REVIEWER_HASH=$(python3 -c 'import json,sys;print(json.load(sys.stdin)["REVIEWER_HASH"])' <<<"$hashes")
export ANALYST_HASH REVIEWER_HASH
docker compose up -d worker assistant
curl -fsS --retry 15 --retry-connrefused --retry-delay 2 http://127.0.0.1:8001/ready
python3 - <<'PY'
import benchmark as b,os
b.TOKEN=b.call('session',dict(role='analyst',password=os.environ['ANALYST_CODE']))['token']
assert 'Ollama' in b.call('health')['mode']
assert b.call('ask',dict(payment='demo_1',question='Where is my receipt?'))['semantic']
PY
