from fastapi.testclient import TestClient
import os
os.environ["DB_PATH"] = "test_tracker.db"
os.environ["SECRET_KEY"] = "test-secret-key-for-tests"
from main import app

def test_health():
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
