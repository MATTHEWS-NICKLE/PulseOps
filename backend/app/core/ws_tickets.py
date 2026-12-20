import secrets
from typing import Optional
import redis

from app.core.config import get_settings

WS_TICKET_PREFIX = "pulseops:ws_ticket:"

_CONSUME_TICKET_LUA = """
local val = redis.call('GET', KEYS[1])
if val then
    redis.call('DEL', KEYS[1])
end
return val
"""


def get_redis_client() -> redis.Redis:
    settings = get_settings()
    return redis.Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def issue_ws_ticket(user_id: str) -> tuple[str, int]:
    """Generate a cryptographically random, short-lived, single-use WebSocket ticket in Redis."""
    settings = get_settings()
    ttl = settings.WS_TICKET_TTL_SECONDS
    ticket = secrets.token_urlsafe(32)
    client = get_redis_client()
    client.set(f"{WS_TICKET_PREFIX}{ticket}", user_id, ex=ttl)
    return ticket, ttl


def consume_ws_ticket(ticket: Optional[str]) -> Optional[str]:
    """Atomically validate and consume a WebSocket ticket; fails closed on error or reuse."""
    if not ticket or len(ticket) < 16:
        return None
    try:
        client = get_redis_client()
        user_id = client.eval(_CONSUME_TICKET_LUA, 1, f"{WS_TICKET_PREFIX}{ticket}")
        return str(user_id) if user_id else None
    except Exception:
        return None
