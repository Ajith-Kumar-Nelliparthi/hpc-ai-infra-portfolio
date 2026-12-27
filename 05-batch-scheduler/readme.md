# NeuroScale – Cloud-Native HPC Batch Scheduler

NeuroScale is a multi-tenant, cloud-native HPC batch scheduling platform exposing a **FastAPI** control plane in front of a **Slurm (`26.05.6`)** cluster running natively on **Kubernetes** via **Slinky** (SchedMD's Kubernetes Slurm Operator).

It combines Kubernetes orchestration, OIDC/JWT tenant isolation, automated token rotation, and Slurm's multifactor Fairshare + `GrpTRES` QoS enforcement—reproducible locally in `kind` with one command.

---

## Architecture

```text
Client (OIDC / Bearer JWT: team-alpha, team-beta)
   │  HTTP POST /jobs or GET /jobs/{id}
   ▼
[kubectl port-forward / ClusterIP Service :8000]
   │
   ▼
Kubernetes Cluster (kind: hpc-cluster)
┌──────────────────────────────────────────────────────────────────────────────┐
│  Namespace: slinky                                                           │
│    slurm-operator & webhook ──(reconciles CRDs into Slurm cluster pods)───┐  │
│                                                                           │  │
│  Namespace: slurm                                                         ▼  │
│    ┌──────────────────────┐   HTTP + X-SLURM-USER-TOKEN (SLURM_JWT)          │
│    │   neuroscale-api     │ ────────────────────────────────────────┐        │
│    │ (FastAPI + PyJWT +   │                                         ▼        │
│    │  RateLimit + httpx)  │                               ┌────────────────┐ │
│    └──────────────────────┘                               │  slurm-restapi │ │
│       ▲                ▲                                  │  (slurmrestd)  │ │
│       │ reads Secret   │ mounts Secret file               │    v0.0.44     │ │
│  ┌────┴─────────┐ ┌────┴────────────────┐                 └───────┬────────┘ │
│  │neuroscale-   │ │neuroscale-slurm-jwt │                         │          │
│  │api-auth      │ │(rotated every 12h   │       internal Slurm RPC│          │
│  └──────────────┘ │ by RBAC CronJob)    │       (auth/slurm)      ▼          │
│                   └─────────────────────┘                 ┌────────────────┐ │
│                                                           │slurm-controller│ │
│    ┌──────────────────────┐   writes accounting/TRES      │  (slurmctld)   │ │
│    │      mariadb-0       │◄──────────────────┐           └───────┬────────┘ │
│    │ (64M InnoDB, 1Gi PVC)│                   │                   │          │
│    └──────────────────────┘           ┌───────┴────────┐          │          │
│                                       │slurm-accounting│          │          │
│                                       │   (slurmdbd)   │          │          │
│                                       └────────────────┘          ▼          │
│                                                           ┌────────────────┐ │
│                                                           │ slurm-worker-0 │ │
│                                                           │   (slurmd)     │ │
│                                                           └────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Key Features
* **Stateless REST + Dual-JWT Architecture:** Uses `slurm-restapi` (`v0.0.44`) over HTTP (`httpx`) instead of shelling out to `sbatch` + legacy MUNGE (`munged`), decoupling the FastAPI image from Slurm C binaries and host daemons.
* **Automated `SLURM_JWT` Rotation:** A least-privilege RBAC Kubernetes `CronJob` (`neuroscale-jwt-rotator`) mints a fresh 24-hour `SLURM_JWT` every 12 hours. `neuroscale-api` reads the mounted Secret file dynamically with zero pod restarts.
* **OIDC / JWT Tenant Mapping & Rate Limiting:** Verifies caller Bearer tokens (OIDC JWKS `RS256`/`ES256` or dev `HS256`), maps tenants server-side to Slurm `Account` + `QoS` (preventing priority spoofing), and enforces per-tenant sliding-window rate limits (`429 Too Many Requests`).
* **Slurm Accounting, Fairshare & `GrpTRES` Anti-Starvation:** Runs `slurmdbd` backed by a memory-capped `MariaDB` StatefulSet with `PriorityType=priority/multifactor`, `AccountingStorageEnforce=associations,limits,qos`, and `sched/backfill`. `GET /jobs/{id}` automatically falls back to `/slurmdb/v0.0.44/job/{id}` after jobs age out of `slurmctld` memory.
* **Unit & API Test Suite:** 22 `pytest` tests covering Pydantic validation, OIDC/JWT auth (`401`), tenant isolation & rate limiting (`429`), dynamic Secret file reload, and `slurmdbd` fallback.

---

## Project Structure

```text
05-batch-scheduler/
├── api/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI entrypoint
│   │   ├── auth.py              # OIDC/JWKS & HS256 JWT auth + tenant policy lookup
│   │   ├── rate_limit.py        # Per-tenant 60s sliding-window rate limiter
│   │   ├── models.py            # Pydantic request/response schemas
│   │   ├── slurm_client.py      # httpx client (slurm + slurmdb v0.0.44, live JWT file reload)
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── health.py        # Public /health readiness endpoint
│   │       └── jobs.py          # Authenticated POST /jobs & GET /jobs/{slurm_job_id}
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── Dockerfile
│   └── .dockerignore
├── charts/
│   └── batch-platform/
│       ├── Chart.yaml
│       ├── values.yaml
│       └── templates/
│           ├── api-deployment.yaml      # Deployment + Service + mounted JWT secret
│           └── jwt-rotator-cronjob.yaml # ServiceAccount + Role + RoleBinding + CronJob
├── kind/
│   └── cluster-config.yaml
├── slurm/
│   ├── mariadb.yaml             # Memory-capped MariaDB StatefulSet (1Gi PVC)
│   └── values-accounting.yaml   # Slinky accounting, multifactor Fairshare, backfill & partition
├── scripts/
│   ├── bootstrap.sh             # End-to-end cluster, Slinky, MariaDB, policies & API deploy
│   ├── wait-for-slurm.sh        # Waits for Slurm pods & idle compute node in sinfo
│   ├── init-slurm-policies.sh   # Seeds QoS (GrpTRES), Fairshare accounts & user associations
│   ├── submit-test-job.sh       # Smoke test (401 check + authenticated team-alpha job)
│   └── test-fairshare-burst.sh  # Live anti-starvation demo (QOSGrpCpuLimit vs team-beta)
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   └── test_slurm_client.py
├── .gitignore
└── README.md
```

---

## Quickstart

### 1. Run Unit & API Tests Locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r api/requirements-dev.txt
pytest -v
```

### 2. Bootstrap the Full Stack (`kind` + Slinky + `slurmdbd` + `neuroscale-api`)
```bash
./scripts/bootstrap.sh
```

### 3. Verify End-to-End Auth & Job Execution
```bash
./scripts/submit-test-job.sh
```

### 4. Demonstrate Multi-Tenant Anti-Starvation (`GrpTRES` Burst Isolation)
```bash
./scripts/test-fairshare-burst.sh
```

**Verified Queue Output:**
```text
   JOBID         NAME      ACCOUNT        QOS    STATE CPUS     NODELIST(REASON)
       5  alpha_job_2   team-alpha  alpha-qos  PENDING    2     (QOSGrpCpuLimit)
       6   beta_job_1    team-beta   beta-qos  RUNNING    2             slinky-0
       4  alpha_job_1   team-alpha  alpha-qos  RUNNING    2             slinky-0
```
`team-alpha`'s second burst job is held at `QOSGrpCpuLimit` (`GrpTRES=cpu=2`), allowing `team-beta`'s job to schedule immediately on the remaining 2 CPUs.

---

## Pausing & Resuming

```bash
# Pause cluster (frees RAM/CPU while keeping etcd, PVCs & images)
docker stop hpc-cluster-control-plane

# Resume cluster
docker start hpc-cluster-control-plane
```

After restarting the container:
1. **If Slurm marks `slinky-0` as `down` (`Node unexpectedly rebooted`):**
   ```bash
   kubectl exec -n slurm slurm-controller-0 -c slurmctld -- scontrol update NodeName=slinky-0 State=RESUME
   ./scripts/wait-for-slurm.sh
   ```
2. **If paused longer than 24 hours, trigger the JWT rotator CronJob manually:**
   ```bash
   kubectl create job --from=cronjob/neuroscale-jwt-rotator manual-rotate -n slurm
   ```

To delete the local cluster completely:
```bash
kind delete cluster --name hpc-cluster