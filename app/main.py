import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.status import HTTP_303_SEE_OTHER

from . import db
from .guest import router as guest_router
from .host import is_host, router as host_router
from .web import BASE, render

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app):
    yield
    db.close()


app = FastAPI(title="MyRiad", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
app.include_router(guest_router)
app.include_router(host_router)


def not_found(request: Request):
    response = render(request, "not_found.html")
    response.status_code = 404
    return response


# a typo in the url gets a plain page instead of json or a stack trace
@app.exception_handler(RequestValidationError)
async def bad_url(request: Request, exc):
    return not_found(request)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc):
    if exc.status_code == 404:
        return not_found(request)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(Exception)
async def crash(request: Request, exc):
    logging.getLogger("myriad").exception("unhandled error on %s", request.url.path)
    response = render(request, "not_found.html", crashed=True)
    response.status_code = 500
    return response


@app.middleware("http")
async def host_gate(request: Request, call_next):
    path = request.url.path
    if path.startswith("/host") and path != "/host/login" and not is_host(request):
        return RedirectResponse("/host/login", status_code=HTTP_303_SEE_OTHER)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    # booking links carry their token in the url so it must not leak to other sites
    response.headers["Referrer-Policy"] = "same-origin"
    if path.startswith(("/host", "/booking")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    # quick check that the app can reach postgres
    try:
        db.one_row("SELECT 1 AS ok")
        return {"status": "ok"}
    except Exception:
        logging.getLogger("myriad").exception("health check failed")
        return JSONResponse({"status": "db unreachable"}, status_code=503)
