# NeuroScale – Cloud-Native HPC Batch Scheduler

NeuroScale is a cloud-native HPC batch job submission platform that exposes a RESTful **FastAPI** control plane in front of a **Slurm** workload cluster running natively on **Kubernetes** via **Slinky** (SchedMD's Kubernetes Slurm Operator).

It bridges modern cloud-native APIs and Kubernetes orchestration with traditional HPC batch scheduling—allowing users and AI/ML pipelines to submit, configure, and track Slurm batch jobs over HTTP without needing local Slurm binaries or host-level authentication daemons.

---

## Architecture

```text
Client (Swagger UI / curl / ML Pipeline)
   │  HTTP POST /jobs (JSON)
   ▼
[kubectl port-forward / ClusterIP Service :8000]
   │
   ▼
Kubernetes Cluster (kind: hpc-cluster)
┌─────────────────────────────────────────────────────────────────────────┐
│  Namespace: slinky                                                      │
│    slurm-operator & webhook ──(reconciles CRDs into Slurm pods)──────┐  │
│                                                                      │  │
│  Namespace: slurm                                                    ▼  │
│    ┌───────────────────┐   HTTP + X-SLURM-USER-TOKEN (JWT)              │
│    │  neuroscale-api   │ ──────────────────────────────────────┐        │
│    │ (FastAPI + httpx) │                                       ▼        │
│    └───────────────────┘                             ┌────────────────┐ │
│              ▲                                       │  slurm-restapi │ │
│              │ mounts Secret                         │  (slurmrestd)  │ │
│    ┌─────────┴──────────┐                            │    v0.0.44     │ │
│    │neuroscale-slurm-jwt│                            └───────┬────────┘ │
│    └────────────────────┘                  internal Slurm RPC│          │
│                                            (auth/slurm)      ▼          │
│                                                      ┌────────────────┐ │
│                                                      │slurm-controller│ │
│                                                      │  (slurmctld)   │ │
│                                                      └───────┬────────┘ │
│                                                              │          │
│                                             dispatches job   ▼          │
│                                                      ┌────────────────┐ │
│                                                      │ slurm-worker-0 │ │
│                                                      │   (slurmd)     │ │
│                                                      └────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

### Key Components
* **`neuroscale-api` (FastAPI + Pydantic + `httpx`)**: Validates job payloads (`job_name`, `script`, `partition`, `cpus`, `memory_mb`, `gpus`, `time_limit`) and translates requests into Slurm REST API (`v0.0.44`) calls.
* **Slinky Operator (`slurm-operator` & CRDs)**: Manages Slurm cluster resources (`Controller`, `NodeSet`, `RestApi`) declaratively inside Kubernetes.
* **Slurm Control Plane & Compute (`26.05.6`)**:
  * `slurm-controller-0` (`slurmctld`): Schedules jobs and manages cluster state.
  * `slurm-worker-slinky-0` (`slurmd`): Compute node (`slinky-0`, `all` partition) executing submitted batch scripts.
  * `slurm-restapi` (`slurmrestd`): OpenAPI `v0.0.44` gateway exposing Slurm over HTTP on port `6820`.

### Architectural Design Decision: REST + JWT over `sbatch` + MUNGE
Traditional bare-metal Slurm clusters rely on `sbatch` CLI binaries paired with **MUNGE** (`munged` + `/etc/munge/munge.key`). In contrast, Slinky deploys modern Slurm (`26.05.6`) configured with **`auth/slurm`** (`slurm-auth-slurm`) for internal cluster RPCs and **`auth/jwt`** (`slurm-auth-jwt`) for external API clients.

Instead of embedding OS-specific `slurm-client` packages or host daemons (`munged`/`sackd`) inside the API container, `neuroscale-api` communicates asynchronously/synchronously over HTTP with `slurm-restapi` using a short-lived JWT injected via a Kubernetes `Secret` (`neuroscale-slurm-jwt`). This keeps the API container stateless, lightweight, and decoupled from Slurm RPC binary versions.

---

## Project Structure

```text
05-batch-scheduler/
├── api/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI entrypoint
│   │   ├── auth.py              # Auth helpers
│   │   ├── models.py            # Pydantic schemas
│   │   ├── slurm_client.py      # httpx client for slurm-restapi (v0.0.44)
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── health.py        # Health check endpoints
│   │       └── jobs.py          # Job submission & status endpoints
│   ├── requirements.txt
│   └── Dockerfile
├── charts/
│   └── batch-platform/
│       ├── Chart.yaml
│       ├── values.yaml
│       └── templates/
│           └── api-deployment.yaml
├── kind/
│   └── cluster-config.yaml
├── scripts/
│   ├── bootstrap.sh             # Full cluster + Slinky + API setup
│   ├── wait-for-slurm.sh        # Waits for Slurm pods & idle node in sinfo
│   └── submit-test-job.sh       # End-to-end smoke test
└── README.md
```

---

## Prerequisites

* **Docker**
* **kind** (Kubernetes in Docker, tested with `kindest/node:v1.34.0`)
* **kubectl**
* **Helm** (`v3+` with OCI registry support)

---

## Quickstart

### 1. Bootstrap Everything
```bash
./scripts/bootstrap.sh
```
This creates the kind cluster (hpc-cluster), installs Slinky CRDs/Operator/Slurm (with slinky-0 worker in partition all), mints SLURM_JWT into neuroscale-slurm-jwt, builds and loads neuroscale-api, and deploys the batch-platform Helm chart.

### 2. Run the End-to-End Smoke Test
```bash
./scripts/submit-test-job.sh
```
Submits a test batch job via POST /jobs, inspects scontrol show job, and prints stdout from slurm-worker-slinky-0.

### 3. Interactive Swagger UI
```bash
kubectl port-forward -n slurm svc/neuroscale-api 8000:8000
```
Open http://localhost:8000/docs and test POST /jobs with "partition": "all".

## Pausing & Resuming
```bash
# Pause (frees CPU/RAM, preserves cluster state)
docker stop hpc-cluster-control-plane

# Resume
docker start hpc-cluster-control-plane
```
After restarting the kind container:
### 1. If sinfo marks slinky-0 as down (Node unexpectedly rebooted):
```bash
kubectl exec -n slurm slurm-controller-0 -c slurmctld -- scontrol update NodeName=slinky-0 State=RESUME
./scripts/wait-for-slurm.sh
```

### 2. If more than 24 hours passed, refresh SLURM_JWT:
```bash
SLURM_JWT=$(kubectl exec -n slurm slurm-controller-0 -c slurmctld -- \
  scontrol token lifespan=86400 | sed 's/^SLURM_JWT=//' | tr -d '\r\n')
kubectl create secret generic neuroscale-slurm-jwt -n slurm \
  --from-literal=SLURM_JWT="$SLURM_JWT" --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout restart deployment/neuroscale-api -n slurm
```

> **Note:** Slurm JWT tokens expire after their configured `lifespan` (default `86400`s / 24h). After resuming from a longer pause, re-run **Step 3 (Generate a Slurm JWT Secret)** followed by `kubectl rollout restart deployment/neuroscale-api -n slurm`.

To delete the cluster completely:
```bash
kind delete cluster --name hpc-cluster
```