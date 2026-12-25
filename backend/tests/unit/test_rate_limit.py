import pytest

from app.core.exceptions import RateLimitedError
from app.core.rate_limit import RateLimiter


def test_window_slides():
    now = [0.0]
    limiter = RateLimiter(window_seconds=60, clock=lambda: now[0])
    limiter.check("a", 2)
    now[0] = 30.0
    limiter.check("a", 2)
    with pytest.raises(RateLimitedError) as error:
        limiter.check("a", 2)
    assert error.value.retry_after == 30
    limiter.check("b", 2)  # other clients are unaffected
    now[0] = 60.0
    limiter.check("a", 2)
