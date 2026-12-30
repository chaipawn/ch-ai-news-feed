from dataclasses import asdict, dataclass

from starlette.responses import JSONResponse


@dataclass(frozen=True)
class ErrorDetails:
    code: str
    message: str


@dataclass(frozen=True)
class ErrorBody:
    error: ErrorDetails


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(asdict(ErrorBody(ErrorDetails(code, message))), status_code=status_code)
