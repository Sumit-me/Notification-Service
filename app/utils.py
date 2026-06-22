import re
import time
from typing import Dict

from app.models import NotificationChannel, NotificationPriority

CHANNEL_TO_PREFERENCE = {
    NotificationChannel.email: 'email_opt_in',
    NotificationChannel.sms: 'sms_opt_in',
    NotificationChannel.push: 'push_opt_in',
}

PRIORITY_ORDER = {
    NotificationPriority.critical: 0,
    NotificationPriority.high: 1,
    NotificationPriority.normal: 2,
    NotificationPriority.low: 3,
}


def render_template(template: str, data: Dict[str, str]) -> str:
    def replace_variable(match):
        key = match.group(1).strip()
        return str(data.get(key, f'{{{{{key}}}}}'))

    return re.sub(r'{{\s*(\w+)\s*}}', replace_variable, template)


def get_priority_score(priority: NotificationPriority, run_at_ms: int) -> float:
    return float(run_at_ms * 10 + PRIORITY_ORDER[priority])


def current_time_ms() -> int:
    return int(time.time() * 1000)


def is_channel_allowed(preference: object, channel: NotificationChannel) -> bool:
    field = CHANNEL_TO_PREFERENCE.get(channel)
    return getattr(preference, field, False)
