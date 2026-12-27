#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

CLUSTER_NAME="${CLUSTER_NAME:-hpc-cluster}"
IMAGE_TAG="${IMAGE_TAG:-v13}"
JWT_LIFESPAN="${JWT_LIFESPAN:-86400}"
MARIADB_PASS="${MARIADB_PASS:-neuroscale-slurm-db-pass}"
API_JWT_SECRET="${API_JWT_SECRET:-neuroscale-dev-api-secret-change-in-prod}"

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

echo "=== 3. Deploying Lightweight MariaDB for Slurm Accounting ==="
kubectl create namespace slurm --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic mariadb-password -n slurm \
  --from-literal=password="$MARIADB_PASS" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f "$ROOT_DIR/slurm/mariadb.yaml"
kubectl wait --for=condition=Ready pod/mariadb-0 -n slurm --timeout=180s

echo "=== 4. Installing/Upgrading Slurm + slurmdbd (Multifactor Fairshare) ==="
helm upgrade --install slurm \
  oci://ghcr.io/slinkyproject/charts/slurm \
  --version 1.3.1 \
  --namespace=slurm \
  -f "$ROOT_DIR/slurm/values-accounting.yaml"

echo "=== 5. Waiting for Slurm & slurmdbd Daemons ==="
kubectl wait --for=condition=Ready pod/slurm-accounting-0 -n slurm --timeout=240s
"$SCRIPT_DIR/wait-for-slurm.sh"

echo "=== 6. Initializing Fairshare Accounts & GrpTRES QoS Policies ==="
"$SCRIPT_DIR/init-slurm-policies.sh"

echo "=== 7. Minting SLURM_JWT & API Auth Secrets ==="
SLURM_JWT=$(kubectl exec -n slurm slurm-controller-0 -c slurmctld -- \
  scontrol token lifespan="$JWT_LIFESPAN" | sed 's/^SLURM_JWT=//' | tr -d '\r\n')

kubectl create secret generic neuroscale-slurm-jwt -n slurm \
  --from-literal=SLURM_JWT="$SLURM_JWT" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic neuroscale-api-auth -n slurm \
  --from-literal=API_JWT_SECRET="$API_JWT_SECRET" \
  --dry-run=client -o yaml | kubectl apply -f -

echo "=== 8. Building & Loading neuroscale-api:$IMAGE_TAG ==="
docker build -t "neuroscale-api:$IMAGE_TAG" "$ROOT_DIR/api"
kind load docker-image "neuroscale-api:$IMAGE_TAG" --name "$CLUSTER_NAME"

echo "=== 9. Deploying batch-platform Helm Chart ==="
helm upgrade --install batch-platform "$ROOT_DIR/charts/batch-platform" \
  --namespace slurm \
  --set "image.tag=$IMAGE_TAG" \
  --wait

echo "=== Bootstrap Complete ==="
kubectl get pods -n slurm
