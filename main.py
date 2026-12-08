import os, sqlite3, time, hashlib, hmac, base64, json, threading
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Security
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from apscheduler.schedulers.background import BackgroundScheduler
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from fastapi.security import HTTPBearer

DB_PATH = os.getenv("DB_PATH", "tracker.db")
SECRET_KEY = os.getenv("SECRET_KEY", "local-dev-change-this-secret")
TOKEN_TTL_HOURS = 24
CACHE_TTL_SECONDS = 30
_cache = {}
_cache_lock = threading.Lock()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS applications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            company TEXT NOT NULL,
            role TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Applied',
            applied_on TEXT NOT NULL,
            notes TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS job_log(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ran_at TEXT NOT NULL,
            message TEXT NOT NULL
        );
        """)
        # Safe demo seed: only add a demo account if the database is empty.
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            email = "demo@example.com"
            conn.execute(
                "INSERT INTO users(email,password_hash,created_at) VALUES(?,?,?)",
                (email, hash_password("DemoPass123!"), datetime.now(timezone.utc).isoformat())
            )
            uid = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()["id"]
            samples = [
                ("Northstar Labs", "Backend Intern", "Applied", "2026-11-20", "Demo record"),
                ("Brightbyte", "Python Intern", "Interview", "2026-11-25", "Prepare API questions"),
                ("CloudNest", "Junior Developer Intern", "Offer", "2026-12-01", "Demo record")
            ]
            conn.executemany(
                "INSERT INTO applications(user_id,company,role,status,applied_on,notes) VALUES(?,?,?,?,?,?)",
                [(uid, *row) for row in samples]
            )

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 180000)
    return base64.urlsafe_b64encode(salt + digest).decode()

def verify_password(password: str, stored: str) -> bool:
    try:
        raw = base64.urlsafe_b64decode(stored.encode())
        salt, expected = raw[:16], raw[16:]
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 180000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False

def make_token(user_id: int) -> str:
    payload = {"sub": user_id, "exp": int(time.time()) + TOKEN_TTL_HOURS * 3600}
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest()
    signature = base64.urlsafe_b64encode(sig).decode().rstrip("=")
    return body + "." + signature

security = HTTPBearer()

def current_user(credentials = Security(security)):

    token = credentials.credentials

    try:
        body, signature = token.split(".")

        expected = base64.urlsafe_b64encode(
            hmac.new(
                SECRET_KEY.encode(),
                body.encode(),
                hashlib.sha256
            ).digest()
        ).decode().rstrip("=")

        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")

        payload = json.loads(
            base64.urlsafe_b64decode(
                body + "=" * (-len(body) % 4)
            )
        )

        if payload["exp"] < int(time.time()):
            raise ValueError("Token expired")

        with db() as conn:
            user = conn.execute(
                "SELECT id,email FROM users WHERE id=?",
                (payload["sub"],)
            ).fetchone()

        if not user:
            raise ValueError("User not found")

        return dict(user)

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

def invalidate_cache(user_id: int):
    with _cache_lock:
        _cache.pop(user_id, None)

def get_cached_applications(user_id: int):
    now = time.time()
    with _cache_lock:
        item = _cache.get(user_id)
        if item and now - item["created"] < CACHE_TTL_SECONDS:
            return item["data"], True
    with db() as conn:
        rows = conn.execute(
            "SELECT id,company,role,status,applied_on,notes FROM applications WHERE user_id=? ORDER BY id DESC",
            (user_id,)
        ).fetchall()
    data = [dict(r) for r in rows]
    with _cache_lock:
        _cache[user_id] = {"created": now, "data": data}
    return data, False

def scheduled_job():
    # A lightweight scheduled maintenance task: record a daily tracker heartbeat.
    with db() as conn:
        conn.execute(
            "INSERT INTO job_log(ran_at,message) VALUES(?,?)",
            (datetime.now(timezone.utc).isoformat(), "Scheduled tracker maintenance ran")
        )

scheduler = BackgroundScheduler(daemon=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.add_job(scheduled_job, "interval", hours=24, id="daily_maintenance", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)

app = FastAPI(
    title="Internship Application Tracker",
    description="A small authenticated API to track internship applications, cache dashboard reads, run scheduled maintenance, and export PDF reports.",
    version="1.0.0",
    lifespan=lifespan
)
security = HTTPBearer()

class RegisterIn(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: str
    password: str

class ApplicationIn(BaseModel):
    company: str = Field(min_length=1, max_length=100)
    role: str = Field(min_length=1, max_length=100)
    status: str = Field(default="Applied", pattern="^(Applied|Assessment|Interview|Offer|Rejected)$")
    applied_on: str = Field(description="Date in YYYY-MM-DD format")
    notes: str = Field(default="", max_length=1000)

class ApplicationUpdate(BaseModel):
    company: Optional[str] = Field(default=None, min_length=1, max_length=100)
    role: Optional[str] = Field(default=None, min_length=1, max_length=100)
    status: Optional[str] = Field(default=None, pattern="^(Applied|Assessment|Interview|Offer|Rejected)$")
    applied_on: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=1000)

@app.get("/")
def root():
    return {"name": "Internship Application Tracker", "docs": "/docs", "health": "/health"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/auth/register", status_code=201)
def register(data: RegisterIn):
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users(email,password_hash,created_at) VALUES(?,?,?)",
                (data.email.lower().strip(), hash_password(data.password), datetime.now(timezone.utc).isoformat())
            )
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered")
    return {"id": user_id, "email": data.email.lower().strip()}

@app.post("/auth/login")
def login(data: LoginIn):
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (data.email.lower().strip(),)).fetchone()
    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": make_token(user["id"]), "token_type": "bearer", "expires_in_hours": TOKEN_TTL_HOURS}

@app.get("/me")
def me(user=Depends(current_user)):
    return {"id": user["id"], "email": user["email"]}

@app.get("/applications")
def list_applications(user=Depends(current_user)):
    rows, cached = get_cached_applications(user["id"])
    return {"items": rows, "count": len(rows), "cache_hit": cached}

@app.post("/applications", status_code=201)
def create_application(data: ApplicationIn, user=Depends(current_user)):
    try:
        datetime.strptime(data.applied_on, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(422, "applied_on must use YYYY-MM-DD")
    with db() as conn:
        cur = conn.execute(
            """INSERT INTO applications(user_id,company,role,status,applied_on,notes)
               VALUES(?,?,?,?,?,?)""",
            (user["id"], data.company.strip(), data.role.strip(), data.status, data.applied_on, data.notes)
        )
        app_id = cur.lastrowid
    invalidate_cache(user["id"])
    return {"id": app_id, **data.model_dump()}

@app.get("/applications/{application_id}")
def get_application(application_id: int, user=Depends(current_user)):
    with db() as conn:
        row = conn.execute(
            "SELECT id,company,role,status,applied_on,notes FROM applications WHERE id=? AND user_id=?",
            (application_id, user["id"])
        ).fetchone()
    if not row:
        raise HTTPException(404, "Application not found")
    return dict(row)

@app.put("/applications/{application_id}")
def update_application(application_id: int, data: ApplicationUpdate, user=Depends(current_user)):
    updates = data.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(400, "Provide at least one field")
    if "applied_on" in updates:
        try:
            datetime.strptime(updates["applied_on"], "%Y-%m-%d")
        except (ValueError, TypeError):
            raise HTTPException(422, "applied_on must use YYYY-MM-DD")
    fields = list(updates.keys())
    values = [updates[k] for k in fields]
    sql = "UPDATE applications SET " + ", ".join(f"{k}=?" for k in fields) + " WHERE id=? AND user_id=?"
    with db() as conn:
        cur = conn.execute(sql, (*values, application_id, user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Application not found")
    invalidate_cache(user["id"])
    return get_application(application_id, user)

@app.delete("/applications/{application_id}", status_code=204)
def delete_application(application_id: int, user=Depends(current_user)):
    with db() as conn:
        cur = conn.execute("DELETE FROM applications WHERE id=? AND user_id=?", (application_id, user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Application not found")
    invalidate_cache(user["id"])
    return None

@app.get("/reports/applications.pdf")
def export_report(user=Depends(current_user)):
    rows, _ = get_cached_applications(user["id"])
    os.makedirs("reports", exist_ok=True)
    path = os.path.join("reports", f"applications-{user['id']}.pdf")
    pdf = canvas.Canvas(path, pagesize=A4)
    width, height = A4
    y = height - 55
    pdf.setTitle("Internship Application Report")
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(45, y, "Internship Application Report")
    y -= 28
    pdf.setFont("Helvetica", 9)
    pdf.drawString(45, y, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    y -= 30
    for row in rows:
        line = f"#{row['id']}  {row['company']} | {row['role']} | {row['status']} | {row['applied_on']}"
        pdf.drawString(45, y, line[:115])
        y -= 18
        if y < 55:
            pdf.showPage()
            y = height - 55
            pdf.setFont("Helvetica", 9)
    pdf.save()
    return FileResponse(path, media_type="application/pdf", filename="internship-applications.pdf")

@app.get("/admin/job-runs")
def job_runs(user=Depends(current_user)):
    with db() as conn:
        rows = conn.execute("SELECT ran_at,message FROM job_log ORDER BY id DESC LIMIT 20").fetchall()
    return [dict(r) for r in rows]
