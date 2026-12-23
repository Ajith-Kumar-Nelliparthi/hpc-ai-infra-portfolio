import os
import sys
import time
from pathlib import Path
import jwt
import pytest
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[1] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

os.environ.setdefault("SLURM_REST_URL", "http://slurm-restapi.test:6820")
os.environ.setdefault("SLURM_REST_VERSION", "v0.0.44")
os.environ.setdefault("SLURM_JWT", "test-jwt-token")
os.environ.setdefault("API_JWT_SECRET", "test-api-signing-secret")

from app.main import app  # noqa: E402
from app.rate_limit import rate_limiter  # noqa: E402


def make_bearer_headers(tenant: str = "team-alpha", sub: str = "alice", exp_offset: int = 3600):
    now = int(time.time())
    token = jwt.encode(
        {"sub": sub, "tenant": tenant, "iat": now, "exp": now + exp_offset},
        os.environ["API_JWT_SECRET"],
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def alpha_headers():
    return make_bearer_headers(tenant="team-alpha", sub="alice")
