import httpx
import pytest
from app.models import JobState
from app.slurm_client import SlurmClient


def test_parse_time_limit_minutes():
    assert SlurmClient._parse_time_limit_minutes("00:30:00") == 30
    assert SlurmClient._parse_time_limit_minutes("01:15:00") == 75
    assert SlurmClient._parse_time_limit_minutes("00:00:30") == 1
    assert SlurmClient._parse_time_limit_minutes("05:00") == 5
    assert SlurmClient._parse_time_limit_minutes("10") == 10


def test_submit_success_with_gpus(monkeypatch):
    monkeypatch.setenv("SLURM_REST_URL", "http://slurm-restapi.test:6820")
    monkeypatch.setenv("SLURM_REST_VERSION", "v0.0.44")
    monkeypatch.setenv("SLURM_JWT", "jwt-abc")

    captured = {}

    def fake_post(url, json, headers, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return httpx.Response(200, json={"job_id": 42, "errors": []})

    monkeypatch.setattr(httpx, "post", fake_post)

    client = SlurmClient()
    res = client.submit(
        name="train_resnet",
        script="#!/bin/bash\npython train.py",
        partition="all",
        cpus=4,
        memory_mb=2048,
        gpus=2,
        time_limit="01:00:00",
    )

    assert res["slurm_job_id"] == "42"
    assert len(res["job_id"]) == 8
    assert captured["url"] == "http://slurm-restapi.test:6820/slurm/v0.0.44/job/submit"
    assert captured["headers"]["X-SLURM-USER-TOKEN"] == "jwt-abc"

    job_spec = captured["json"]["job"]
    assert job_spec["name"] == "train_resnet"
    assert job_spec["cpus_per_task"] == 4
    assert job_spec["memory_per_node"] == {"set": True, "number": 2048}
    assert job_spec["time_limit"] == {"set": True, "number": 60}
    assert job_spec["tres_per_node"] == "gres/gpu:2"
    assert "environment" in job_spec


def test_submit_http_error_raises(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(401, text="Authentication failed"),
    )
    client = SlurmClient()
    with pytest.raises(RuntimeError, match="401"):
        client.submit("j1", "#!/bin/bash\necho hi", "all", 1, 256, 0, "00:05:00")


def test_submit_slurm_errors_field_raises(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: httpx.Response(200, json={"errors": [{"error": "Invalid partition"}]}),
    )
    client = SlurmClient()
    with pytest.raises(RuntimeError, match="Invalid partition"):
        client.submit("j1", "#!/bin/bash\necho hi", "bad", 1, 256, 0, "00:05:00")


@pytest.mark.parametrize(
    "slurm_state,expected",
    [
        (["PENDING"], JobState.PENDING),
        (["RUNNING"], JobState.RUNNING),
        (["COMPLETING"], JobState.RUNNING),
        (["COMPLETED"], JobState.COMPLETED),
        (["FAILED"], JobState.FAILED),
        (["CANCELLED"], JobState.FAILED),
        (["TIMEOUT"], JobState.FAILED),
        (["WEIRD_STATE"], JobState.UNKNOWN),
    ],
)
def test_get_status_maps_states(monkeypatch, slurm_state, expected):
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "job_state": slurm_state,
                        "nodes": "slinky-0",
                        "state_reason": "None",
                    }
                ]
            },
        ),
    )
    client = SlurmClient()
    status = client.get_status("7")
    assert status["state"] == expected
    assert status["node"] == "slinky-0"


def test_get_status_handles_missing_job(monkeypatch):
    monkeypatch.setattr(
        httpx,
        "get",
        lambda *a, **kw: httpx.Response(404, text="Job not found"),
    )
    client = SlurmClient()
    status = client.get_status("999")
    assert status["state"] == JobState.UNKNOWN


def test_token_reloads_dynamically_from_mounted_secret_file(tmp_path, monkeypatch):
    token_file = tmp_path / "SLURM_JWT"
    token_file.write_text("token-v1\n", encoding="utf-8")

    monkeypatch.setenv("SLURM_JWT_FILE", str(token_file))
    monkeypatch.setenv("SLURM_JWT", "stale-env-token")

    seen_tokens = []

    def fake_get(url, headers, timeout):
        seen_tokens.append(headers["X-SLURM-USER-TOKEN"])
        return httpx.Response(200, json={"jobs": [{"job_state": ["RUNNING"], "nodes": "slinky-0"}]})

    monkeypatch.setattr(httpx, "get", fake_get)

    client = SlurmClient()
    client.get_status("1")

    # Simulate Kubernetes updating the projected Secret file on disk
    token_file.write_text("token-v2\n", encoding="utf-8")
    client.get_status("1")

    assert seen_tokens == ["token-v1", "token-v2"]


def test_get_status_falls_back_to_slurmdb_when_purged_from_slurmctld(monkeypatch):
    def fake_get(url, headers, timeout):
        if "/slurm/" in url:
            return httpx.Response(404, text="Job not in slurmctld memory")
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "state": {"current": ["COMPLETED"], "reason": "None"},
                        "nodes": "slinky-0",
                        "time": {"elapsed": 12},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "get", fake_get)

    client = SlurmClient()
    status = client.get_status("55")
    assert status["state"] == JobState.COMPLETED
    assert status["node"] == "slinky-0"
    assert status["runtime"] == "12s"
    assert "[slurmdb]" in status["raw"]
