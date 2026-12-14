from __future__ import annotations

import logging
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import auth, categories, notifications, products, receipts
from .config import settings
from .services import watcher

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    watcher.start()
    yield
    watcher.stop()


app = FastAPI(title="vad handlar du?", docs_url="/api/docs",
              openapi_url="/api/openapi.json", lifespan=lifespan)


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    """State-changing API calls must carry X-Requested-With, which a cross-site
    form can't set. Together with SameSite=Lax cookies this blocks CSRF."""
    if request.method in UNSAFE and request.url.path.startswith("/api/") \
            and request.headers.get("x-requested-with") != "vhd":
        return JSONResponse({"detail": "Saknar X-Requested-With"}, status_code=403)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(receipts.router)
app.include_router(products.router)
app.include_router(categories.router)
app.include_router(notifications.router)


@app.get("/api/health")
def health():
    return {"ok": True}


def _mount_spa(static: Path) -> None:
    app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        f = (static / path).resolve()
        if path and f.is_file() and f.is_relative_to(static.resolve()):
            return FileResponse(f)
        return FileResponse(static / "index.html")


if settings.static_dir and Path(settings.static_dir).is_dir():
    _mount_spa(Path(settings.static_dir))
