from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.status import HTTP_303_SEE_OTHER

from .guest import router as guest_router
from .host import HOST_COOKIE, router as host_router
from .web import BASE

app = FastAPI(title="MyRiad")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")
app.include_router(guest_router)
app.include_router(host_router)


@app.middleware("http")
async def host_gate(request: Request, call_next):
    path = request.url.path
    if path.startswith("/host") and path != "/host/login":
        if request.cookies.get(HOST_COOKIE) != "1":
            return RedirectResponse("/host/login", status_code=HTTP_303_SEE_OTHER)
    return await call_next(request)
