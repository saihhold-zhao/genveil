"""HTTP API and, when built, the static web UI."""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from genveil.constants import ENV_STATIC_DIR, MODEL_ID
from genveil.detect import DetectResponse, detect_bytes, read_request_bytes, resolve_api_key
from genveil.errors import MediaError
from genveil.openrouter import OpenRouterClassifier
from genveil.redact import RedactFilter

logger = logging.getLogger("genveil")


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    redact = RedactFilter()
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "genveil"):
        target = logging.getLogger(name) if name else logging.getLogger()
        if redact not in target.filters:
            target.addFilter(redact)


def create_app() -> FastAPI:
    _configure_logging()
    app = FastAPI(
        title="Genveil",
        version="0.1.0",
        summary="Self-hosted NSFW detection. Unknown and errors are NSFW.",
    )
    app.state.classifier = OpenRouterClassifier()

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        ffmpeg_ok = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
        body = {
            "status": "ready" if ffmpeg_ok else "not_ready",
            "ffmpeg": ffmpeg_ok,
            "model": MODEL_ID,
        }
        if not ffmpeg_ok:
            return JSONResponse(body, status_code=503)
        return body

    @app.post("/v1/detect/image", response_model=DetectResponse)
    async def detect_image(
        request: Request,
        x_openrouter_api_key: str | None = Header(default=None),
    ) -> DetectResponse:
        return await _detect(request, "image", x_openrouter_api_key)

    @app.post("/v1/detect/video", response_model=DetectResponse)
    async def detect_video(
        request: Request,
        x_openrouter_api_key: str | None = Header(default=None),
    ) -> DetectResponse:
        return await _detect(request, "video", x_openrouter_api_key)

    async def _detect(
        request: Request,
        kind: str,
        header_key: str | None,
    ) -> DetectResponse:
        api_key = resolve_api_key(header_key)
        try:
            data = await read_request_bytes(request, kind)
            return await detect_bytes(
                data,
                kind=kind,
                api_key=api_key,
                classifier=request.app.state.classifier,
            )
        except MediaError as exc:
            return DetectResponse(nsfw=True, model=MODEL_ID, media=kind, error=exc.code)
        except Exception:
            logger.warning("unhandled %s detect failure", kind)
            return DetectResponse(nsfw=True, model=MODEL_ID, media=kind, error="llm_error")

    static_dir = os.environ.get(ENV_STATIC_DIR, "").strip()
    if static_dir and Path(static_dir).is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")
    else:

        @app.get("/")
        def root() -> dict:
            return {
                "service": "genveil",
                "model": MODEL_ID,
                "health": "/health",
                "ready": "/ready",
                "docs": "/docs",
            }

    return app


app = create_app()
