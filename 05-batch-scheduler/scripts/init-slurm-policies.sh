#!/usr/bin/env bash
set -euo pipefail

run_sacctmgr() {
  kubectl exec -n slurm slurm-controller-0 -c slurmctld -- sacctmgr -i "$@"
}

echo "[policy] Verifying registered Slurm cluster..."
run_sacctmgr show cluster

echo "[policy] Creating QoS tiers (with GrpTRES CPU caps)..."
run_sacctmgr add qos alpha-qos || true
run_sacctmgr modify qos alpha-qos set Priority=100 GrpTRES=cpu=2

run_sacctmgr add qos beta-qos || true
run_sacctmgr modify qos beta-qos set Priority=200 GrpTRES=cpu=2

run_sacctmgr add qos default-qos || true
run_sacctmgr modify qos default-qos set Priority=10 GrpTRES=cpu=1

echo "[policy] Creating tenant Accounts with Fairshare weights..."
run_sacctmgr add account team-alpha Description="Model Training" Organization="Alpha" Fairshare=10 || true
run_sacctmgr modify account team-alpha set QOS=alpha-qos DefaultQOS=alpha-qos

run_sacctmgr add account team-beta Description="Research & Evals" Organization="Beta" Fairshare=20 || true
run_sacctmgr modify account team-beta set QOS=beta-qos DefaultQOS=beta-qos

run_sacctmgr add account default Description="Default Tenant" Organization="General" Fairshare=5 || true
run_sacctmgr modify account default set QOS=default-qos DefaultQOS=default-qos

echo "[policy] Associating service user 'slurm' with tenant Accounts..."
run_sacctmgr add user slurm Account=team-alpha,team-beta,default DefaultAccount=default || true
run_sacctmgr modify user slurm set QOS=alpha-qos,beta-qos,default-qos

echo "[policy] Active QoS & Associations:"
run_sacctmgr show qos format=Name,Priority,GrpTRES
run_sacctmgr show assoc format=Cluster,Account,User,Share,QOS,DefaultQOS
