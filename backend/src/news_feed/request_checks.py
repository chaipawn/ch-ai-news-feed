from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

EXPECTED_HOSTS = frozenset({"localhost:8000", "127.0.0.1:8000"})
EXPECTED_ORIGINS = frozenset(f"http://{host}" for host in EXPECTED_HOSTS)
READING_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class RequestChecks:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        refusal = _refusal_of(scope) if scope["type"] == "http" else None
        await (refusal or self._app)(scope, receive, send)


def _refusal_of(scope: Scope) -> JSONResponse | None:
    headers = Headers(scope=scope)
    if headers.get("host") not in EXPECTED_HOSTS:
        return _refuse("unexpected_host", "This app only answers requests to its own address.")
    changes_data = scope["method"] not in READING_METHODS
    if changes_data and headers.get("origin") not in {None, *EXPECTED_ORIGINS}:
        return _refuse(
            "unexpected_origin", "Other websites aren't allowed to change data in this app."
        )
    return None


def _refuse(code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=403)
