import pytest


def test_health_check(client):
    response = client.get('/users/testuser/preferences')
    assert response.status_code in (200, 201)


def test_create_notification_missing_channel(client):
    payload = {
        'user_id': 'user123',
        'template': 'Hello {{name}}',
        'data': {'name': 'Tester'},
        'channels': [],
    }
    response = client.post('/notifications', json=payload)
    assert response.status_code == 422
