#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${SLURM_NAMESPACE:-slurm}"
TIMEOUT="${WAIT_TIMEOUT:-240s}"

echo "[wait] Waiting for Slurm controller, worker, and restapi pods in namespace '$NAMESPACE'..."
kubectl wait --for=condition=Ready pod/slurm-controller-0 -n "$NAMESPACE" --timeout="$TIMEOUT"
kubectl wait --for=condition=Ready pod/slurm-worker-slinky-0 -n "$NAMESPACE" --timeout="$TIMEOUT"
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/component=restapi -n "$NAMESPACE" --timeout="$TIMEOUT" 2>/dev/null \
  || kubectl rollout status deployment/slurm-restapi -n "$NAMESPACE" --timeout="$TIMEOUT"

echo "[wait] Waiting for Slurm node to register in 'sinfo'..."
for i in $(seq 1 30); do
  if kubectl exec -n "$NAMESPACE" slurm-controller-0 -c slurmctld -- sinfo -h 2>/dev/null | grep -qE "idle|mix|alloc"; then
    echo "[wait] Slurm cluster is ready:"
    kubectl exec -n "$NAMESPACE" slurm-controller-0 -c slurmctld -- sinfo
    exit 0
  fi
  sleep 3
done

echo "[wait] Timed out waiting for Slurm compute node in sinfo." >&2
exit 1