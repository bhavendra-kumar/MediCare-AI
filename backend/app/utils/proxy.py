from fastapi import Request

from app.config.settings import get_trusted_proxy_hops


def get_client_ip(request: Request) -> str:
    """
    Extract real client IP safely behind a reverse proxy or load balancer.
    Uses X-Forwarded-For counting backwards by TRUSTED_PROXY_HOPS so clients
    cannot trivially spoof their IP by prepending fake addresses.
    """
    hops = get_trusted_proxy_hops()
    if hops > 0:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                # Select the entry immediately before the trusted proxy chain
                idx = max(0, len(parts) - hops)
                return parts[idx]
        real_ip = (request.headers.get("x-real-ip") or "").strip()
        if real_ip:
            return real_ip
    return request.client.host if request.client else "unknown"
