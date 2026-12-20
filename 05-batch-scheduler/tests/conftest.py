import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[1] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

os.environ.setdefault("SLURM_REST_URL", "http://slurm-restapi.test:6820")
os.environ.setdefault("SLURM_REST_VERSION", "v0.0.44")
os.environ.setdefault("SLURM_JWT", "test-jwt-token")

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    return TestClient(app)
