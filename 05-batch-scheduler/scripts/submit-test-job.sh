#!/usr/bin/env bash
set -euo pipefail

LOCAL_PORT="${LOCAL_PORT:-18000}"

echo "[test] Minting short-lived team-alpha Bearer JWT via neuroscale-api pod..."
API_TOKEN=$(kubectl exec -n slurm deploy/neuroscale-api -- python3 -c '
import os, time, jwt
now = int(time.time())
print(jwt.encode({"sub": "smoke-test", "tenant": "team-alpha", "iat": now, "exp": now + 600}, os.environ["API_JWT_SECRET"], algorithm="HS256"))
' | tr -d '\r\n')

echo "[test] Starting temporary port-forward on localhost:$LOCAL_PORT..."
kubectl port-forward -n slurm svc/neuroscale-api "${LOCAL_PORT}:8000" >/tmp/neuroscale-pf.log 2>&1 &
PF_PID=$!
trap 'kill "$PF_PID" 2>/dev/null || true' EXIT

for i in $(seq 1 15); do
  if curl -sSf "http://localhost:${LOCAL_PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "[test] Checking unauthenticated request is rejected (expect 401)..."
CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "http://localhost:${LOCAL_PORT}/jobs" \
  -H 'Content-Type: application/json' \
  -d '{"job_name":"unauth","script":"#!/bin/bash\necho no","partition":"all"}' || true)
echo "[test] Unauthenticated response HTTP $CODE"
test "$CODE" = "401"

echo "[test] Submitting authenticated job as team-alpha..."
RESP=$(curl -sS -X POST "http://localhost:${LOCAL_PORT}/jobs" \
  -H "Authorization: Bearer ${API_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{
    "job_name": "smoke_test_job",
    "script": "#!/bin/bash\necho Hello from team-alpha!\nhostname\nsleep 5",
    "partition": "all",
    "cpus": 1,
    "memory_mb": 256,
    "gpus": 0,
    "time_limit": "00:05:00"
  }')
echo "[test] API Response: $RESP"

JOB_UUID=$(python3 -c 'import sys,json; print(json.load(sys.stdin)["job_id"])' <<< "$RESP")
SLURM_ID=$(python3 -c 'import sys,json; print(json.load(sys.stdin)["slurm_job_id"])' <<< "$RESP")

sleep 8
echo "[test] Slurm job details (check Account=team-alpha):"
kubectl exec -n slurm slurm-controller-0 -c slurmctld -- scontrol show job "$SLURM_ID"

echo "[test] Worker stdout (/tmp/${JOB_UUID}-${SLURM_ID}.out):"
kubectl exec -n slurm slurm-worker-slinky-0 -c slurmd -- cat "/tmp/${JOB_UUID}-${SLURM_ID}.out"
