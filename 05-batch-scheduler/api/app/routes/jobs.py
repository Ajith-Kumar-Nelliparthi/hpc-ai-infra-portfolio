from fastapi import APIRouter, HTTPException
from ..models import JobSubmitRequest, JobSubmitResponse, JobStatusResponse, JobState
from ..slurm_client import SlurmClient

router = APIRouter(prefix="/jobs", tags=["jobs"])
slurm = SlurmClient()

@router.post("", response_model=JobSubmitResponse)
def submit_job(req: JobSubmitRequest):
    try:
        result = slurm.submit(
            name=req.job_name,
            script=req.script,
            partition=req.partition,
            cpus=req.cpus,
            memory_mb=req.memory_mb,
            gpus=req.gpus,
            time_limit=req.time_limit
        )
        return JobSubmitResponse(
            job_id=result["job_id"],
            slurm_job_id=result["slurm_job_id"],
            message="Job submitted successfully"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{slurm_job_id}", response_model=JobStatusResponse)
def get_job(slurm_job_id: str):
    status = slurm.get_status(slurm_job_id)
    return JobStatusResponse(
        job_id="unknown",          
        slurm_job_id=slurm_job_id,
        state=status["state"],
        runtime=status["runtime"],
        node=status["node"],
        raw=status["raw"]
    )