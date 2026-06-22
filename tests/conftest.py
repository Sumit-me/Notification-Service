import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from app.main import app


def pytest_configure():
    os.environ['DATABASE_URL'] = os.getenv('DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/notification_service')
    os.environ['REDIS_URL'] = os.getenv('REDIS_URL', 'redis://localhost:6379/0')


@pytest.fixture(scope='session')
def client():
    return TestClient(app)
