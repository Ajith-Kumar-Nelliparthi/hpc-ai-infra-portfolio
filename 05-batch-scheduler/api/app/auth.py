import json
import os
from dataclasses import dataclass
from typing import Dict, Optional, Union
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(auto_error=False)

DEFAULT_TENANT_POLICIES: Dict[str, Dict[str, Optional[Union[str, int]]]] = {
    "team-alpha": {"account": "team-alpha", "qos": "alpha-qos", "rate_limit_per_min": 10},
    "team-beta": {"account": "team-beta", "qos": "beta-qos", "rate_limit_per_min": 5},
    "default": {"account": "default", "qos": "default-qos", "rate_limit_per_min": 5},
}


@dataclass(frozen=True)
class TenantContext:
    subject: str
    tenant: str
    account: str
    qos: Optional[str]
    rate_limit_per_min: int


def _load_tenant_policies() -> Dict[str, Dict]:
    raw = os.getenv("TENANT_POLICIES_JSON", "").strip()
    if raw:
        return json.loads(raw)
    return DEFAULT_TENANT_POLICIES


def _decode_token(token: str) -> Dict:
    jwks_url = os.getenv("OIDC_JWKS_URL", "").strip()
    issuer = os.getenv("OIDC_ISSUER", "").strip() or None
    audience = os.getenv("OIDC_AUDIENCE", "").strip() or None

    if jwks_url:
        jwk_client = jwt.PyJWKClient(jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256", "ES256"],
            issuer=issuer,
            audience=audience,
            options={"verify_aud": audience is not None, "verify_iss": issuer is not None},
        )

    hs_secret = os.getenv("API_JWT_SECRET", "").strip()
    if not hs_secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="API authentication is not configured (set OIDC_JWKS_URL or API_JWT_SECRET)",
        )

    return jwt.decode(
        token,
        hs_secret,
        algorithms=["HS256"],
        issuer=issuer,
        audience=audience,
        options={"verify_aud": audience is not None, "verify_iss": issuer is not None},
    )


def get_current_tenant(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> TenantContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = _decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    subject = str(claims.get("sub") or "anonymous")
    groups = claims.get("groups") or []
    tenant = claims.get("tenant") or (groups[0] if isinstance(groups, list) and groups else "default")

    policies = _load_tenant_policies()
    policy = policies.get(tenant) or policies.get("default")
    if not policy:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"No scheduling policy configured for tenant '{tenant}'",
        )

    return TenantContext(
        subject=subject,
        tenant=str(tenant),
        account=str(policy["account"]),
        qos=policy.get("qos"),
        rate_limit_per_min=int(policy.get("rate_limit_per_min", 5)),
    )
