from typing import Dict, List, Optional

from sqlalchemy import select, update
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from app import models


def get_or_create_user_preferences(db: Session, user_id: str) -> models.UserPreference:
    preference = db.get(models.UserPreference, user_id)
    if preference:
        return preference

    preference = models.UserPreference(user_id=user_id)
    db.add(preference)
    db.commit()
    db.refresh(preference)
    return preference


def update_user_preferences(db: Session, user_id: str, updates: Dict[str, Optional[bool]]) -> models.UserPreference:
    preference = get_or_create_user_preferences(db, user_id)
    if updates.get('email_opt_in') is not None:
        preference.email_opt_in = updates['email_opt_in']
    if updates.get('sms_opt_in') is not None:
        preference.sms_opt_in = updates['sms_opt_in']
    if updates.get('push_opt_in') is not None:
        preference.push_opt_in = updates['push_opt_in']
    db.add(preference)
    db.commit()
    db.refresh(preference)
    return preference


def get_user_preferences(db: Session, user_id: str) -> Optional[models.UserPreference]:
    return db.get(models.UserPreference, user_id)


def create_notification(
    db: Session,
    user_id: str,
    channels: List[str],
    template: str,
    payload: Dict[str, str],
    rendered_message: str,
    priority: str,
    idempotency_key: Optional[str] = None,
) -> models.Notification:
    notification = models.Notification(
        user_id=user_id,
        channels=channels,
        template=template,
        payload=payload,
        rendered_message=rendered_message,
        priority=models.NotificationPriority(priority),
        status=models.NotificationStatus.pending,
        idempotency_key=idempotency_key,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


def get_notification_by_id(db: Session, notification_id: str) -> Optional[models.Notification]:
    return db.get(models.Notification, notification_id)


def get_notification_by_idempotency_key(db: Session, idempotency_key: str) -> Optional[models.Notification]:
    if not idempotency_key:
        return None
    stmt = select(models.Notification).where(models.Notification.idempotency_key == idempotency_key)
    result = db.execute(stmt).scalar_one_or_none()
    return result


def get_user_notifications(db: Session, user_id: str, limit: int = 50) -> List[models.Notification]:
    stmt = select(models.Notification).where(models.Notification.user_id == user_id).order_by(models.Notification.created_at.desc()).limit(limit)
    return db.execute(stmt).scalars().all()


def create_notification_attempt(
    db: Session,
    notification: models.Notification,
    channel: str,
    attempt_number: int,
    status: str,
    error_message: Optional[str] = None,
) -> models.NotificationAttempt:
    attempt = models.NotificationAttempt(
        notification_id=notification.id,
        channel=models.NotificationChannel(channel),
        attempt_number=attempt_number,
        status=models.NotificationStatus(status),
        error_message=error_message,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def get_attempts_for_notification(db: Session, notification_id: str) -> List[models.NotificationAttempt]:
    notification = get_notification_by_id(db, notification_id)
    return notification.attempts if notification else []


def update_notification_status(
    db: Session,
    notification: models.Notification,
    status: str,
    attempt_count: Optional[int] = None,
    last_error: Optional[str] = None,
) -> models.Notification:
    notification.status = models.NotificationStatus(status)
    if attempt_count is not None:
        notification.attempt_count = attempt_count
    if last_error is not None:
        notification.last_error = last_error
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification
