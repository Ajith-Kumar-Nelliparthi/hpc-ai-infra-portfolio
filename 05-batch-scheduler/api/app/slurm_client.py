import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional
import httpx
from .models import JobState


class SlurmClient:
    def __init__(self):
        self.base_url = os.getenv(
            "SLURM_REST_URL",
            "http://slurm-restapi.slurm.svc.cluster.local:6820",
        ).rstrip("/")
        self.api_version = os.getenv("SLURM_REST_VERSION", "v0.0.44")
        self.token_file = os.getenv("SLURM_JWT_FILE", "")
        self.env_token = os.getenv("SLURM_JWT", "")
        self.username = os.getenv("SLURM_USER", "")

    def _get_token(self) -> str:
        if self.token_file:
            path = Path(self.token_file)
            if path.is_file():
                token = path.read_text(encoding="utf-8").strip()
                if token:
                    return token
        return self.env_token or os.getenv("SLURM_JWT", "")

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        token = self._get_token()
        if token:
            headers["X-SLURM-USER-TOKEN"] = token
        if self.username:
            headers["X-SLURM-USER-NAME"] = self.username
        return headers

    @staticmethod
    def _parse_time_limit_minutes(time_limit: str) -> int:
        parts = time_limit.strip().split(":")
        if len(parts) == 3:
            h, m, s = (int(p) for p in parts)
            return max(1, h * 60 + m + (1 if s > 0 else 0))
        if len(parts) == 2:
            m, s = (int(p) for p in parts)
            return max(1, m + (1 if s > 0 else 0))
        return max(1, int(time_limit))

    def submit(
        self,
        name: str,
        script: str,
        partition: str,
        cpus: int,
        memory_mb: int,
        gpus: int,
        time_limit: str,
        account: Optional[str] = None,
        qos: Optional[str] = None,
    ) -> Dict[str, str]:
        job_uuid = str(uuid.uuid4())[:8]

        job_spec: Dict[str, Any] = {
            "name": name,
            "script": script,
            "partition": partition,
            "cpus_per_task": cpus,
            "memory_per_node": {"set": True, "number": memory_mb},
            "time_limit": {"set": True, "number": self._parse_time_limit_minutes(time_limit)},
            "current_working_directory": "/tmp",
            "standard_output": f"/tmp/{job_uuid}-%j.out",
            "standard_error": f"/tmp/{job_uuid}-%j.err",
            "environment": [
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            ],
        }
        if gpus > 0:
            job_spec["tres_per_node"] = f"gres/gpu:{gpus}"
        if account:
            job_spec["account"] = account
        if qos:
            job_spec["qos"] = qos

        url = f"{self.base_url}/slurm/{self.api_version}/job/submit"
        resp = httpx.post(url, json={"job": job_spec}, headers=self._headers(), timeout=15.0)
        if resp.status_code >= 400:
            raise RuntimeError(f"slurmrestd submit failed ({resp.status_code}): {resp.text}")

        data = resp.json()
        errors = data.get("errors") or []
        if errors:
            raise RuntimeError(f"slurmrestd submit errors: {errors}")

        return {
            "job_id": job_uuid,
            "slurm_job_id": str(data["job_id"]),
        }

    def get_status(self, slurm_job_id: str) -> Dict[str, Any]:
        url = f"{self.base_url}/slurm/{self.api_version}/job/{slurm_job_id}"
        resp = httpx.get(url, headers=self._headers(), timeout=10.0)
        if resp.status_code >= 400:
            return {"state": JobState.UNKNOWN, "runtime": None, "node": None, "raw": resp.text}

        data = resp.json()
        jobs = data.get("jobs") or []
        if not jobs:
            return {"state": JobState.UNKNOWN, "runtime": None, "node": None, "raw": str(data)}

        job = jobs[0]
        raw_state = job.get("job_state", ["UNKNOWN"])
        state_str = raw_state[0] if isinstance(raw_state, list) and raw_state else str(raw_state)

        state_map = {
            "PENDING": JobState.PENDING,
            "RUNNING": JobState.RUNNING,
            "COMPLETING": JobState.RUNNING,
            "COMPLETED": JobState.COMPLETED,
            "FAILED": JobState.FAILED,
            "CANCELLED": JobState.FAILED,
            "TIMEOUT": JobState.FAILED,
        }
        return {
            "state": state_map.get(state_str, JobState.UNKNOWN),
            "runtime": None,
            "node": job.get("nodes") or None,
            "raw": f"{state_str} ({job.get('state_reason', '')})".strip(),
        }
