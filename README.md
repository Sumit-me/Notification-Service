# Notification Service

Project overview
----------------
This repository contains a backend Notification Service implemented in Python. It accepts notification requests, renders templates, enforces user channel preferences, and enqueues per-channel delivery jobs into a Redis priority queue. A background worker processes deliveries with retries and exponential backoff. Notifications and delivery attempts are stored in PostgreSQL for audit and tracking. External providers (email/SMS/push) are mocked for this assignment.

Tech stack and rationale
------------------------
- Python + FastAPI: concise, fast to develop, and automatic OpenAPI docs.
- SQLAlchemy + PostgreSQL: reliable persistent storage for notifications and attempt history.
- Redis: used as a persistent priority queue (sorted set) and for lightweight rate-limiting.
- pytest: unit and simple API tests.

The stack separates durable storage (Postgres) from fast queueing (Redis), making scaling and failure isolation easier.

Setup (local development)
-------------------------
1. Clone the repo and open a terminal in the project root.
2. Create and activate a virtual environment:

```powershell
C:/Python313/python.exe -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies:

```powershell
pip install -r requirements.txt
```

4. Start infrastructure components locally:

- PostgreSQL: create the `notification_service` database (default credentials used in `.env` are `postgres:postgres`):

```powershell
psql -U postgres -c "CREATE DATABASE notification_service;"
```

- Redis: running on `localhost:6379`.

5. Configure `.env` with proper `DATABASE_URL` and `REDIS_URL`.

Run the application
-------------------

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for interactive API documentation.

How to run tests
----------------

```powershell
C:/Python313/python.exe -m pytest -q
```

API documentation
-----------------
OpenAPI docs are available at `http://127.0.0.1:8000/docs` after starting the service. The key endpoints are:

- `POST /notifications` — create a notification (body: `user_id`, `template`, `data`, `channels`, `priority`, optional `idempotency_key`).
- `GET /notifications/{id}` — get notification status and attempt summary.
- `GET /users/{user_id}/notifications` — list recent notifications for a user.
- `POST /users/{user_id}/preferences` — set user channel preferences.
- `GET /users/{user_id}/preferences` — get user channel preferences.

