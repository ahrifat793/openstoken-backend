import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio.to_thread import current_default_thread_limiter
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException

from app.api.deps import SessionDep
from app.api.v1.router import api_router
from app.core.config import settings
from app.schemas.common import ErrorResponse, FieldError, Message
from app.services.reminders import run_reminders

# Most threads only wait for the database or for OpenAI. The default of 40 is too few for that.
THREADS = 200


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    current_default_thread_limiter().total_tokens = THREADS
    # Without this folder a missing photo is a server error instead of "not found"
    (settings.upload_dir / "photos").mkdir(parents=True, exist_ok=True)
    reminders = asyncio.create_task(run_reminders())
    yield
    reminders.cancel()


app = FastAPI(
    title="OPEN STOKEN AI",
    lifespan=lifespan,
    responses={"4XX": {"model": ErrorResponse}, "5XX": {"model": ErrorResponse}},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

# Only photos are public. Resumes will be sent by an API that checks the owner.
app.mount(
    "/uploads/photos", StaticFiles(directory=settings.upload_dir / "photos", check_dir=False)
)


@app.get("/health", include_in_schema=False)
def health(db: SessionDep) -> Message:
    """Check that the app is running and can reach the database."""
    db.execute(text("SELECT 1"))
    return Message(message="ok")


@app.exception_handler(HTTPException)
def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    body = ErrorResponse(message=str(exc.detail))
    return JSONResponse(body.model_dump(), status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected value is left out on purpose, it could be a password.
    errors = [
        FieldError(field=".".join(str(part) for part in error["loc"][1:]), message=error["msg"])
        for error in exc.errors()
    ]
    body = ErrorResponse(message="Some of the information is not valid", errors=errors)
    return JSONResponse(body.model_dump(), status_code=422)


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # The details go to the server log, never to the user.
    body = ErrorResponse(message="Something went wrong. Please try again.")
    return JSONResponse(body.model_dump(), status_code=500)
