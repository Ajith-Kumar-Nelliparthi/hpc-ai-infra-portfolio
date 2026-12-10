#!/bin/bash

#SBATCH --job-name=ai-training-v1
#SBATCH --output=training_%j.out
#SBATCH --error=training_%j.err
#SBATCH --gres=gpu:t4:1
#SBATCH --ntasks=2      
#SBATCH --cpus-per-task=1
#SBATCH --time=00:02:00
#SBATCH --partition=debug

echo "Job Started at $(date)"
echo "Running on node: $(hostname)"

# run the python script
python3 train_model.py

echo "Job Finished at $(date)"