"""Optional short-lived encrypted copy of session state. SQL remains durable."""

from functools import lru_cache
import hashlib
import os
import redis
from privacy import PrivateText

codec = PrivateText("redis.session")


@lru_cache
def connection():
    url = os.getenv("REDIS_URL")
    return (
        redis.Redis.from_url(
            url, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True
        )
        if url
        else None
    )


def snapshot(key, timestamp, current=None):
    client = connection()
    if not client:
        return None
    name = (
        "vaidya:session:"
        + hashlib.sha256((key + "|" + str(timestamp)).encode()).hexdigest()
    )
    try:
        if current is None:
            return codec.process_result_value(client.get(name), None)
        client.setex(name, 1800, codec.process_bind_param(current, None))
    except redis.RedisError:
        return None
