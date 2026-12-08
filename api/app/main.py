"""
PEGTech — FastAPI backend for client-services agency platform.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

class ImmutableStaticFiles(StaticFiles):
    """Content-hashed assets: safe to cache forever."""
    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        if resp.status_code == 200:
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

print("boot: importing app ...", flush=True)
from app.config import (
    ALLOWED_ORIGINS,
    APP_BUILD,
    PEGTECH_PROSPECTING_CRAWL_ENABLED,
    PROSPECTING_RETENTION_DAYS,
    validate_runtime_config,
)
from app.db import assert_schema_ready, engine
from app.origin_policy import origin_rejection

validate_runtime_config()
print("boot: validating migrated database schema ...", flush=True)
assert_schema_ready()
print("boot: database schema ready", flush=True)


def _seed_if_empty():
    """Demo bootstrap for fresh deployments."""
    if os.environ.get("PEGTECH_SEED_ON_EMPTY", "") != "1":
        return
    from app.db import SessionLocal
    from app import models
    with SessionLocal() as db:
        empty = db.query(models.AdminUser).count() == 0
    if empty:
        from app import seed as _seed
        try:
            _seed.run(reset=False)
            print("PEGTECH_SEED_ON_EMPTY=1 and database is empty — seeded demo data.")
        except Exception as e:
            print(f"seed-on-empty failed (continuing anyway): {e}")


def _reset_admin_if_requested():
    """Explicit opt-in override: sync PEGTECH_ADMIN_EMAIL/PASSWORD onto the
    admin_users table even when it's already populated (e.g. a prior deploy
    seeded the default demo credentials, and setting PEGTECH_ADMIN_PASSWORD
    alone won't touch that existing row — the seed-on-empty path only ever
    runs once, against an empty table)."""
    if os.environ.get("PEGTECH_RESET_ADMIN_PASSWORD", "") != "1":
        return
    from app.db import SessionLocal
    from app import models
    from app.security import hash_password
    from app.config import ADMIN_EMAIL, ADMIN_PASSWORD
    email = ADMIN_EMAIL.strip().lower()
    with SessionLocal() as db:
        try:
            user = db.query(models.AdminUser).filter_by(email=email).first()
            if user:
                user.password_hash = hash_password(ADMIN_PASSWORD)
                user.is_active = True
                db.commit()
                print(f"PEGTECH_RESET_ADMIN_PASSWORD=1 — reset password for existing admin {email}")
            else:
                user = models.AdminUser(
                    email=email,
                    password_hash=hash_password(ADMIN_PASSWORD),
                    name="Admin",
                    role="owner",
                    is_active=True,
                )
                db.add(user)
                db.commit()
                print(f"PEGTECH_RESET_ADMIN_PASSWORD=1 — created missing admin {email}")
        except Exception as e:
            print(f"admin-reset failed (continuing anyway): {e}")


print("boot: checking demo seed ...", flush=True)
_seed_if_empty()
_reset_admin_if_requested()
print("boot: startup sequence complete", flush=True)

# All production routers are required. A missing import must fail startup
# rather than leave a deceptively healthy API with endpoints silently absent.
import importlib
_routers = []
for _mod_name in ("public", "admin", "clients", "projects", "leads",
                  "campaigns", "prospecting", "bookings", "audit", "careers", "chat", "enquiries",
                  "messaging", "webhooks", "media", "meetings"):
    try:
        _mod = importlib.import_module(f"app.routers.{_mod_name}")
    except Exception as _e:
        raise RuntimeError(f"Required router app.routers.{_mod_name} failed to import") from _e
    _routers.append(_mod.router)
    print(f"router loaded: {_mod_name}", flush=True)

try:
    from app.security_routes import router as auth_router
except Exception as _e:
    raise RuntimeError("Required authentication router failed to import") from _e
print("router loaded: auth", flush=True)


async def _conversion_analytics_retention_loop():
    from app.conversion_analytics import purge_expired_conversion_events

    while True:
        try:
            deleted = await asyncio.to_thread(purge_expired_conversion_events)
            if deleted:
                print(f"analytics retention: deleted {deleted} expired event(s)", flush=True)
        except Exception as exc:
            print(f"analytics retention sweep failed: {exc}", flush=True)
        await asyncio.sleep(24 * 60 * 60)


async def _notification_outbox_loop():
    from app.notification_outbox import process_due_notifications, purge_notification_audit

    loop = asyncio.get_running_loop()
    next_retention_sweep = 0.0
    while True:
        try:
            processed = await asyncio.to_thread(process_due_notifications, 10)
            if processed:
                print(f"notification outbox: processed a batch of {processed} due notification(s)", flush=True)
        except Exception as exc:
            print(f"notification outbox delivery sweep failed: {exc}", flush=True)

        if loop.time() >= next_retention_sweep:
            try:
                deleted = await asyncio.to_thread(purge_notification_audit)
                if deleted:
                    print(f"notification outbox retention: deleted {deleted} expired audit record(s)", flush=True)
            except Exception as exc:
                print(f"notification outbox retention sweep failed: {exc}", flush=True)
            next_retention_sweep = loop.time() + 24 * 60 * 60

        await asyncio.sleep(60)


async def _prospecting_retention_loop():
    from app.prospecting_retention import purge_expired_prospecting_data

    while True:
        try:
            deleted = await asyncio.to_thread(purge_expired_prospecting_data)
            if deleted is None:
                await asyncio.sleep(60)
                continue
            total = sum(deleted.values())
            if total:
                print(f"prospecting retention: deleted {total} expired record(s)", flush=True)
        except Exception as exc:
            print(f"prospecting retention sweep failed: {exc}", flush=True)
            await asyncio.sleep(60)
            continue
        await asyncio.sleep(24 * 60 * 60)


async def _prospecting_discovery_loop():
    from app.routers.prospecting import process_next_discovery_run

    while True:
        try:
            processed = await asyncio.to_thread(process_next_discovery_run)
        except Exception as exc:
            print(f"prospecting discovery worker failed: {exc}", flush=True)
            processed = False
        if not processed:
            await asyncio.sleep(3 if PEGTECH_PROSPECTING_CRAWL_ENABLED else 60)


@asynccontextmanager
async def lifespan(_app):
    background_tasks = [
        asyncio.create_task(_conversion_analytics_retention_loop()),
        asyncio.create_task(_notification_outbox_loop()),
        asyncio.create_task(_prospecting_discovery_loop()),
    ]
    if PROSPECTING_RETENTION_DAYS > 0:
        background_tasks.append(asyncio.create_task(_prospecting_retention_loop()))
    try:
        yield
    finally:
        for task in background_tasks:
            task.cancel()
        for task in background_tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="PEGTech — Platform API",
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )


@app.middleware("http")
async def origin_guard(request, call_next):
    """Reject cross-origin mutations and fail closed for cookie-authenticated ones.

    Server-to-server webhooks may legitimately omit Origin; they are validated
    by their provider signatures. Browser mutations carrying the session cookie
    must include a matching, non-null Origin.
    """
    rejection = origin_rejection(
        method=request.method,
        origin=request.headers.get("origin"),
        host=request.headers.get("host"),
        scheme=request.headers.get("x-forwarded-proto") or request.url.scheme,
        has_session_cookie=bool(request.cookies.get("pegtech_session")),
        allowed_origins=ALLOWED_ORIGINS,
    )
    if rejection:
        return JSONResponse({"detail": rejection}, status_code=403)
    return await call_next(request)


@app.get("/api/public/version")
def version():
    return {"v": APP_BUILD}


@app.get("/api/health/live")
def liveness():
    """Liveness probe: the process is serving; deliberately does not touch dependencies."""
    return {"ok": True, "service": "pegtech-api", "status": "live"}


@app.get("/api/health")
def health():
    """Readiness probe: the process is serving and the configured database answers."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        print(f"readiness check failed: database unavailable: {exc}", flush=True)
        raise HTTPException(status_code=503, detail="Database unavailable.") from exc
    return {"ok": True, "service": "pegtech-api", "database": "ready"}



_all_routers = [*_routers]
if auth_router is not None:
    _all_routers.append(auth_router)
for r in _all_routers:
    app.include_router(r)


# ── Serve the built SPA (Vite) with client-side routing fallback ──
SITE_DIST = os.environ.get("SITE_DIST") or os.path.join(os.path.dirname(__file__), "..", "..", "site", "dist")
INDEX = os.path.join(SITE_DIST, "index.html")

if os.path.isfile(INDEX):
    assets_dir = os.path.join(SITE_DIST, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", ImmutableStaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        root = os.path.realpath(SITE_DIST)
        candidate = os.path.realpath(os.path.join(root, full_path))
        headers = {"Cache-Control": "no-cache, must-revalidate"}
        try:
            is_inside_site = os.path.commonpath((root, candidate)) == root
        except ValueError:
            is_inside_site = False
        if full_path and is_inside_site:
            if os.path.isfile(candidate):
                return FileResponse(candidate, headers=headers)
            route_index = os.path.join(candidate, "index.html")
            if os.path.isfile(route_index):
                return FileResponse(route_index, headers=headers)
        return FileResponse(INDEX, headers=headers)
