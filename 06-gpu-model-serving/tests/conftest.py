import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1] / "model-server"
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app import main as app_main  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(app_main.model_manager, "load", lambda: None)
    app_main.model_manager.model = object()
    app_main.model_manager.tokenizer = object()
    with TestClient(app_main.app) as c:
        yield c
    app_main.model_manager.model = None
    app_main.model_manager.tokenizer = None
