"""Assembly of the local application: API, protections and compiled interface."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException

from vigie import __version__
from vigie.config.messages import describe_items
from vigie.engine import VigieEngine
from vigie.errors import (
    ConfigurationError,
    ConflictError,
    NotFoundError,
    StorageError,
    VigieError,
)
from vigie_server.routes import demo, history, settings, sources, system
from vigie_server.routes.common import use_demo, use_main
from vigie_server.runtime.app_runtime import DemoInactiveError, Runtime
from vigie_server.schemas.api import ErrorResponse, Health
from vigie_server.security.limits import TooManyRequestsError
from vigie_server.security.middleware import LocalGuard, error_body
from vigie_server.security.session import LocalSession, local_path

logger = logging.getLogger("vigie.app")

STATIC = Path(__file__).parent / "static"
_IMMUTABLE = "public, max-age=31536000, immutable"
_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}


def create_app(
    engine: VigieEngine,
    session: LocalSession,
    port: int,
    *,
    runtime: Runtime | None = None,
    dev_origin: str | None = None,
    static: Path = STATIC,
) -> FastAPI:
    """Application for one database. It owns the engine and closes it when it stops."""
    owned = runtime or Runtime(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await owned.close()

    app = FastAPI(
        title="Vigie",
        version=__version__,
        lifespan=lifespan,
        # The interactive documentation would load scripts from another site.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        separate_input_output_schemas=False,
        # Nothing is measured nor exported, whatever the environment variables say.
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
    )
    app.state.runtime = owned
    _add_error_handlers(app)
    _add_api(app)
    _add_interface(app, session, static)
    app.add_middleware(LocalGuard, session=session, port=port, dev_origin=dev_origin)
    return app


def _add_api(app: FastAPI) -> None:
    @app.get("/api/v1/system/health", tags=["system"], operation_id="health")
    async def health() -> Health:
        return Health(version=__version__)

    app.include_router(demo.router, prefix="/api/v1", responses=_ERRORS)
    workspace = APIRouter()
    for module in (system, sources, history, settings):
        workspace.include_router(module.router)
    app.include_router(
        workspace, prefix="/api/v1", responses=_ERRORS, dependencies=[Depends(use_main)]
    )
    # Same routes, on the database of the demonstration. The contract is identical.
    app.include_router(
        workspace,
        prefix="/api/demo/v1",
        dependencies=[Depends(use_demo)],
        include_in_schema=False,
    )

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def unknown(path: str) -> Response:
        return _error(404, "not_found", "Cette route n'existe pas.")


def _add_interface(app: FastAPI, session: LocalSession, static: Path) -> None:
    @app.get("/session", include_in_schema=False)
    async def open_session(token: str = "", next: str | None = None) -> Response:
        """Exchange the token of the terminal for a cookie that scripts cannot read."""
        response = RedirectResponse(local_path(next), status_code=303)
        if session.accepts(token):
            response.headers["Set-Cookie"] = session.cookie()
        return response

    root = static.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def interface(path: str) -> Response:
        """Compiled files, or the page itself for the addresses handled by the interface."""
        index = root / "index.html"
        if not index.is_file():
            return _error(
                503,
                "interface_missing",
                "L'interface n'est pas compilée. Lancez « npm run build » dans frontend/.",
            )
        if path:
            file = (root / path).resolve()
            if file.is_relative_to(root) and file.is_file():
                cache = _IMMUTABLE if path.startswith("assets/") else "no-cache"
                return FileResponse(file, headers={"Cache-Control": cache})
            if "." in path.rsplit("/", 1)[-1]:
                return _error(404, "not_found", "Ce fichier n'existe pas.")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def _error(
    status: int,
    code: str,
    message: str,
    details: list[str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    items = []
    for line in details or []:
        field, separator, text = line.partition(" : ")
        items.append({"field": field if separator else "", "message": text if separator else line})
    return JSONResponse(error_body(code, message, items), status, headers=headers)


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(VigieError)
    async def expected(_request: Request, error: VigieError) -> JSONResponse:
        match error:
            case ConfigurationError():
                return _error(422, "invalid_configuration", error.message, error.details)
            case NotFoundError():
                return _error(404, "not_found", error.message)
            case DemoInactiveError():
                return _error(409, "demo_inactive", error.message)
            case ConflictError():
                return _error(409, "conflict", error.message)
            case StorageError():
                # The complete path of the database stays in the logs.
                logger.error("storage.failed", extra={"fields": {"reason": error.message}})
                return _error(503, "storage", "La base de données est momentanément inaccessible.")
        return _error(500, "error", error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, error: RequestValidationError) -> JSONResponse:
        # Rejected values are never repeated: they may contain a secret pasted by mistake.
        items = [{**item, "loc": item["loc"][1:] or item["loc"]} for item in error.errors()]
        details = describe_items(items)
        return _error(422, "invalid_request", "Certaines valeurs sont refusées.", details)

    @app.exception_handler(TooManyRequestsError)
    async def limited(_request: Request, error: TooManyRequestsError) -> JSONResponse:
        return _error(
            429,
            "too_many_requests",
            f"Trop de demandes rapprochées. Réessayez dans {error.retry_after} s.",
            headers={"Retry-After": str(error.retry_after)},
        )

    @app.exception_handler(HTTPException)
    async def http(_request: Request, error: HTTPException) -> JSONResponse:
        messages = {404: "Cette route n'existe pas.", 405: "Méthode non acceptée."}
        message = messages.get(error.status_code, str(error.detail))
        code = HTTPStatus(error.status_code).phrase.lower().replace(" ", "_")
        return _error(error.status_code, code, message)

    @app.exception_handler(Exception)
    async def unexpected(_request: Request, _error: Exception) -> JSONResponse:
        logger.exception("request.crashed")
        body = error_body(
            "internal", "Erreur inattendue. Consultez le fichier de logs de Vigie.", []
        )
        return JSONResponse(body, 500)
