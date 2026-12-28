import hashlib
import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger("runbookcopilot")


class AnswerCache:
    def __init__(self, client: Redis, ttl_seconds: int):
        self.client = client
        self.ttl_seconds = ttl_seconds

    async def get(self, tenant_id: str, question: str, document_ids: list[str] | None = None) -> dict | None:
        key = make_cache_key(tenant_id, question, document_ids)
        try:
            raw = await self.client.get(key)
        except RedisError as exc:
            logger.warning("cache.unavailable error=%s", type(exc).__name__)
            return None

        result = "HIT" if raw is not None else "MISS"
        logger.info("cache.lookup tenant=%s key=%s result=%s", tenant_id, key[-16:], result)
        return json.loads(raw) if raw is not None else None

    async def set(
        self, tenant_id: str, question: str, value: dict, document_ids: list[str] | None = None
    ) -> None:
        key = make_cache_key(tenant_id, question, document_ids)
        encoded = json.dumps(value)
        try:
            await self.client.set(key, encoded, ex=self.ttl_seconds)
        except RedisError as exc:
            logger.warning("cache.unavailable error=%s", type(exc).__name__)
            return

        logger.info(
            "cache.store tenant=%s key=%s ttl_s=%d bytes=%d",
            tenant_id, key[-16:], self.ttl_seconds, len(encoded.encode("utf-8")),
        )

    async def invalidate_tenant(self, tenant_id: str, reason: str) -> None:
        pattern = f"cache:{tenant_id}:*"
        try:
            keys = [
                key
                async for key in self.client.scan_iter(match=pattern)
            ]
            removed = await self.client.delete(*keys) if keys else 0
        except RedisError as exc:
            logger.warning("cache.unavailable error=%s", type(exc).__name__)
            return
        
        logger.info(
            "cache.invalidate tenant=%s keys_removed=%d reason=%s",
            tenant_id, removed, reason,
        )    


def normalize_question(question: str) -> str:
    """Lowercase the question and collapse whitespace."""
    return " ".join(question.lower().split())


def make_cache_key(tenant_id: str, question: str, document_ids: list[str] | None = None) -> str:
    """Build a stable, tenant- and scope-specific Redis key."""
    scope = ",".join(sorted(set(document_ids or [])))
    normalized = normalize_question(question)
    digest = hashlib.sha256(
        f"{tenant_id}:{scope}:{normalized}".encode("utf-8")
    ).hexdigest()[:16]
    return f"cache:{tenant_id}:{digest}"

