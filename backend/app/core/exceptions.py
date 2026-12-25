"""Translate business and transport errors at the HTTP boundary."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.modules.administration.application.commands import ReversalError
from app.modules.reviews.application.commands import CaseError
from app.shared.domain.exceptions import DomainError

STATUS = {
    "UNKNOWN_SETTING": 404,
    "USER_NOT_FOUND": 404,
    "SELF_DEMOTION": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    "BENEFICIARY_EXISTS": 409,
    "JOB_NOT_FAILED": 409,
    "BUSY": 409,
    "NOT_FOUND": 404,
    "UNAUTHORIZED": 401,
    "BAD_CREDENTIALS": 401,
    "MFA_REQUIRED": 401,
    "EMAIL_TAKEN": 409,
    "RATE_LIMITED": 429,
    "DELIVERY_UNAVAILABLE": 503,
    "REAUTH_REQUIRED": 403,
    "USER_SUSPENDED": 403,
    "FORBIDDEN": 403,
    "UNVERIFIED": 403,
    "INVALID_OTP": 401,
    "ACCOUNT_NOT_FOUND": 404,
    "DESTINATION_NOT_FOUND": 404,
    "EMPTY_FILE": 400,
    "FILE_TOO_LARGE": 400,
    "UNSUPPORTED_FORMAT": 400,
    "INVALID_REQUEST_TYPE": 400,
    "INVALID_DECISION": 422,
    "RATIONALE_REQUIRED": 422,
}


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=STATUS.get(exc.code, 409 if isinstance(exc, (CaseError, ReversalError)) else 422),
            content={"code": exc.code, "message": str(exc)},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = (
            exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
        )
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {"loc": ()}
        msg = first.get("msg", "بيانات غير صالحة")
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        return JSONResponse(
            status_code=422, content={"code": "VALIDATION_ERROR", "message": f"{loc}: {msg}" if loc else msg}
        )
