import pytest

from app.services.cache import AnswerCache, make_cache_key


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, *, ex):
        self.values[key] = value
        self.expirations[key] = ex

    async def scan_iter(self, *, match):
        prefix = match.removesuffix("*")
        for key in list(self.values):
            if key.startswith(prefix):
                yield key

    async def delete(self, *keys):
        removed = 0
        for key in keys:
            if key in self.values:
                del self.values[key]
                self.expirations.pop(key, None)
                removed += 1
        return removed


@pytest.mark.asyncio
async def test_cache_miss_round_trip_ttl_tenant_isolation_and_invalidation():
    redis = FakeRedis()
    cache = AnswerCache(redis, ttl_seconds=60)
    question = "  How   do I ROLL BACK?  "
    cached_value = {
        "answer": "Restore the previous release.",
        "citations": [
            {
                "document_id": "doc-1",
                "source": "deploy.md",
                "chunk_id": "deploy.md#3",
                "header_path": "Deploy > Rollback",
            }
        ],
    }

    assert await cache.get("acme", question) is None

    await cache.set("acme", question, cached_value)
    acme_key = make_cache_key("acme", question)
    assert redis.expirations[acme_key] == 60
    assert await cache.get("acme", "how do I roll back?") == cached_value
    assert await cache.get("globex", question) is None

    await cache.set("globex", question, cached_value)
    await cache.invalidate_tenant("acme", reason="upload")

    assert await cache.get("acme", question) is None
    assert await cache.get("globex", question) == cached_value


def test_cache_key_respects_scope():
    assert make_cache_key("t", "q", ["a"]) != make_cache_key("t", "q", ["b"])
    assert make_cache_key("t", "q", ["a", "b"]) == make_cache_key("t", "q", ["b", "a"])
    assert make_cache_key("t", "q", None) == make_cache_key("t", "q", [])
