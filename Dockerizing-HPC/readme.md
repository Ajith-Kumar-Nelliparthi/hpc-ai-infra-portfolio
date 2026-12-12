# Project 02: Dockerizing HPC Workloads
This project explores the integration of Docker containers with the Slurm batch scheduler. It demonstrates how to package AI applications for portability and run them as scheduled batch jobs.

## 🚀 Key Concepts Learned
- Containerization: Packaging Python dependencies into a Docker image for consistent execution.
- Slurm-Docker Integration: Using docker run within Slurm submission scripts.
- Environment Passing: Forwarding Slurm variables (SLURM_JOB_ID, CUDA_VISIBLE_DEVICES) into the container.
- Volume Mounting: Using -v to allow the container to access host files and save results.

## 🛠️ How to Run
- Build the image: ```docker build -t ai-trainer:v1 .```
- Submit the job: ```sbatch run_docker_job.sh```
- Verify isolation: Check the output log for the Container ID as the hostname.