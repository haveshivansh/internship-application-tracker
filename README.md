# Internship Application Tracker — Your 10x Solution

A small backend system to track internship applications in one place. It replaces scattered notes and spreadsheets with an authenticated API, persistent database, cached dashboard reads, scheduled maintenance, and downloadable PDF reports.

## Problem and 10x claim
Applicants often track company names, roles, dates, and interview stages across scattered notes. This makes it easy to lose updates and difficult to see progress. This tool keeps those records in one searchable, consistent place.

**10x claim:** Updating an application and getting a current progress list takes seconds through one API instead of manually reconciling multiple notes.

## Core features (scope: five)
1. Register/login and protect personal application records.
2. Create, list, view, update, and delete applications.
3. Persist records in SQLite across restarts.
4. Export an application report as PDF.
5. Cache the application list for 30 seconds and invalidate cache after writes.

## FlyRank concepts implemented

| Concept | Where it lives |
|---|---|
| API endpoints | `main.py` — FastAPI routes and Pydantic validation |
| Database | `main.py` — SQLite schema and parameterized queries |
| Authentication | `main.py` — password hashing, signed bearer tokens, protected routes |
| Background jobs | `main.py` — APScheduler daily maintenance heartbeat |
| Reporting — PDF | `main.py` — `/reports/applications.pdf` |
| Caching logic | `main.py` — 30-second per-user list cache with write invalidation |

Six concepts are implemented from the first concept table; no swaps are used.

## Requirements
- Python 3.10+
- Free local tools; no paid API key required.

## Run locally
```bash
python -m venv .venv
```
Windows PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
```
macOS/Linux:
```bash
source .venv/bin/activate
```
Install and run:
```bash
pip install -r requirements.txt
uvicorn main:app --reload
```
The SQLite database and three demo applications are created automatically on first start.

## Demo login
- Email: `demo@example.com`
- Password: `DemoPass123!`

Demo data is for local evaluation only. Change the demo credentials and `SECRET_KEY` before any public deployment.

## 5-minute demo path
1. Open `http://127.0.0.1:8000/docs`.
2. Call `POST /auth/login` with the demo credentials.
3. Copy `access_token`; click **Authorize** and enter `Bearer YOUR_TOKEN`.
4. Call `GET /applications` to see seeded records and `cache_hit`.
5. Call `POST /applications` to add an application.
6. Call `PUT /applications/{id}` to change its status.
7. Call `GET /reports/applications.pdf` to download a PDF.
8. Restart the server and call `GET /applications` again; the records remain.

## API overview
- `POST /auth/register`
- `POST /auth/login`
- `GET /me`
- `GET /applications`
- `POST /applications`
- `GET /applications/{application_id}`
- `PUT /applications/{application_id}`
- `DELETE /applications/{application_id}`
- `GET /reports/applications.pdf`
- `GET /admin/job-runs`

## Security and scope
- Passwords are PBKDF2-hashed; tokens are signed and expire after 24 hours.
- SQL values are parameterized.
- User records are isolated by authenticated user ID.
- No secrets are committed; configure `SECRET_KEY` through environment variables.
- Non-goal: no frontend, email delivery, real job-board scraping, or public multi-user deployment in this capstone.

## Future ideas
A simple web dashboard, calendar reminders, and import/export to CSV.
