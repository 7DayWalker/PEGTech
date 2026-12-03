import os
import subprocess
import sys
from pathlib import Path


API_ROOT = Path(__file__).resolve().parents[1]


def test_liveness_is_separate_from_database_readiness(tmp_path):
    db_path = tmp_path / "health.sqlite"
    env = os.environ.copy()
    env.update({
        "DATABASE_URL": f"sqlite:///{db_path}",
        "PYTHONPATH": str(API_ROOT),
        "APP_ENV": "development",
        "RAILWAY_ENVIRONMENT": "",
        "RAILWAY_ENVIRONMENT_NAME": "",
        "PEGTECH_SEED_ON_EMPTY": "",
        "PEGTECH_RESET_ADMIN_PASSWORD": "",
    })
    script = r'''
from app import models
from app.db import Base, engine
Base.metadata.create_all(engine)
import app.main as main

class UnavailableDatabase:
    def connect(self):
        raise RuntimeError("database unavailable for probe test")

main.engine = UnavailableDatabase()
from fastapi.testclient import TestClient
required_paths = {
    "/api/public/enquiries",
    "/api/public/careers/roles",
    "/api/public/careers/apply",
    "/api/public/bookings",
    "/api/public/bookings/settings",
    "/api/public/bookings/availability",
    "/api/enquiries",
    "/api/careers/applications",
}
assert required_paths.issubset(main.app.openapi()["paths"])
with TestClient(main.app) as client:
    live = client.get("/api/health/live")
    ready = client.get("/api/health")
    assert live.status_code == 200, live.text
    assert live.json() == {"ok": True, "service": "pegtech-api", "status": "live"}
    assert ready.status_code == 503, ready.text
print("required routes registered; liveness=200 readiness=503")
'''
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "required routes registered; liveness=200 readiness=503" in result.stdout
