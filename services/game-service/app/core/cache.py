import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RedisCache:
    def __init__(self, redis_url: str | None, enabled: bool) -> None:
        self._client = (
            Redis.from_url(redis_url, decode_responses=True)
            if enabled and redis_url
            else None
        )

    async def get(self, key: str) -> object | None:
        if self._client is None:
            return None
        try:
            value = await self._client.get(key)
            return json.loads(value) if value is not None else None
        except (RedisError, json.JSONDecodeError) as exc:
            logger.warning("Falha ao ler cache Redis: %s", exc)
            return None

    async def set(self, key: str, value: object, ttl: int) -> None:
        if self._client is None:
            return
        try:
            await self._client.set(key, json.dumps(value), ex=ttl)
        except (RedisError, TypeError, ValueError) as exc:
            logger.warning("Falha ao gravar cache Redis: %s", exc)

    async def delete_prefix(self, prefix: str) -> None:
        if self._client is None:
            return
        try:
            async for key in self._client.scan_iter(match=f"{prefix}:*"):
                await self._client.delete(key)
        except RedisError as exc:
            logger.warning("Falha ao invalidar cache Redis: %s", exc)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
