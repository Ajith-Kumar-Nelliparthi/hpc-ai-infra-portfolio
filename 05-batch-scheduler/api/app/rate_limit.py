import math
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict
from fastapi import Depends, HTTPException, status
from .auth import TenantContext, get_current_tenant


class SlidingWindowRateLimiter:
    def __init__(self, window_seconds: int = 60):
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for tenant '{key}' ({limit}/min)",
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def enforce_rate_limit(
    tenant: TenantContext = Depends(get_current_tenant),
) -> TenantContext:
    rate_limiter.check(tenant.tenant, tenant.rate_limit_per_min)
    return tenant
