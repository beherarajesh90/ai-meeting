"""Error body from docs/contracts.md section 1, and the one handler set that produces it."""

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.context import request_id_var


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any]
    # Null only when an error is built outside a request, for example in a unit test.
    request_id: str | None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AppError(Exception):
    """Raise this from a route or service to send a contract error."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        self.headers = headers


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(
            code=code, message=message, details=details or {}, request_id=request_id_var.get()
        )
    )
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)


async def _app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    # Field path and rule only. The submitted value could be a password, so it is left out.
    fields = [
        {"loc": [str(part) for part in err["loc"]], "msg": err["msg"]} for err in exc.errors()
    ]
    return error_response(400, "validation_error", "Request is not valid.", {"fields": fields})


_HTTP_CODES = {
    400: ("validation_error", "Request is not valid."),
    404: ("not_found", "Not found."),
    405: ("method_not_allowed", "Method not allowed."),
}


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code, message = _HTTP_CODES.get(exc.status_code, ("http_error", "Request failed."))
    return error_response(exc.status_code, code, message, headers=exc.headers)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)


def use_contract_errors_in_openapi(app: FastAPI) -> None:
    """FastAPI documents 422 with its own shape. The contract says 400 with ErrorResponse."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        components.pop("HTTPValidationError", None)
        components.pop("ValidationError", None)
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                responses = operation.get("responses", {})
                if "422" in responses:
                    del responses["422"]
                    existing = responses.get("400", {}).get("description")
                    responses["400"] = {
                        "description": (
                            f"validation_error, or {existing}" if existing else "validation_error"
                        ),
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorResponse"}
                            }
                        },
                    }
        app.openapi_schema = schema
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
