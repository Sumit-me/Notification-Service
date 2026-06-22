import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    DateTime,
    Enum,
    JSON,
    Text,
    ForeignKey,
    func,
)
from sqlalchemy.orm import relationship

from app.db import Base


class NotificationChannel(str, enum.Enum):
    email = 'email'
    sms = 'sms'
    push = 'push'


class NotificationPriority(str, enum.Enum):
    critical = 'critical'
    high = 'high'
    normal = 'normal'
    low = 'low'


class NotificationStatus(str, enum.Enum):
    pending = 'pending'
    sent = 'sent'
    delivered = 'delivered'
    failed = 'failed'


class UserPreference(Base):
    __tablename__ = 'user_preferences'

    user_id = Column(String, primary_key=True, index=True)
    email_opt_in = Column(Boolean, nullable=False, default=True)
    sms_opt_in = Column(Boolean, nullable=False, default=True)
    push_opt_in = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Notification(Base):
    __tablename__ = 'notifications'

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, index=True, nullable=False)
    channels = Column(JSON, nullable=False)
    template = Column(Text, nullable=False)
    payload = Column(JSON, nullable=False)
    rendered_message = Column(Text, nullable=False)
    priority = Column(Enum(NotificationPriority), nullable=False, default=NotificationPriority.normal)
    status = Column(Enum(NotificationStatus), nullable=False, default=NotificationStatus.pending)
    idempotency_key = Column(String, unique=True, index=True, nullable=True)
    attempt_count = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    attempts = relationship('NotificationAttempt', back_populates='notification', cascade='all, delete-orphan')


class NotificationAttempt(Base):
    __tablename__ = 'notification_attempts'

    id = Column(Integer, primary_key=True, autoincrement=True)
    notification_id = Column(String, ForeignKey('notifications.id', ondelete='CASCADE'), nullable=False)
    channel = Column(Enum(NotificationChannel), nullable=False)
    attempt_number = Column(Integer, nullable=False, default=1)
    status = Column(Enum(NotificationStatus), nullable=False, default=NotificationStatus.pending)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    notification = relationship('Notification', back_populates='attempts')
