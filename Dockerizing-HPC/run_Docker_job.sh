#!/bin/bash

#SBATCH --job-name=docker-ai-job
#SBATCH --output=docker_training_%j.out
#SBATCH --gres=gpu:t4:1
#SBATCH --time=00:02:00

echo "Starting Containerized Job at $(date)"

docker run --rm \
    -e SLURM_JOB_ID=$SLURM_JOB_ID \
    -e CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES \
    -v $(pwd):/app \
    ai-trainer:v1


echo "Containerized Job Finished at $(date)"