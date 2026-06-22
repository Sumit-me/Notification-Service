import logging
import time
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app import models, repository
from app.queue import RedisQueue
from app.utils import is_channel_allowed, render_template

logger = logging.getLogger(__name__)
queue = RedisQueue()

MAX_RETRIES = 3
RETRY_DELAYS_SECONDS = [1, 2, 4]


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def create_notification(self, request_data: Dict) -> models.Notification:
        user_id = request_data['user_id']
        channels = request_data['channels']
        template = request_data['template']
        payload = request_data['data']
        priority = request_data['priority']
        idempotency_key = request_data.get('idempotency_key')

        if idempotency_key:
            existing = repository.get_notification_by_idempotency_key(self.db, idempotency_key)
            if existing:
                return existing

        preference = repository.get_or_create_user_preferences(self.db, user_id)
        allowed_channels = [channel for channel in channels if is_channel_allowed(preference, models.NotificationChannel(channel))]
        if not allowed_channels:
            raise ValueError('No channels are enabled for the user.')

        rendered_message = render_template(template, payload)
        notification = repository.create_notification(
            db=self.db,
            user_id=user_id,
            channels=[channel.value for channel in allowed_channels],
            template=template,
            payload=payload,
            rendered_message=rendered_message,
            priority=priority,
            idempotency_key=idempotency_key,
        )

        for channel in allowed_channels:
            queue.enqueue(notification.id, models.NotificationChannel(channel), models.NotificationPriority(priority), attempt=1)

        logger.info('Created notification %s for user %s with channels %s', notification.id, user_id, allowed_channels)
        return notification

    def get_notification(self, notification_id: str) -> Optional[models.Notification]:
        return repository.get_notification_by_id(self.db, notification_id)

    def get_user_notifications(self, user_id: str) -> List[models.Notification]:
        return repository.get_user_notifications(self.db, user_id)

    def update_preferences(self, user_id: str, updates: Dict[str, Optional[bool]]) -> models.UserPreference:
        return repository.update_user_preferences(self.db, user_id, updates)

    def get_preferences(self, user_id: str) -> models.UserPreference:
        return repository.get_or_create_user_preferences(self.db, user_id)


class DeliveryWorker:
    def __init__(self, db_factory, queue: RedisQueue):
        self.db_factory = db_factory
        self.queue = queue

    def process_next(self) -> bool:
        item = self.queue.pop_ready()
        if not item:
            return False

        notification_id = item['notification_id']
        channel = item['channel']
        attempt = item['attempt']

        with self.db_factory() as db:
            notification = repository.get_notification_by_id(db, notification_id)
            if not notification:
                logger.warning('Notification %s was removed before delivery', notification_id)
                return True

            channel_enum = models.NotificationChannel(channel)
            if notification.status == models.NotificationStatus.delivered:
                return True

            try:
                self._send_channel_notification(notification, channel_enum, attempt)
                repository.update_notification_status(db, notification, models.NotificationStatus.sent.value, attempt_count=notification.attempt_count + 1, last_error=None)
                repository.create_notification_attempt(db, notification, channel, attempt, models.NotificationStatus.sent.value)
                logger.info('Sent notification %s via %s', notification_id, channel)
            except Exception as exc:
                error_text = str(exc)
                next_attempt = attempt + 1
                repository.create_notification_attempt(db, notification, channel, attempt, models.NotificationStatus.failed.value, error_text)
                if next_attempt <= MAX_RETRIES:
                    delay = RETRY_DELAYS_SECONDS[min(next_attempt - 1, len(RETRY_DELAYS_SECONDS) - 1)]
                    run_at_ms = int(time.time() * 1000) + delay * 1000
                    self.queue.enqueue(notification.id, channel_enum, notification.priority, attempt=next_attempt, run_at_ms=run_at_ms)
                    repository.update_notification_status(db, notification, models.NotificationStatus.failed.value, attempt_count=next_attempt, last_error=error_text)
                    logger.warning('Retrying notification %s via %s in %s seconds (%s)', notification_id, channel, delay, error_text)
                else:
                    repository.update_notification_status(db, notification, models.NotificationStatus.failed.value, attempt_count=next_attempt, last_error=error_text)
                    logger.error('Failed notification %s via %s after %s attempts: %s', notification_id, channel, next_attempt - 1, error_text)
        return True

    def _send_channel_notification(self, notification: models.Notification, channel: models.NotificationChannel, attempt: int) -> None:
        if channel == models.NotificationChannel.email:
            self._mock_send_email(notification, attempt)
        elif channel == models.NotificationChannel.sms:
            self._mock_send_sms(notification, attempt)
        elif channel == models.NotificationChannel.push:
            self._mock_send_push(notification, attempt)
        else:
            raise ValueError('Unsupported channel')

    def _mock_send_email(self, notification: models.Notification, attempt: int) -> None:
        logger.info('Mock Email send for %s attempt %s: %s', notification.user_id, attempt, notification.rendered_message)

    def _mock_send_sms(self, notification: models.Notification, attempt: int) -> None:
        logger.info('Mock SMS send for %s attempt %s: %s', notification.user_id, attempt, notification.rendered_message)

    def _mock_send_push(self, notification: models.Notification, attempt: int) -> None:
        logger.info('Mock Push send for %s attempt %s: %s', notification.user_id, attempt, notification.rendered_message)
