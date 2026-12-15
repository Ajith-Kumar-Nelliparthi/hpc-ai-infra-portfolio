# Project 03: Kubernetes & Slurm Orchestration (Slinky)
This project demonstrates the deployment of a scalable HPC scheduler using Slinky (Slurm on Kubernetes). It leverages Kind for local cluster simulation and Helm for managing complex Slurm deployments.

## 🚀 Key Concepts Learned
- Operator Pattern: Using the Slinky Operator to manage the lifecycle of Slurm components (Controller, Workers, Munge).
- Custom Resource Definitions (CRDs): Extending Kubernetes to understand HPC concepts like NodeSet and SlurmCluster.
- Containerized HPC: Running Slurm daemons (slurmctld, slurmd) as managed Kubernetes pods.
- Resource Management: Defining worker nodes with specific CPU/Memory requests via YAML manifests.

## 🛠️ How to Run
1. Create Cluster: ```kind create cluster --name hpc-cluster```
2. Install Operator: ````helm install slurm-operator oci://ghcr.io/slinkyproject/charts/slurm-operator```
3. Deploy Slurm: ```helm install slurm oci://ghcr.io/slinkyproject/charts/slurm```
4. Verify: ```kubectl exec -it -n slurm slurm-controller-0 -- sinfo```