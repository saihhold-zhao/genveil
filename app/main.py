"""HTTP API. Detection routes always answer 200 and fail closed."""

from __future__ import annotations

import logging
import subprocess
import time
from typing import Annotated

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import __version__
from app.config import Settings, get_settings
from app.constants import API_KEY_HEADER, MODEL_ID
from app.errors import DetectionError
from app.openrouter import classify_jpeg
from app.redact import configure_logging, push_secrets, reset_secrets
from app.service import Outcome, detect_image_bytes, detect_video_bytes, failed

logger = logging.getLogger("genveil")


class DetectionResult(BaseModel):
    nsfw: bool
    error: bool
    reason: str | None = None
    model: str
    detail: str | None = None
    frames: int | None = None
    composites: int | None = None
    composites_checked: int | None = None


def resolve_api_key(header_value: str | None, settings: Settings) -> str:
    """Prefer a per-request key, then the server environment key."""
    if header_value is not None and header_value.strip():
        return header_value.strip()
    configured = settings.openrouter_api_key.strip()
    if configured:
        return configured
    raise DetectionError("missing_api_key")


def _ffmpeg_available() -> bool:
    try:
        ffmpeg = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            timeout=5,
            check=False,
        )
        ffprobe = subprocess.run(
            ["ffprobe", "-version"],
            capture_output=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return ffmpeg.returncode == 0 and ffprobe.returncode == 0


def _log_outcome(kind: str, outcome: Outcome, elapsed_ms: int) -> None:
    logger.info(
        "detect kind=%s nsfw=%s error=%s reason=%s frames=%s composites=%s checked=%s ms=%s",
        kind,
        outcome.nsfw,
        outcome.error,
        outcome.reason or "-",
        outcome.frames if outcome.frames is not None else "-",
        outcome.composites if outcome.composites is not None else "-",
        outcome.composites_checked if outcome.composites_checked is not None else "-",
        elapsed_ms,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.genveil_log_level)
    app = FastAPI(
        title="Genveil",
        version=__version__,
        summary="Self-hosted NSFW detection for images and videos.",
        description=(
            "Send an image or video. Genveil returns whether it is NSFW. "
            f"Detection is locked to the OpenRouter model `{MODEL_ID}`. "
            "Any error is fail-closed: nsfw is true. "
            f"Provide an OpenRouter key in the {API_KEY_HEADER} header or in "
            "the OPENROUTER_API_KEY environment variable."
        ),
    )
    app.state.settings = settings
    app.state.classify = classify_jpeg

    @app.get("/")
    def root() -> dict:
        return {
            "service": "genveil",
            "version": __version__,
            "model": MODEL_ID,
            "health": "/health",
            "ready": "/ready",
            "docs": "/docs",
        }

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "model": MODEL_ID}

    @app.get("/ready")
    def ready() -> JSONResponse:
        ffmpeg_ok = _ffmpeg_available()
        body = {
            "status": "ok" if ffmpeg_ok else "unavailable",
            "ffmpeg": ffmpeg_ok,
            "model": MODEL_ID,
        }
        return JSONResponse(status_code=200 if ffmpeg_ok else 503, content=body)

    @app.post("/v1/detect/image", response_model=DetectionResult)
    async def detect_image(
        request: Request,
        x_openrouter_api_key: Annotated[str | None, Header(alias=API_KEY_HEADER)] = None,
    ) -> dict:
        return await _handle(request, "image", x_openrouter_api_key)

    @app.post("/v1/detect/video", response_model=DetectionResult)
    async def detect_video(
        request: Request,
        x_openrouter_api_key: Annotated[str | None, Header(alias=API_KEY_HEADER)] = None,
    ) -> dict:
        return await _handle(request, "video", x_openrouter_api_key)

    async def _handle(request: Request, kind: str, header_key: str | None) -> dict:
        started = time.perf_counter()
        active = request.app.state.settings
        token = push_secrets(header_key, active.openrouter_api_key)
        try:
            api_key = resolve_api_key(header_key, active)
            push_secrets(api_key)
            if kind == "image":
                from app.inputs import load_image_bytes

                data = await load_image_bytes(request, active)
                outcome = await detect_image_bytes(
                    data, api_key, active, request.app.state.classify
                )
            else:
                from app.inputs import load_video_bytes

                data = await load_video_bytes(request, active)
                outcome = await detect_video_bytes(
                    data, api_key, active, request.app.state.classify
                )
            _log_outcome(kind, outcome, _elapsed_ms(started))
            return outcome.as_dict()
        except DetectionError as exc:
            logger.warning(
                "detect kind=%s failed reason=%s detail=%s",
                kind,
                exc.reason,
                exc.log_detail,
            )
            outcome = failed(exc.reason)
            _log_outcome(kind, outcome, _elapsed_ms(started))
            return outcome.as_dict()
        except Exception:
            logger.exception("detect kind=%s crashed", kind)
            outcome = failed("internal_error")
            _log_outcome(kind, outcome, _elapsed_ms(started))
            return outcome.as_dict()
        finally:
            reset_secrets(token)

    return app


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


app = create_app()
