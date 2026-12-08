# My 10x Solution — Your Name and Surname

## 1. What problem am I solving?
Internship applicants often track companies, job roles, application dates, and progress stages in scattered notes or spreadsheets. This makes updates inconsistent and makes it harder to review which applications need attention. The Internship Application Tracker puts those records in one protected, persistent system.

**10x claim:** Recording an application and checking the current application pipeline takes seconds through one API instead of manually reconciling several notes.

**Who has this problem:** Students and early-career applicants applying to multiple internships.

**Non-goal:** This capstone will not scrape job boards, send real emails, or build a frontend.

## 2. How did I implement the solution?
I built a Python FastAPI service backed by SQLite. A user registers or logs in and receives a signed bearer token. Protected endpoints use that token to ensure each user can access only their own application records. The database stores company, role, status, application date, and notes. The API validates input and supports create, read, update, and delete operations.

The application list is cached for 30 seconds to reduce repeated database reads; changes invalidate the relevant user's cache. APScheduler runs a daily maintenance heartbeat and records each run in the database. A protected PDF endpoint creates a report of the signed-in user's applications.

### Concepts implemented
1. **API endpoints:** FastAPI routes with validation and HTTP status codes.
2. **Database:** SQLite persistence; data survives server restarts.
3. **Authentication:** Password hashing, signed expiring bearer tokens, and protected routes.
4. **Background jobs:** APScheduler daily maintenance task.
5. **Reporting — PDF:** Downloadable application report.
6. **Caching logic:** 30-second per-user cache with invalidation after writes.

No swaps were needed.

## 3. How to run
1. Install Python 3.10 or newer.
2. Create and activate a virtual environment.
3. Run `pip install -r requirements.txt`.
4. Run `uvicorn main:app --reload`.
5. Open `http://127.0.0.1:8000/docs`.
6. Log in with the local demo account shown in the README.

The database and seeded demo records are created automatically on first run.
