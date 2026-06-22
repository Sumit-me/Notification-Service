import logging
from typing import Generator
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app import models, repository, schemas
from app.config import RATE_LIMIT_PER_HOUR
from app.db import SessionLocal, init_db
from app.queue import RedisQueue
from app.service import NotificationService
from app.worker import WorkerThread

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

queue = RedisQueue()
worker_thread = WorkerThread(SessionLocal, queue)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    worker_thread.start()
    try:
        yield
    finally:
        worker_thread.stop()


app = FastAPI(title='Notification Service', version='1.0', lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.post('/notifications', response_model=schemas.NotificationResponse, status_code=status.HTTP_201_CREATED)
def send_notification(payload: schemas.NotificationCreate, db: Session = Depends(get_db)) -> schemas.NotificationResponse:
    current_count = queue.get_rate_limit_count(payload.user_id)
    if current_count >= RATE_LIMIT_PER_HOUR:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail='Rate limit exceeded')

    try:
        service = NotificationService(db)
        notification = service.create_notification(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    queue.increment_rate_limit(payload.user_id)
    return schemas.NotificationResponse(
        id=notification.id,
        user_id=notification.user_id,
        channels=[models.NotificationChannel(channel) for channel in notification.channels],
        priority=notification.priority,
        status=notification.status,
        rendered_message=notification.rendered_message,
        attempt_count=notification.attempt_count,
        last_error=notification.last_error,
        created_at=notification.created_at.isoformat(),
    )


@app.get('/notifications/{notification_id}', response_model=schemas.NotificationStatusResponse)
def get_notification_status(notification_id: str, db: Session = Depends(get_db)) -> schemas.NotificationStatusResponse:
    notification = repository.get_notification_by_id(db, notification_id)
    if not notification:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Notification not found')

    return schemas.NotificationStatusResponse(
        id=notification.id,
        status=notification.status,
        attempt_count=notification.attempt_count,
        last_error=notification.last_error,
    )


@app.get('/users/{user_id}/notifications', response_model=schemas.NotificationHistoryResponse)
def get_notifications_for_user(user_id: str, db: Session = Depends(get_db)) -> schemas.NotificationHistoryResponse:
    notifications = repository.get_user_notifications(db, user_id)
    return schemas.NotificationHistoryResponse(
        notifications=[
            schemas.NotificationResponse(
                id=notification.id,
                user_id=notification.user_id,
                channels=[models.NotificationChannel(channel) for channel in notification.channels],
                priority=notification.priority,
                status=notification.status,
                rendered_message=notification.rendered_message,
                attempt_count=notification.attempt_count,
                last_error=notification.last_error,
                created_at=notification.created_at.isoformat(),
            )
            for notification in notifications
        ]
    )


@app.post('/users/{user_id}/preferences', response_model=schemas.PreferenceResponse)
def set_user_preferences(user_id: str, preferences: schemas.PreferenceUpdate, db: Session = Depends(get_db)) -> schemas.PreferenceResponse:
    preference = repository.update_user_preferences(db, user_id, preferences.model_dump())
    return schemas.PreferenceResponse(
        user_id=preference.user_id,
        email_opt_in=preference.email_opt_in,
        sms_opt_in=preference.sms_opt_in,
        push_opt_in=preference.push_opt_in,
    )


@app.get('/users/{user_id}/preferences', response_model=schemas.PreferenceResponse)
def get_user_preferences(user_id: str, db: Session = Depends(get_db)) -> schemas.PreferenceResponse:
    preference = repository.get_or_create_user_preferences(db, user_id)
    return schemas.PreferenceResponse(
        user_id=preference.user_id,
        email_opt_in=preference.email_opt_in,
        sms_opt_in=preference.sms_opt_in,
        push_opt_in=preference.push_opt_in,
    )
