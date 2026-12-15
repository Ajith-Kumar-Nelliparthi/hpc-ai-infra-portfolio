# Project 04: HPC Monitoring & Observability
This project implements a full-stack monitoring solution for a Kubernetes-based Slurm cluster. It uses Prometheus for metric collection and Grafana for visualization, providing real-time insights into cluster health and job performance.

## 🚀 Key Concepts Learned
1. Time-Series Data: Collecting and storing metrics like CPU usage, memory pressure, and job queue depth over time.
2. Service Discovery: Configuring Prometheus to automatically find and scrape metrics from Slurm components using Kubernetes annotations.
3. Dashboarding: Creating visual representations of HPC metrics to aid in capacity planning and debugging.
4. Load Testing: Using dd and srun to generate synthetic load and verify that monitoring tools accurately reflect system state.

## 🛠️ Tech Stack
- Prometheus: Metric collection and storage.
- Grafana: Data visualization and dashboarding.
- Slurm Exporter: Bridges Slurm's internal state with Prometheus metrics.
- Helm: For deploying the monitoring stack.