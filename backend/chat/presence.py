from django.core.cache import cache

PRESENCE_TTL_SECONDS = 60


def _presence_key(user_id: int) -> str:
    return f"presence:user:{user_id}"


def mark_user_online(user_id: int, ttl: int = PRESENCE_TTL_SECONDS) -> None:
    cache.set(_presence_key(user_id), True, timeout=ttl)


def mark_user_offline(user_id: int) -> None:
    cache.delete(_presence_key(user_id))


def is_user_online(user_id: int) -> bool:
    return bool(cache.get(_presence_key(user_id)))


def get_online_user_ids(user_ids: list[int]) -> set[int]:
    if not user_ids:
        return set()
    keys = {_presence_key(uid): uid for uid in set(user_ids)}
    found = cache.get_many(list(keys.keys()))
    return {keys[k] for k, v in found.items() if v}