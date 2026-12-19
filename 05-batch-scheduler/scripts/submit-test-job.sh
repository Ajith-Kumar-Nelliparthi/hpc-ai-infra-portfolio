#!/usr/bin/env bash
set -euo pipefail

LOCAL_PORT="${LOCAL_PORT:-18000}"

echo "[test] Starting temporary port-forward on localhost:$LOCAL_PORT..."
kubectl port-forward -n slurm svc/neuroscale-api "${LOCAL_PORT}:8000" >/tmp/neuroscale-pf.log 2>&1 &
PF_PID=$!
trap 'kill "$PF_PID" 2>/dev/null || true' EXIT

sleep 2

echo "[test] Submitting job to POST /jobs..."
RESP=$(curl -sS -X POST "http://localhost:${LOCAL_PORT}/jobs" \
  -H 'Content-Type: application/json' \
  -d '{
    "job_name": "smoke_test_job",
    "script": "#!/bin/bash\necho Hello from NeuroScale test!\nhostname\nsleep 5",
    "partition": "all",
    "cpus": 1,
    "memory_mb": 256,
    "gpus": 0,
    "time_limit": "00:05:00"
  }')

echo "[test] API Response: $RESP"

JOB_UUID=$(python3 -c 'import sys,json; print(json.load(sys.stdin)["job_id"])' <<< "$RESP")
SLURM_ID=$(python3 -c 'import sys,json; print(json.load(sys.stdin)["slurm_job_id"])' <<< "$RESP")

echo "[test] Waiting for Slurm job $SLURM_ID to finish..."
sleep 8

echo "[test] Slurm job details:"
kubectl exec -n slurm slurm-controller-0 -c slurmctld -- scontrol show job "$SLURM_ID"

echo "[test] Worker stdout (/tmp/${JOB_UUID}-${SLURM_ID}.out):"
kubectl exec -n slurm slurm-worker-slinky-0 -c slurmd -- cat "/tmp/${JOB_UUID}-${SLURM_ID}.out"