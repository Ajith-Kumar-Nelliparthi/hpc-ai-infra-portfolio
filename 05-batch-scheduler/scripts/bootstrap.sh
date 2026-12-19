#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

CLUSTER_NAME="${CLUSTER_NAME:-hpc-cluster}"
IMAGE_TAG="${IMAGE_TAG:-v9}"
JWT_LIFESPAN="${JWT_LIFESPAN:-86400}"

echo "=== 1. Ensuring kind cluster '$CLUSTER_NAME' exists ==="
if ! kind get clusters | grep -qx "$CLUSTER_NAME"; then
  kind create cluster --config "$ROOT_DIR/kind/cluster-config.yaml"
else
  echo "Cluster '$CLUSTER_NAME' already exists, skipping creation."
fi

echo "=== 2. Installing Slinky CRDs & Operator ==="
helm upgrade --install slurm-operator-crds \
  oci://ghcr.io/slinkyproject/charts/slurm-operator-crds

helm upgrade --install slurm-operator \
  oci://ghcr.io/slinkyproject/charts/slurm-operator \
  --set 'certManager.enabled=false' \
  --namespace=slinky \
  --create-namespace \
  --wait

echo "=== 3. Installing/Upgrading Slurm Cluster ==="
helm upgrade --install slurm \
  oci://ghcr.io/slinkyproject/charts/slurm \
  --namespace=slurm \
  --create-namespace \
  --set-json 'nodesets={"slinky":{}}' \
  --set 'partitions.all.enabled=true'

echo "=== 4. Waiting for Slurm Daemons ==="
"$SCRIPT_DIR/wait-for-slurm.sh"

echo "=== 5. Minting SLURM_JWT Secret ==="
SLURM_JWT=$(kubectl exec -n slurm slurm-controller-0 -c slurmctld -- \
  scontrol token lifespan="$JWT_LIFESPAN" | sed 's/^SLURM_JWT=//' | tr -d '\r\n')

kubectl create secret generic neuroscale-slurm-jwt \
  -n slurm \
  --from-literal=SLURM_JWT="$SLURM_JWT" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "=== 6. Building & Loading neuroscale-api:$IMAGE_TAG ==="
docker build -t "neuroscale-api:$IMAGE_TAG" "$ROOT_DIR/api"
kind load docker-image "neuroscale-api:$IMAGE_TAG" --name "$CLUSTER_NAME"

echo "=== 7. Deploying batch-platform Helm Chart ==="
helm upgrade --install batch-platform "$ROOT_DIR/charts/batch-platform" \
  --namespace slurm \
  --set "image.tag=$IMAGE_TAG" \
  --wait

echo "=== Bootstrap Complete ==="
kubectl get pods -n slurm