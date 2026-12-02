import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from ai_agent.agent.loop import AgentStepLimitError, InvalidStructuredOutputError
from ai_agent.core.errors import AppError
from ai_agent.llm.provider import (
    LLMError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

# Our error type -> (HTTP status, stable code, title the client sees)
LLM_ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    LLMTimeoutError: (504, "llm_timeout", "The assistant took too long to answer."),
    LLMRateLimitedError: (503, "llm_rate_limited", "The assistant is busy right now."),
    LLMUnavailableError: (
        503,
        "llm_unavailable",
        "The assistant is temporarily unavailable.",
    ),
    AgentStepLimitError: (
        502,
        "agent_step_limit",
        "The assistant could not finish this step.",
    ),
    InvalidStructuredOutputError: (
        502,
        "llm_invalid_output",
        "The assistant gave an unusable answer. Try again.",
    ),
}
LLM_ERROR_DEFAULT = (502, "llm_error", "The assistant could not answer.")

# Framework errors (unknown route, wrong method) -> stable code
HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}


class FieldError(BaseModel):
    loc: list[str | int]  # ["body", "email"]
    message: str


class Problem(BaseModel):
    """Problem Details (RFC 9457) body with our stable `code`."""

    type: str = "about:blank"
    title: str
    status: int
    code: str
    errors: list[FieldError] | None = None  # only on validation errors


def problem_response(
    problem: Problem, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=problem.status,
        media_type="application/problem+json",
        content=problem.model_dump(exclude_none=True),
        headers=headers,
    )


def llm_problem(exc: Exception, path: str) -> Problem:
    """Logs the full error and returns the safe version for the client."""
    status, code, title = LLM_ERRORS.get(type(exc), LLM_ERROR_DEFAULT)
    logger.warning("LLM call failed: code=%s path=%s", code, path, exc_info=exc)
    return Problem(title=title, status=status, code=code)


def app_problem(exc: AppError) -> Problem:
    level = logging.WARNING if exc.status >= 500 else logging.INFO
    logger.log(level, "request failed: code=%s detail=%s", exc.code, exc)
    return Problem(title=exc.title, status=exc.status, code=exc.code)


def problem_for(exc: Exception, path: str) -> Problem:
    """
    For failures after a streamed response has started (the status is already 200):
    the same Problem Details a normal response would carry, sent as an `error` event.
    """
    if isinstance(exc, LLMError):
        return llm_problem(exc, path)
    if isinstance(exc, AppError):
        return app_problem(exc)
    logger.error("unhandled error in stream: path=%s", path, exc_info=exc)
    return Problem(title="Something went wrong.", status=500, code="internal_error")


async def handle_llm_error(request: Request, exc: Exception) -> JSONResponse:
    return problem_response(llm_problem(exc, request.url.path))


async def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # registered for AppError only
    return problem_response(app_problem(exc), exc.headers())


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    """422 with where and what, but never the rejected value: it may be a password."""
    assert isinstance(exc, RequestValidationError)
    errors = [
        FieldError(loc=list(error["loc"]), message=error["msg"])
        for error in exc.errors()
    ]
    problem = Problem(
        title="The request is not valid.",
        status=422,
        code="validation_failed",
        errors=errors,
    )
    return problem_response(problem)


async def handle_http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    problem = Problem(
        title=str(exc.detail),
        status=exc.status_code,
        code=HTTP_CODES.get(exc.status_code, "http_error"),
    )
    return problem_response(problem, exc.headers)


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Already logged with its stack trace by RequestContextMiddleware.
    problem = Problem(title="Something went wrong.", status=500, code="internal_error")
    return problem_response(problem)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LLMError, handle_llm_error)
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
