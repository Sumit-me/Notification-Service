from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class ChannelEnum(str, Enum):
    email = 'email'
    sms = 'sms'
    push = 'push'


class PriorityEnum(str, Enum):
    critical = 'critical'
    high = 'high'
    normal = 'normal'
    low = 'low'


class StatusEnum(str, Enum):
    pending = 'pending'
    sent = 'sent'
    delivered = 'delivered'
    failed = 'failed'


class NotificationCreate(BaseModel):
    user_id: str
    template: str = Field(..., min_length=1)
    data: Dict[str, str]
    channels: List[ChannelEnum]
    priority: PriorityEnum = PriorityEnum.normal
    idempotency_key: Optional[str] = None

    @field_validator('channels')
    def validate_channels(cls, value):
        if not value:
            raise ValueError('At least one channel must be selected')
        return value


class NotificationResponse(BaseModel):
    id: str
    user_id: str
    channels: List[ChannelEnum]
    priority: PriorityEnum
    status: StatusEnum
    rendered_message: str
    attempt_count: int
    last_error: Optional[str]
    created_at: str


class NotificationHistoryResponse(BaseModel):
    notifications: List[NotificationResponse]


class PreferenceUpdate(BaseModel):
    email_opt_in: Optional[bool] = None
    sms_opt_in: Optional[bool] = None
    push_opt_in: Optional[bool] = None


class PreferenceResponse(BaseModel):
    user_id: str
    email_opt_in: bool
    sms_opt_in: bool
    push_opt_in: bool


class NotificationStatusResponse(BaseModel):
    id: str
    status: StatusEnum
    attempt_count: int
    last_error: Optional[str]
