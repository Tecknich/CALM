"""Automatic retries for provider requests. Standard library only.

A provider request is retried only when the provider answered that it is rate limited or overloaded (HTTP 429, 529)
or had a temporary server error (500, 502, 503, 504). Providers do not bill those answers, so a retry never pays twice
for one finding. Network failures and timeouts are not retried, because the request may already have been charged.
Retry-After (and OpenAI's retry-after-ms) is honored, capped at MAX_WAIT seconds. Retries never change the request.
"""
import email.utils
import random
import time
import urllib.error

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504, 529})
MAX_ATTEMPTS = 4          # one request plus up to three retries
MAX_WAIT = 60.0           # seconds, for any single wait
DEADLINE = 600.0          # seconds; no retry starts after this (the add-on waits 960 s per finding)


def retry_after(headers, now=None):
    """Seconds the provider asked us to wait, or None."""
    if headers is None:
        return None
    ms = headers.get('retry-after-ms')
    if ms:
        try:
            return max(0.0, float(ms) / 1000.0)
        except ValueError:
            pass
    value = headers.get('Retry-After')
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return max(0.0, when - (time.time() if now is None else now))


def backoff(attempt, asked=None, rand=random.random):
    """Wait before retry number `attempt` (1, 2, 3): the provider's Retry-After if given, else 2, 4, 8 s with jitter."""
    if asked is not None:
        return min(MAX_WAIT, asked + rand())
    base = 2.0 * (2 ** (attempt - 1))
    return min(MAX_WAIT, base * (0.75 + 0.5 * rand()))


def read(opener, request, timeout, limit, sleep=time.sleep, clock=time.monotonic):
    """opener.open(request) and read up to `limit` bytes, retrying rate-limit/overload answers.

    Returns (bytes, attempts). Raises the last HTTPError (with .calm_attempts set) or the original exception."""
    start = clock()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with opener.open(request, timeout=timeout) as response:
                return response.read(limit), attempt
        except urllib.error.HTTPError as error:
            wait = backoff(attempt, retry_after(error.headers)) if error.code in RETRY_STATUSES else None
            error.calm_attempts = attempt
            if wait is None or attempt == MAX_ATTEMPTS or clock() - start + wait > DEADLINE:
                raise
            error.close()
            sleep(wait)
    raise AssertionError('unreachable')
