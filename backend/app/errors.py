"""Error body from docs/contracts.md section 1. Real handlers (request ids, logging) come in M1."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any]
    # Null until request ids arrive in M1. The key is always present, as the contract shows.
    request_id: str | None


class ErrorResponse(BaseModel):
    error: ErrorBody


def error_response(
    status_code: int, code: str, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details or {}, request_id=None)
    )
    return JSONResponse(status_code=status_code, content=body.model_dump())


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [
        {"loc": [str(part) for part in err["loc"]], "msg": err["msg"]} for err in exc.errors()
    ]
    return error_response(400, "validation_error", "Request is not valid.", {"fields": fields})


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error)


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
