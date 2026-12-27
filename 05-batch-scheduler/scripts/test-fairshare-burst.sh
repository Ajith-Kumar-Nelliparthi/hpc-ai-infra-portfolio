#!/usr/bin/env bash
set -euo pipefail

LOCAL_PORT="${LOCAL_PORT:-18001}"

mint_token() {
  local tenant="$1"
  kubectl exec -n slurm deploy/neuroscale-api -- python3 -c "
import os, time, jwt
now = int(time.time())
print(jwt.encode({'sub': 'demo', 'tenant': '$tenant', 'iat': now, 'exp': now + 600}, os.environ['API_JWT_SECRET'], algorithm='HS256'))
" | tr -d '\r\n'
}

ALPHA_TOKEN=$(mint_token "team-alpha")
BETA_TOKEN=$(mint_token "team-beta")

kubectl port-forward -n slurm svc/neuroscale-api "${LOCAL_PORT}:8000" >/tmp/neuroscale-burst-pf.log 2>&1 &
PF_PID=$!
trap 'kill "$PF_PID" 2>/dev/null || true' EXIT

for i in $(seq 1 15); do
  curl -sSf "http://localhost:${LOCAL_PORT}/health" >/dev/null 2>&1 && break
  sleep 1
done

submit() {
  local token="$1" name="$2" dur="$3"
  curl -sS -X POST "http://localhost:${LOCAL_PORT}/jobs" \
    -H "Authorization: Bearer ${token}" \
    -H 'Content-Type: application/json' \
    -d "{\"job_name\":\"${name}\",\"script\":\"#!/bin/bash\nsleep ${dur}\",\"partition\":\"all\",\"cpus\":2,\"memory_mb\":256,\"gpus\":0,\"time_limit\":\"00:05:00\"}"
  echo
}

echo "[burst] Submitting 2x 2-CPU jobs for team-alpha (GrpTRES=cpu=2 on 4-CPU node)..."
submit "$ALPHA_TOKEN" "alpha_job_1" 25
submit "$ALPHA_TOKEN" "alpha_job_2" 25

echo "[burst] Submitting 1x 2-CPU job for team-beta (should bypass alpha's queued burst)..."
submit "$BETA_TOKEN" "beta_job_1" 15

sleep 2
echo "[burst] Live Slurm queue (expect alpha_job_1=RUNNING, alpha_job_2=PENDING QOSGrpCpuLimit, beta_job_1=RUNNING):"
kubectl exec -n slurm slurm-controller-0 -c slurmctld -- \
  squeue -o "%.8i %.12j %.12a %.10q %.8T %.4C %.20R"
