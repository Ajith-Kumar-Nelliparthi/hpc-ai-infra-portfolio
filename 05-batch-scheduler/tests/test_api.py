import httpx


def test_root_and_health(client):
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "running" in r_root.json()["message"].lower()

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}


def test_submit_job_endpoint_success(client, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(200, json={"job_id": 101, "errors": []}),
    )

    resp = client.post(
        "/jobs",
        json={
            "job_name": "pytest_job",
            "script": "#!/bin/bash\necho hello",
            "partition": "all",
            "cpus": 2,
            "memory_mb": 512,
            "gpus": 0,
            "time_limit": "00:10:00",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["slurm_job_id"] == "101"
    assert len(body["job_id"]) == 8
    assert body["message"] == "Job submitted successfully"


def test_submit_job_validation_error(client):
    resp = client.post(
        "/jobs",
        json={
            "job_name": "bad_job",
            "script": "#!/bin/bash\necho hi",
            "partition": "all",
            "cpus": 0,          # invalid: ge=1
            "memory_mb": 64,    # invalid: ge=128
            "gpus": 99,         # invalid: le=8
            "time_limit": "00:10:00",
        },
    )
    assert resp.status_code == 422


def test_submit_job_slurm_failure_returns_500(client, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(500, text="slurmctld unreachable"),
    )
    resp = client.post(
        "/jobs",
        json={
            "job_name": "fail_job",
            "script": "#!/bin/bash\necho hi",
            "partition": "all",
        },
    )
    assert resp.status_code == 500
    assert "500" in resp.json()["detail"]


def test_get_job_status_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "job_state": ["COMPLETED"],
                        "nodes": "slinky-0",
                        "state_reason": "None",
                    }
                ]
            },
        ),
    )
    resp = client.get("/jobs/101")
    assert resp.status_code == 200
    body = resp.json()
    assert body["slurm_job_id"] == "101"
    assert body["state"] == "COMPLETED"
    assert body["node"] == "slinky-0"
