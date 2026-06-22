import json
import threading
import time
from typing import Dict, Optional

import redis

from app.config import REDIS_URL
from app.utils import current_time_ms, get_priority_score
from app.models import NotificationChannel, NotificationPriority

QUEUE_KEY = 'notification_queue'
RATE_LIMIT_PREFIX = 'user_rate_limit:'
RATE_LIMIT_WINDOW_SECONDS = 3600


class RedisQueue:
    def __init__(self, url: str = REDIS_URL):
        self.client = redis.Redis.from_url(url, decode_responses=True)
        self.lock = threading.Lock()

    def enqueue(self, notification_id: str, channel: NotificationChannel, priority: NotificationPriority, attempt: int = 1, run_at_ms: Optional[int] = None) -> None:
        run_at_ms = run_at_ms or current_time_ms()
        item = {
            'notification_id': notification_id,
            'channel': channel.value,
            'priority': priority.value,
            'attempt': attempt,
        }
        score = get_priority_score(priority, run_at_ms)
        self.client.zadd(QUEUE_KEY, {json.dumps(item): score})

    def pop_ready(self) -> Optional[Dict[str, str]]:
        now = current_time_ms()
        max_score = float(now * 10 + 10)
        with self.lock:
            results = self.client.zrangebyscore(QUEUE_KEY, '-inf', max_score, start=0, num=1)
            if not results:
                return None
            raw = results[0]
            self.client.zrem(QUEUE_KEY, raw)
        return json.loads(raw)

    def get_rate_limit_count(self, user_id: str) -> int:
        key = f'{RATE_LIMIT_PREFIX}{user_id}'
        count = self.client.get(key)
        return int(count or 0)

    def increment_rate_limit(self, user_id: str, limit_window: int = RATE_LIMIT_WINDOW_SECONDS) -> int:
        key = f'{RATE_LIMIT_PREFIX}{user_id}'
        pipeline = self.client.pipeline()
        pipeline.incr(key)
        pipeline.expire(key, limit_window)
        value, _ = pipeline.execute()
        return int(value)
