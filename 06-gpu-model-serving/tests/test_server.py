from app import main as app_main


def test_health_and_ready_when_loaded(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["model_loaded"] is True

    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready"}


def test_ready_returns_503_when_model_not_loaded(client):
    app_main.model_manager.model = None
    r = client.get("/ready")
    assert r.status_code == 503


def test_generate_success(client, monkeypatch):
    monkeypatch.setattr(
        app_main.model_manager,
        "generate",
        lambda prompt, max_new_tokens, temperature: (f"{prompt} world", 3, 1),
    )

    resp = client.post(
        "/generate",
        json={"prompt": "hello", "max_new_tokens": 20, "temperature": 0.7},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["generated_text"] == "hello world"
    assert body["prompt_tokens"] == 3
    assert body["completion_tokens"] == 1
    assert body["model_name"] == app_main.model_manager.model_name


def test_generate_validation_errors(client):
    assert client.post("/generate", json={"prompt": ""}).status_code == 422
    assert client.post("/generate", json={"prompt": "hi", "temperature": 5.0}).status_code == 422
    assert client.post("/generate", json={"prompt": "hi", "max_new_tokens": 0}).status_code == 422
