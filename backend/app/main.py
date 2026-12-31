from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import ensure_dirs, get_settings
from .database import ensure_schema, get_session_factory, init_db
from .models import Setting, User
from .routers import ai as ai_router
from .routers import audit as audit_router
from .routers import auth as auth_router
from .routers import config_backup as config_backup_router
from .routers import commands as commands_router
from .routers import inspection as inspection_router
from .routers import launchpad as launchpad_router
from .routers import links as links_router
from .routers import settings as settings_router
from .routers import system as system_router
from .routers import topology as topology_router
from .routers import tools as tools_router
from .security import hash_password
from .services.settings_store import DEFAULTS, set_setting

logging.basicConfig(
    level=get_settings().log_level.upper(),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
log = logging.getLogger("opsdock")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    ensure_dirs(settings)
    init_db()
    added_cols = ensure_schema()
    if added_cols:
        log.info("Schema upgraded, added columns: %s", ", ".join(added_cols))
    db = get_session_factory()()
    try:
        for key, value in DEFAULTS.items():
            if db.get(Setting, key) is None:
                set_setting(db, key, value)
        admin = db.scalar(select(User).where(User.username == "admin"))
        if admin is None:
            admin = User(username="admin", display_name="管理员", role="admin")
            db.add(admin)
            db.flush()
        if not admin.password_hash and settings.admin_passcode and len(settings.admin_passcode) >= 6:
            admin.password_hash = hash_password(settings.admin_passcode)
        db.commit()
        from .services.command_render import seed_builtin_templates
        seeded = seed_builtin_templates(db)
        db.commit()
        if seeded:
            log.info("Seeded %d built-in command templates", seeded)
        from .routers.launchpad import seed_local_tools
        seeded_tools = seed_local_tools(db)
        if seeded_tools:
            log.info("Seeded %d example local tools for launchpad", seeded_tools)
    finally:
        db.close()
    from .services.scheduler import start_scheduler, stop_scheduler
    from .services.config_backup import recover_interrupted_runs
    recover_interrupted_runs()
    start_scheduler()
    log.info("OpsDock %s started (data dir: %s)", settings.version, settings.data_path)
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title="OpsDock API",
    version=get_settings().version,
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        body = {"error": {"code": detail.get("code", "ERROR"), "message": detail.get("message", "")}}
    else:
        body = {"error": {"code": "HTTP_ERROR", "message": str(detail)}}
    return JSONResponse(status_code=exc.status_code, content=body, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(x) for x in first.get("loc", [])[1:]) if first.get("loc") else ""
    msg = str(first.get("msg", "参数校验失败"))
    clean = [{"loc": [str(x) for x in e.get("loc", [])], "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))} for e in errors[:10]]
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": f"参数校验失败：{loc} {msg}".strip(), "details": clean}},
    )


API_PREFIX = "/api/v1"
app.include_router(auth_router.router, prefix=API_PREFIX)
app.include_router(ai_router.router, prefix=API_PREFIX)
app.include_router(commands_router.router, prefix=API_PREFIX)
app.include_router(links_router.router, prefix=API_PREFIX)
app.include_router(launchpad_router.router, prefix=API_PREFIX)
app.include_router(inspection_router.router, prefix=API_PREFIX)
app.include_router(tools_router.router, prefix=API_PREFIX)
app.include_router(settings_router.router, prefix=API_PREFIX)
app.include_router(audit_router.router, prefix=API_PREFIX)
app.include_router(system_router.router, prefix=API_PREFIX)
app.include_router(topology_router.router, prefix=API_PREFIX)
app.include_router(config_backup_router.router, prefix=API_PREFIX)


def _mount_frontend() -> None:
    dist = Path(get_settings().frontend_dist)
    if not dist.is_dir():
        log.info("Frontend dist not found at %s; API-only mode", dist)
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")
    dist_resolved = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"error": {"code": "NOT_FOUND", "message": "接口不存在"}})
        if full_path:
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist_resolved)
                if candidate.is_file():
                    return FileResponse(str(candidate))
            except ValueError:
                pass
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(str(index))
        return JSONResponse(status_code=404, content={"error": {"code": "NOT_FOUND", "message": "Not Found"}})


_mount_frontend()
