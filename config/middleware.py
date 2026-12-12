import math
import time

from django.core.cache import cache
from django.http import HttpResponse


class RateLimitMiddleware:
    """Token bucket per IP: tillater korte støt, fylles sakte opp igjen."""

    CAPACITY = 30   # så mange kan komme rett etter hverandre
    REFILL = 1.0    # nye poeng per sekund

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Railway sender klientens IP i X-Real-IP
        ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "")
        key = f"bucket:{ip}"
        now = time.time()

        tokens, last = cache.get(key, (self.CAPACITY, now))
        tokens = min(self.CAPACITY, tokens + max(0, now - last) * self.REFILL)

        allowed = tokens >= 1
        if allowed:
            tokens -= 1

        # Etter denne tiden er bøtten full igjen og kan glemmes
        cache.set(key, (tokens, now), math.ceil(self.CAPACITY / self.REFILL))

        if not allowed:
            response = HttpResponse(
                "For mange forespørsler. Prøv igjen om litt.",
                status=429,
                content_type="text/plain; charset=utf-8",
            )
            response["Retry-After"] = str(math.ceil((1 - tokens) / self.REFILL))
            return response

        return self.get_response(request)


class FrameAncestorsMiddleware:
    """Bestemmer hvilke nettsteder som får vise siden i en iframe."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["Content-Security-Policy"] = (
            "frame-ancestors 'self' https://grefur.com "
            "https://www.grefur.com http://localhost:3000"
        )
        return response
