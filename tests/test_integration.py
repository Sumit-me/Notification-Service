import time

from app.queue import RedisQueue
from app.service import DeliveryWorker
from app.db import SessionLocal


def test_end_to_end_flow(client):
    user_id = 'integration-user'

    # Ensure user preferences allow channels
    pref_payload = {"email_opt_in": True, "sms_opt_in": True, "push_opt_in": True}
    r = client.post(f'/users/{user_id}/preferences', json=pref_payload)
    assert r.status_code == 200

    # Send a notification with idempotency key
    notif_payload = {
        'user_id': user_id,
        'template': 'Hello {{name}}',
        'data': {'name': 'Tester'},
        'channels': ['email', 'sms', 'push'],
        'priority': 'normal',
        'idempotency_key': 'int-key-1'
    }

    r = client.post('/notifications', json=notif_payload)
    assert r.status_code == 201
    body = r.json()
    notif_id = body['id']

    # Posting again with same idempotency key should return same notification
    r2 = client.post('/notifications', json=notif_payload)
    assert r2.status_code == 201
    assert r2.json()['id'] == notif_id

    # Process queue items using the DeliveryWorker until empty
    queue = RedisQueue()
    worker = DeliveryWorker(SessionLocal, queue)

    processed = 0
    while True:
        did = worker.process_next()
        if not did:
            break
        processed += 1
        if processed > 10:
            break

    # After processing, notification should have attempt_count >= 1
    r3 = client.get(f'/notifications/{notif_id}')
    assert r3.status_code == 200
    status_body = r3.json()
    assert status_body['attempt_count'] >= 1

    # User notifications endpoint should include the notification
    r4 = client.get(f'/users/{user_id}/notifications')
    assert r4.status_code == 200
    data = r4.json()
    ids = [n['id'] for n in data.get('notifications', [])]
    assert notif_id in ids


def test_rate_limit_exceeded(client):
    """Test rate limiting enforces max 100 notifications per hour."""
    from app.queue import RATE_LIMIT_PREFIX
    import redis as redis_lib
    
    user_id = 'rate-limit-exceeded-user'
    queue = RedisQueue()
    
    # Directly set the rate limit counter to 100 in Redis to trigger limit
    key = f'{RATE_LIMIT_PREFIX}{user_id}'
    queue.client.set(key, 100)
    queue.client.expire(key, 3600)
    
    # Next notification should fail
    payload = {
        'user_id': user_id,
        'template': 'Test limit',
        'data': {},
        'channels': ['email'],
        'priority': 'normal'
    }
    r = client.post('/notifications', json=payload)
    assert r.status_code == 429
    assert 'Rate limit exceeded' in r.json()['detail']


def test_user_preferences_respected(client):
    """Test that disabled channels are not enqueued."""
    user_id = 'pref-test-user'
    
    # Disable SMS and Push, enable only Email
    pref_payload = {'email_opt_in': True, 'sms_opt_in': False, 'push_opt_in': False}
    r = client.post(f'/users/{user_id}/preferences', json=pref_payload)
    assert r.status_code == 200
    
    # Send notification requesting all 3 channels
    notif_payload = {
        'user_id': user_id,
        'template': 'Test',
        'data': {},
        'channels': ['email', 'sms', 'push'],
        'priority': 'normal',
        'idempotency_key': 'pref-test-1'
    }
    r = client.post('/notifications', json=notif_payload)
    assert r.status_code == 201
    body = r.json()
    
    # Channels list should only include email
    assert body['channels'] == ['email']


def test_no_channels_enabled_fails(client):
    """Test sending notification when user has no channels enabled fails."""
    user_id = 'no-channels-user'
    
    # Disable all channels
    pref_payload = {'email_opt_in': False, 'sms_opt_in': False, 'push_opt_in': False}
    r = client.post(f'/users/{user_id}/preferences', json=pref_payload)
    assert r.status_code == 200
    
    # Try to send notification
    notif_payload = {
        'user_id': user_id,
        'template': 'Test',
        'data': {},
        'channels': ['email', 'sms'],
        'priority': 'normal'
    }
    r = client.post('/notifications', json=notif_payload)
    assert r.status_code == 400
    assert 'No channels are enabled' in r.json()['detail']


def test_template_rendering_with_multiple_variables(client):
    """Test template rendering with multiple variables."""
    user_id = 'template-user'
    
    pref_payload = {'email_opt_in': True, 'sms_opt_in': True, 'push_opt_in': True}
    client.post(f'/users/{user_id}/preferences', json=pref_payload)
    
    notif_payload = {
        'user_id': user_id,
        'template': 'Hello {{name}}, your order {{order_id}} is ready. Total: {{total}}',
        'data': {'name': 'Alice', 'order_id': '12345', 'total': '$99.99'},
        'channels': ['email'],
        'priority': 'high',
        'idempotency_key': 'template-test-1'
    }
    r = client.post('/notifications', json=notif_payload)
    assert r.status_code == 201
    body = r.json()
    
    # Verify template was rendered correctly
    assert 'Alice' in body['rendered_message']
    assert '12345' in body['rendered_message']
    assert '$99.99' in body['rendered_message']


def test_priority_levels_accepted(client):
    """Test all priority levels (critical, high, normal, low) are accepted."""
    user_id = 'priority-user'
    pref_payload = {'email_opt_in': True, 'sms_opt_in': True, 'push_opt_in': True}
    client.post(f'/users/{user_id}/preferences', json=pref_payload)
    
    for priority in ['critical', 'high', 'normal', 'low']:
        payload = {
            'user_id': user_id,
            'template': f'Priority {priority}',
            'data': {},
            'channels': ['email'],
            'priority': priority,
            'idempotency_key': f'priority-{priority}'
        }
        r = client.post('/notifications', json=payload)
        assert r.status_code == 201
        assert r.json()['priority'] == priority


def test_notification_not_found(client):
    """Test getting a non-existent notification returns 404."""
    r = client.get('/notifications/nonexistent-id-12345')
    assert r.status_code == 404
    assert 'not found' in r.json()['detail'].lower()


def test_empty_channels_request_fails(client):
    """Test sending notification with empty channels list fails validation."""
    user_id = 'empty-channels-user'
    pref_payload = {'email_opt_in': True, 'sms_opt_in': True, 'push_opt_in': True}
    client.post(f'/users/{user_id}/preferences', json=pref_payload)
    
    payload = {
        'user_id': user_id,
        'template': 'Test',
        'data': {},
        'channels': [],
        'priority': 'normal'
    }
    r = client.post('/notifications', json=payload)
    assert r.status_code == 422


def test_get_user_preferences(client):
    """Test retrieving user preferences."""
    user_id = 'get-pref-user'
    
    pref_payload = {'email_opt_in': True, 'sms_opt_in': False, 'push_opt_in': True}
    client.post(f'/users/{user_id}/preferences', json=pref_payload)
    
    r = client.get(f'/users/{user_id}/preferences')
    assert r.status_code == 200
    body = r.json()
    assert body['email_opt_in'] is True
    assert body['sms_opt_in'] is False
    assert body['push_opt_in'] is True


def test_default_user_preferences(client):
    """Test that new users get default preferences (all enabled)."""
    user_id = 'new-user-defaults'
    
    # Get preferences for a user without setting them first
    r = client.get(f'/users/{user_id}/preferences')
    assert r.status_code == 200
    body = r.json()
    
    # Default should be all enabled
    assert body['email_opt_in'] is True
    assert body['sms_opt_in'] is True
    assert body['push_opt_in'] is True


def test_multiple_notifications_for_user(client):
    """Test retrieving multiple notifications for a user."""
    user_id = 'multi-notif-user'
    pref_payload = {'email_opt_in': True, 'sms_opt_in': True, 'push_opt_in': True}
    client.post(f'/users/{user_id}/preferences', json=pref_payload)
    
    # Send 3 notifications
    notif_ids = []
    for i in range(3):
        payload = {
            'user_id': user_id,
            'template': f'Notification {{{{num}}}}',
            'data': {'num': str(i)},
            'channels': ['email'],
            'priority': 'normal',
            'idempotency_key': f'multi-{i}'
        }
        r = client.post('/notifications', json=payload)
        assert r.status_code == 201
        notif_ids.append(r.json()['id'])
    
    # Retrieve user notifications
    r = client.get(f'/users/{user_id}/notifications')
    assert r.status_code == 200
    data = r.json()
    retrieved_ids = [n['id'] for n in data['notifications']]
    
    # All 3 should be in the list
    for nid in notif_ids:
        assert nid in retrieved_ids
