import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class RateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self.enabled: bool = True

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()

    def is_allowed(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        if not self.enabled:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


rate_limiter = RateLimiter()


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    # Path prefix -> (max_requests, window_seconds)
    RULES: list[tuple[str, int, int]] = [
        ("/api/v1/auth/admin/login", 10, 60),
        ("/api/v1/enrollment/verify-usn", 15, 60),
        ("/api/v1/face-biometrics/", 30, 60),
        ("/api/v1/attendance/check-", 20, 60),
    ]

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        for prefix, limit, window in self.RULES:
            if path.startswith(prefix) and request.method == "POST":
                ip = get_client_ip(request)
                allowed, retry_after = rate_limiter.is_allowed(f"{ip}:{prefix}", limit, window)
                if not allowed:
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": str(retry_after)},
                        content={
                            "error": {
                                "code": "RATE_LIMIT_EXCEEDED",
                                "message": "Too many requests. Please wait before trying again.",
                            }
                        },
                    )
                break
        return await call_next(request)
