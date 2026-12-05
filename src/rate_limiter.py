from collections import defaultdict, deque
from functools import wraps
import logging
import math
import os
import threading
import time

from flask import jsonify, make_response, render_template, request

logger = logging.getLogger(__name__)


class SlidingWindowRateLimiter:
    """
    Thread-safe in-memory sliding-window rate limiter keyed by client IP and route bucket.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._requests = defaultdict(deque)

    def allow(self, key, max_requests, window_seconds):
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            bucket = self._requests[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                retry_after = max(1, math.ceil(bucket[0] + window_seconds - now))
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._requests.clear()


rate_limiter = SlidingWindowRateLimiter()


def _get_positive_int_env(env_name, default_value):
    raw = os.getenv(env_name, "")
    if not raw:
        return default_value
    try:
        parsed = int(raw)
        return parsed if parsed > 0 else default_value
    except ValueError:
        return default_value


def check_rate_limit(bucket_name, max_requests_env, default_limit, window_seconds=60):
    """
    Check rate limit for the current request. Returns a 429 Flask Response if exceeded,
    or None if the request is allowed.
    """
    if os.getenv("RATE_LIMIT_ENABLED", "true").lower() != "true":
        return None

    max_requests = _get_positive_int_env(max_requests_env, default_limit)
    client_ip = request.remote_addr or "unknown"
    key = f"{bucket_name}:{client_ip}"

    allowed, retry_after = rate_limiter.allow(key, max_requests, window_seconds)
    if allowed:
        return None

    logger.warning("Rate limit exceeded on bucket=%s", bucket_name)
    if request.path.startswith("/api/"):
        resp = jsonify({
            "error": "Too many requests. Please wait a moment and try again."
        })
        resp.status_code = 429
    else:
        from auth import get_csrf_token
        get_csrf_token()
        resp = make_response(
            render_template(
                "login.html",
                error="Too many login attempts. Please wait a moment and try again.",
                username=request.form.get("username", "").strip(),
            ),
            429,
        )
    resp.headers["Retry-After"] = str(retry_after)
    return resp


def rate_limit(bucket_name, max_requests_env, default_limit, window_seconds=60):
    """
    Decorator applying sliding-window rate limiting per client IP and route bucket.
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(*args, **kwargs):
            limited_response = check_rate_limit(
                bucket_name, max_requests_env, default_limit, window_seconds
            )
            if limited_response is not None:
                return limited_response
            return view_func(*args, **kwargs)

        return wrapper

    return decorator
