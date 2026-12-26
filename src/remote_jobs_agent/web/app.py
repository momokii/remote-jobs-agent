"""FastAPI app factory and service wiring."""

from __future__ import annotations

import contextlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from remote_jobs_agent import __version__
from remote_jobs_agent.criteria import CriteriaError
from remote_jobs_agent.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)
from remote_jobs_agent.scheduler_worker import SchedulerWorker
from remote_jobs_agent.services.accounts import AccountService
from remote_jobs_agent.services.delivery import DeliveryError, DeliveryService
from remote_jobs_agent.services.drafts import DraftService
from remote_jobs_agent.services.inbox import InboxService
from remote_jobs_agent.services.llm import AgentService
from remote_jobs_agent.services.privacy import (
    ConsentService,
    DeleteService,
    ExportService,
    RetentionService,
    install_log_redaction,
)
from remote_jobs_agent.services.profiles import ProfileService
from remote_jobs_agent.services.scan import ScanService
from remote_jobs_agent.services.scheduler import SchedulerService
from remote_jobs_agent.sources.allowlist import SourceNetworkError
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultService
from remote_jobs_agent.web.auth_routes import RedirectToLogin
from remote_jobs_agent.web.auth_routes import router as auth_router
from remote_jobs_agent.web.config import Settings
from remote_jobs_agent.web.headers import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from remote_jobs_agent.web.i18n import Translator, get_translator, resolve_locale
from remote_jobs_agent.web.templating import render_template, safe_next

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"
IMAGE_DIR = STATIC_DIR / "img"


@dataclass
class Services:
    settings: Settings
    translator: Translator
    db: Database
    vault: VaultService
    accounts: AccountService
    profiles: ProfileService
    agent: AgentService
    scan: ScanService
    inbox: InboxService
    drafts: DraftService
    delivery: DeliveryService
    scheduler: SchedulerService
    consent: ConsentService
    export: ExportService
    delete: DeleteService
    retention: RetentionService


def build_services(settings: Settings) -> Services:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        settings.data_dir.chmod(0o700)
    db = Database(settings.database_path)
    db.migrate()
    vault = VaultService(db, settings.data_dir)
    profiles = ProfileService(db, vault, settings.data_dir)
    accounts = AccountService(db)
    agent = AgentService(db, vault, profiles)
    scan = ScanService(db, profiles, agent)
    inbox = InboxService(db)
    drafts = DraftService(db, vault, profiles, scan, agent)
    allow_private_smtp = os.environ.get("RJA_ALLOW_PRIVATE_SMTP", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    delivery = DeliveryService(db, vault, profiles, scan, allow_private_smtp=allow_private_smtp)
    scheduler = SchedulerService(db, profiles, scan, delivery)
    consent = ConsentService(db, profiles=profiles, delivery=delivery)
    return Services(
        settings=settings,
        translator=get_translator(),
        db=db,
        vault=vault,
        accounts=accounts,
        profiles=profiles,
        agent=agent,
        scan=scan,
        inbox=inbox,
        drafts=drafts,
        delivery=delivery,
        scheduler=scheduler,
        consent=consent,
        export=ExportService(db, vault, settings.data_dir, app_version=__version__),
        delete=DeleteService(db, settings.data_dir),
        retention=RetentionService(db, settings.data_dir),
    )


def _wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return request.url.path.startswith("/api") or "application/json" in accept


def safe_error_detail(translator: Translator, locale: str, detail: str | None) -> str | None:
    """Return a detail only when it is a known bilingual catalog key."""
    if not detail:
        return None
    if translator.has_key(locale, detail) or translator.has_key("en", detail):
        return detail
    return None


def _error_response(
    request: Request,
    *,
    status_code: int,
    title_key: str,
    message_key: str,
    detail: str | None = None,
    code: str | None = None,
) -> Response:
    account = getattr(request.state, "account", None)
    locale = getattr(request.state, "locale", None) or resolve_locale(
        account_locale=getattr(account, "locale", None),
        cookie_locale=request.cookies.get("rja_locale"),
        accept_language=request.headers.get("accept-language"),
    )
    translator = request.app.state.services.translator
    visible_detail = safe_error_detail(translator, locale, detail)
    if _wants_json(request):
        body: dict[str, object] = {
            "error": {
                "code": code or f"http_{status_code}",
                "message": translator.t(locale, visible_detail or message_key),
            }
        }
        return JSONResponse(body, status_code=status_code)
    html = render_template(
        request,
        "errors/error.html",
        {
            "title_key": title_key,
            "message_key": message_key,
            "detail": visible_detail,
            "account": account,
            "locale": locale,
            "t": translator.bind(locale),
        },
        status_code=status_code,
    )
    return html


def create_app(settings: Settings | None = None, *, services: Services | None = None) -> FastAPI:
    resolved_settings = settings or Settings.from_env()
    install_log_redaction()
    svc = services or build_services(resolved_settings)

    worker_holder: dict[str, SchedulerWorker | None] = {"worker": None}

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        if resolved_settings.scheduler_enabled:
            worker = SchedulerWorker(
                svc.scheduler,
                poll_seconds=resolved_settings.scheduler_poll_seconds,
                retention=svc.retention,
            )
            worker.start()
            worker_holder["worker"] = worker
        try:
            yield
        finally:
            worker = worker_holder.get("worker")
            if worker is not None:
                worker.stop()

    app = FastAPI(
        title="remote-jobs-agent",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.services = svc
    app.add_middleware(
        SecurityHeadersMiddleware,
        cookie_secure=resolved_settings.cookie_secure,
        trusted_proxies=resolved_settings.trusted_proxies,
    )
    app.add_middleware(
        BodySizeLimitMiddleware,
        cookie_secure=resolved_settings.cookie_secure,
        trusted_proxies=resolved_settings.trusted_proxies,
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=list(resolved_settings.trusted_hosts)
        or ["127.0.0.1", "localhost", "testserver"],
    )
    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon_ico() -> FileResponse:
        return FileResponse(IMAGE_DIR / "favicon.ico", media_type="image/x-icon")

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon_svg() -> FileResponse:
        return FileResponse(IMAGE_DIR / "favicon.svg", media_type="image/svg+xml")

    @app.get("/favicon-32.png", include_in_schema=False)
    def favicon_png() -> FileResponse:
        return FileResponse(IMAGE_DIR / "favicon-32.png", media_type="image/png")

    @app.get("/apple-touch-icon.png", include_in_schema=False)
    def apple_touch_icon() -> FileResponse:
        return FileResponse(IMAGE_DIR / "apple-touch-icon.png", media_type="image/png")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def web_manifest() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json"
        )

    @app.exception_handler(RedirectToLogin)
    async def redirect_login_handler(request: Request, exc: RedirectToLogin) -> RedirectResponse:
        if not request.app.state.services.accounts.has_any_account():
            return RedirectResponse("/setup", status_code=303)
        next_path = safe_next(exc.next_path)
        return RedirectResponse(
            "/login?" + urlencode({"next": next_path}),
            status_code=303,
        )

    @app.exception_handler(CriteriaError)
    async def criteria_error_handler(request: Request, exc: CriteriaError) -> Response:
        return _error_response(
            request,
            status_code=400,
            title_key="error.400.title",
            message_key="error.generic_message",
            detail=str(exc),
            code="validation_error",
        )

    @app.exception_handler(ValidationError)
    async def validation_handler(request: Request, exc: ValidationError) -> Response:
        return _error_response(
            request,
            status_code=400,
            title_key="error.400.title",
            message_key="error.generic_message",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> Response:
        return _error_response(
            request,
            status_code=404,
            title_key="error.404.title",
            message_key="error.not_found_message",
            detail=exc.message if exc.message else None,
            code=exc.code,
        )

    @app.exception_handler(ForbiddenError)
    async def forbidden_handler(request: Request, exc: ForbiddenError) -> Response:
        return _error_response(
            request,
            status_code=403,
            title_key="error.403.title",
            message_key="error.forbidden_message",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(ConflictError)
    async def conflict_handler(request: Request, exc: ConflictError) -> Response:
        return _error_response(
            request,
            status_code=409,
            title_key="error.409.title",
            message_key="error.generic_message",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(AuthenticationError)
    async def auth_error_handler(request: Request, exc: AuthenticationError) -> Response:
        return _error_response(
            request,
            status_code=401,
            title_key="auth.login.title",
            message_key="auth.login.invalid",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(RateLimitError)
    async def rate_limit_handler(request: Request, exc: RateLimitError) -> Response:
        response = _error_response(
            request,
            status_code=429,
            title_key="error.429.title",
            message_key="error.generic_message",
            detail=exc.message,
            code=exc.code,
        )
        if exc.retry_after:
            response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(SourceNetworkError)
    async def source_error_handler(request: Request, exc: SourceNetworkError) -> Response:
        return _error_response(
            request,
            status_code=400,
            title_key="error.400.title",
            message_key="error.generic_message",
            detail=exc.message,
            code=exc.code,
        )

    @app.exception_handler(DeliveryError)
    async def delivery_error_handler(request: Request, exc: DeliveryError) -> Response:
        return _error_response(
            request,
            status_code=400,
            title_key="error.400.title",
            message_key="delivery.error",
            detail=exc.code if _wants_json(request) else None,
            code="delivery_error",
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(request: Request, exc: RequestValidationError) -> Response:
        del exc
        return _error_response(
            request,
            status_code=422,
            title_key="error.422.title",
            message_key="error.generic_message",
            detail="form validation failed",
            code="validation_error",
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
        status = exc.status_code
        key_map = {
            400: ("error.400.title", "error.generic_message"),
            403: ("error.403.title", "error.forbidden_message"),
            404: ("error.404.title", "error.not_found_message"),
            405: ("error.400.title", "error.generic_message"),
            409: ("error.409.title", "error.generic_message"),
            429: ("error.429.title", "error.generic_message"),
        }
        title_key, message_key = key_map.get(status, ("error.500.title", "error.generic_message"))
        return _error_response(
            request,
            status_code=status,
            title_key=title_key,
            message_key=message_key,
            detail=str(exc.detail) if status < 500 and exc.detail else None,
            code=f"http_{status}",
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
        logger.exception("unhandled application error on %s", request.url.path)
        del exc
        return _error_response(
            request,
            status_code=500,
            title_key="error.500.title",
            message_key="error.generic_message",
            code="internal_error",
        )

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        db_ok = True
        try:
            with svc.db.connect() as conn:
                conn.execute("SELECT 1").fetchone()
        except Exception:
            db_ok = False
        vault_ok = svc.vault.check_master_key() if db_ok else False
        if not db_ok or not vault_ok:
            return JSONResponse(
                {
                    "status": "error",
                    "version": __version__,
                    "db": "ok" if db_ok else "error",
                    "vault": "ok" if vault_ok else "error",
                },
                status_code=503,
            )
        return JSONResponse({"status": "ok", "version": __version__, "db": "ok"})

    app.include_router(auth_router)
    from remote_jobs_agent.web import (
        delivery_routes,
        privacy_routes,
        profile_routes,
        review_routes,
        scan_routes,
    )

    app.include_router(profile_routes.router)
    app.include_router(scan_routes.router)
    app.include_router(review_routes.router)
    app.include_router(delivery_routes.router)
    app.include_router(privacy_routes.router)
    return app
