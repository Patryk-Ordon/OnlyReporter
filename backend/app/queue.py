import redis

from .config import get_settings

QUEUE = "or:zadania"


def r() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


def enqueue(job_id: int) -> None:
    r().lpush(QUEUE, str(job_id))


def request_stop(job_id: int) -> None:
    r().set(f"or:stop:{job_id}", "1", ex=3600)


def stop_requested(job_id: int) -> bool:
    return r().exists(f"or:stop:{job_id}") == 1
