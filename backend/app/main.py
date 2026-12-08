"""FastAPI entry — mounts all routers under /api + serves static web at /."""
import logging
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, engine, SessionLocal
from .models import *  # register all models for create_all
from .seed import run_seed

from .api import auth, stations, users, recordings, license, audit, settings_api, dashboard

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title=settings.app_title, version=settings.version, docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_start():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        run_seed(db)
    log.info("Startup complete · DB ready · admin seeded if needed")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": settings.version}


for r in (auth.router, stations.router, users.router, recordings.router,
          license.router, audit.router, settings_api.router, dashboard.router):
    app.include_router(r, prefix="/api")


# ---- Static web (mount LAST so /api takes priority) ----
WEB_DIR = Path(os.environ.get("VP_WEB_DIR", "/app/web"))


@app.get("/admin")
def admin_redirect():
    return RedirectResponse("/admin.html")


if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="static")
    log.info("Serving static web from: %s", WEB_DIR)
else:
    log.warning("Web dir not found: %s — static UI disabled", WEB_DIR)
