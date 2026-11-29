"""ShipOps API — deployment & monitoring console for the ecosystem.

What is REAL here: health checks (genuine HTTP requests against live
URLs), release data (real GitHub commits), and the verify stage of a
pipeline (a real health check). What is SIMULATED: the build / push /
deploy stages — ShipOps has no Render/Vercel API access on the free
tier, so no real deployment ever happens. Every simulated step is
labelled "[simulated]" in logs and mode="simulated" in the API.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .healthcheck import start_checker_thread
from .routers import auth, configvars, dashboard, deployments, releases, services

app = FastAPI(
    title="ShipOps",
    description="Deployment & monitoring console: real health checks, real GitHub releases, simulated pipelines.",
    version="1.0.0",
)

# CORS: the React dev server and the deployed frontend on Vercel call
# this API. The Vercel production domain must be listed here or browsers
# block every API call ("Failed to fetch").
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://shipops.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(services.router)
app.include_router(releases.router)
app.include_router(deployments.router)
app.include_router(dashboard.router)
app.include_router(configvars.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    # Demo seeding: on a fresh (empty) database, create demo users and
    # the service registry. Idempotent — seed_demo() no-ops when users
    # already exist. A seed failure must never block startup.
    try:
        from app.database import SessionLocal
        from app.models import User
        from seed import seed_demo

        db = SessionLocal()
        try:
            if db.query(User).count() == 0:
                seed_demo(db)
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - demo seeding is best-effort
        print(f"Demo seeding skipped: {exc}")
    # Best-effort GitHub sync + health-check loop (background threads).
    try:
        from app.github_client import needs_sync, sync_releases
        from app.database import SessionLocal as _SL
        from app.models import Service as _Svc

        def _initial_sync():
            db = _SL()
            try:
                for svc in db.query(_Svc).filter(_Svc.repo.isnot(None)).all():
                    if needs_sync(db, svc.project):
                        try:
                            sync_releases(db, svc.project, svc.repo)
                        except Exception as exc:  # noqa: BLE001
                            print(f"GitHub sync skipped for {svc.project}: {exc}")
            finally:
                db.close()

        import threading

        threading.Thread(target=_initial_sync, daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        print(f"Initial GitHub sync skipped: {exc}")
    start_checker_thread()


@app.get("/health")
def health():
    return {"status": "ok", "service": "shipops"}


@app.get("/")
def root():
    return {
        "service": "ShipOps",
        "docs": "/docs",
        "health": "/health",
    }
