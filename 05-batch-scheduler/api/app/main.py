from fastapi import FastAPI
from .routes import jobs, health

app = FastAPI(
    title="HPC Batch Scheduler API",
    description="Production-style REST API in front of Slurm",
    version="0.1.0"
)

app.include_router(jobs.router)
app.include_router(health.router)

@app.get("/")
def root():
    return {"message": "HPC Batch Scheduler API is running"}