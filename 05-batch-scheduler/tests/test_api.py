import httpx
from conftest import make_bearer_headers


def test_root_and_health_are_public(client):
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "running" in r_root.json()["message"].lower()

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok"}


def test_jobs_require_valid_bearer_token(client):
    payload = {"job_name": "no_auth", "script": "#!/bin/bash\necho hi", "partition": "all"}
    assert client.post("/jobs", json=payload).status_code == 401
    assert client.get("/jobs/1").status_code == 401

    bad = client.post("/jobs", json=payload, headers={"Authorization": "Bearer invalid.jwt.token"})
    assert bad.status_code == 401

    expired_headers = make_bearer_headers(exp_offset=-60)
    expired = client.post("/jobs", json=payload, headers=expired_headers)
    assert expired.status_code == 401


def test_submit_job_maps_tenant_to_slurm_account(client, alpha_headers, monkeypatch):
    captured = {}

    def fake_post(url, json, headers, timeout):
        captured["job"] = json["job"]
        return httpx.Response(200, json={"job_id": 101, "errors": []})

    monkeypatch.setattr(httpx, "post", fake_post)

    resp = client.post(
        "/jobs",
        headers=alpha_headers,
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
    assert "account=team-alpha" in body["message"]
    assert captured["job"]["account"] == "team-alpha"
    assert captured["job"]["qos"] == "alpha-qos"


def test_rate_limit_isolates_tenants_and_returns_429(client, monkeypatch):
    monkeypatch.setenv(
        "TENANT_POLICIES_JSON",
        '{"team-alpha":{"account":"team-alpha","qos":null,"rate_limit_per_min":2},'
        '"team-beta":{"account":"team-beta","qos":null,"rate_limit_per_min":2}}',
    )
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(200, json={"job_id": 202, "errors": []}),
    )

    payload = {"job_name": "burst", "script": "#!/bin/bash\necho hi", "partition": "all"}
    alpha = make_bearer_headers(tenant="team-alpha", sub="alice")
    beta = make_bearer_headers(tenant="team-beta", sub="bob")

    # team-alpha hits 2/min limit
    assert client.post("/jobs", json=payload, headers=alpha).status_code == 200
    assert client.post("/jobs", json=payload, headers=alpha).status_code == 200
    blocked = client.post("/jobs", json=payload, headers=alpha)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers

    # team-beta is unaffected by team-alpha's burst
    assert client.post("/jobs", json=payload, headers=beta).status_code == 200


def test_submit_job_validation_error(client, alpha_headers):
    resp = client.post(
        "/jobs",
        headers=alpha_headers,
        json={
            "job_name": "bad_job",
            "script": "#!/bin/bash\necho hi",
            "partition": "all",
            "cpus": 0,
            "memory_mb": 64,
            "gpus": 99,
            "time_limit": "00:10:00",
        },
    )
    assert resp.status_code == 422


def test_submit_job_slurm_failure_returns_500(client, alpha_headers, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(500, text="slurmctld unreachable"),
    )
    resp = client.post(
        "/jobs",
        headers=alpha_headers,
        json={"job_name": "fail_job", "script": "#!/bin/bash\necho hi", "partition": "all"},
    )
    assert resp.status_code == 500
    assert "500" in resp.json()["detail"]


def test_get_job_status_endpoint(client, alpha_headers, monkeypatch):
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
    resp = client.get("/jobs/101", headers=alpha_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["slurm_job_id"] == "101"
    assert body["state"] == "COMPLETED"
    assert body["node"] == "slinky-0"
