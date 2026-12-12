import time 
import os
import socket

def main():
    print(f"____Starting Containerized Training Job____")
    print(f"Node: {socket.gethostname()}")
    print(f"Job ID: {os.environ.get('SLURM_JOB_ID', 'N/A')}")
    print(f"Allocated GPUs: {os.environ.get('CUDA_VISIBLE_DEVICES', 'None')}")
    print(f"Number of CPUs: {os.environ.get('SLURM_CPUS_PER_TASK', 'N/A')}")
    print(f"Task ID: {os.environ.get('SLURM_PROCID', 'N/A')}")
    print(f"Allocated GPUs: {os.environ.get('CUDA_VISIBLE_DEVICES', 'None')}")

    for epoch in range(5):
        loss = 0.5 - (epoch * 0.1)
        print(f"Epoch {epoch + 1}/5 | Loss = {loss:.4f}")
        time.sleep(2)
    
    print("Training Complete! Model saved to /shared/models/---")

if __name__ == "__main__":
    main()