import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import ParamSpec, TypeVar

import httpx
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from automatizacion_content.config import get_settings

P = ParamSpec("P")
R = TypeVar("R")


_semaphores: dict[str, asyncio.Semaphore] = {}


def get_semaphore(name: str, size: int) -> asyncio.Semaphore:
    if name not in _semaphores:
        _semaphores[name] = asyncio.Semaphore(size)
    return _semaphores[name]


def make_client(*, connect: float | None = None, read: float | None = None) -> httpx.AsyncClient:
    s = get_settings()
    timeout = httpx.Timeout(
        connect=connect if connect is not None else s.http_timeout_connect,
        read=read if read is not None else s.http_timeout_read,
        write=s.http_timeout_read,
        pool=s.http_timeout_connect,
    )
    return httpx.AsyncClient(timeout=timeout, follow_redirects=True)


class TransientError(Exception):
    """Wraps errors that should be retried."""


def is_retryable_status(status_code: int) -> bool:
    return status_code in {408, 425, 429} or 500 <= status_code < 600


async def request_with_retry(
    method: str,
    url: str,
    *,
    client: httpx.AsyncClient,
    max_attempts: int | None = None,
    **kwargs,
) -> httpx.Response:
    s = get_settings()
    attempts = max_attempts or s.retry_max_attempts

    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(attempts),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((httpx.TransportError, TransientError)),
        reraise=True,
    ):
        with attempt:
            response = await client.request(method, url, **kwargs)
            if is_retryable_status(response.status_code):
                raise TransientError(f"{response.status_code} from {url}")
            return response
    raise RuntimeError("unreachable")  # tenacity always reraises or returns


def with_semaphore(name: str, size_attr: str) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorator(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            size = getattr(get_settings(), size_attr)
            sem = get_semaphore(name, size)
            async with sem:
                return await fn(*args, **kwargs)

        return wrapper

    return decorator


def idempotency_key(*parts: object) -> str:
    """Deterministic hash for provider calls. Pass (thread_id, node, input_dict)."""
    payload = json.dumps(parts, sort_keys=True, default=str).encode()
    return hashlib.sha256(payload).hexdigest()[:32]
