"""Read image and video uploads from multipart or JSON requests."""

from __future__ import annotations

import base64
import binascii
import json

from fastapi import Request

from app.config import Settings
from app.errors import DetectionError
from app.fetch import fetch_media

_OVERHEAD_BYTES = 64 * 1024


def enforce_content_length(request: Request, limit: int) -> None:
    raw = request.headers.get("content-length")
    if raw is None:
        return
    try:
        size = int(raw)
    except ValueError as exc:
        raise DetectionError("invalid_input", "bad content-length") from exc
    if size > limit:
        raise DetectionError("payload_too_large", f"content-length {size}")


def decode_base64_payload(value: str) -> bytes:
    text = value.strip()
    if text.startswith("data:"):
        _header, separator, encoded = text.partition(",")
        if not separator:
            raise DetectionError("invalid_input", "data url missing comma")
        text = encoded.strip()
    try:
        decoded = base64.b64decode(text, validate=False)
    except (ValueError, binascii.Error) as exc:
        raise DetectionError("invalid_input", "bad base64") from exc
    if not decoded:
        raise DetectionError("invalid_input", "empty base64")
    return decoded


async def _read_json(request: Request, limit: int) -> dict:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise DetectionError("payload_too_large", "json body too large")
    if not body:
        raise DetectionError("invalid_input", "empty body")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise DetectionError("invalid_input", "json decode") from exc
    if not isinstance(payload, dict):
        raise DetectionError("invalid_input", "json was not an object")
    return payload


async def _read_upload(request: Request, limit: int) -> bytes:
    try:
        form = await request.form()
    except Exception as exc:
        raise DetectionError("invalid_input", "multipart parse failed") from exc
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        raise DetectionError("invalid_input", "missing file field")
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise DetectionError("payload_too_large", "multipart file too large")
            chunks.append(chunk)
    finally:
        close = getattr(upload, "close", None)
        if close is not None:
            await close()
    if not chunks:
        raise DetectionError("invalid_input", "empty file")
    return b"".join(chunks)


async def _bytes_from_json(
    request: Request,
    settings: Settings,
    *,
    max_bytes: int,
    base64_field: str,
) -> bytes:
    raw_limit = max_bytes * 2 + _OVERHEAD_BYTES
    enforce_content_length(request, raw_limit)
    body = await _read_json(request, raw_limit)
    url = body.get("url")
    encoded = body.get(base64_field)
    # A caller-supplied model id is ignored. Detection stays on the locked model.
    if url not in (None, "") and encoded not in (None, ""):
        raise DetectionError("invalid_input", "both url and base64 were set")
    if isinstance(url, str) and url.strip():
        return await fetch_media(
            url.strip(),
            max_bytes=max_bytes,
            timeout=settings.genveil_fetch_timeout_seconds,
        )
    if isinstance(encoded, str) and encoded.strip():
        data = decode_base64_payload(encoded)
        if len(data) > max_bytes:
            raise DetectionError("payload_too_large", "decoded base64 too large")
        return data
    raise DetectionError("invalid_input", "missing url and base64")


async def load_image_bytes(request: Request, settings: Settings) -> bytes:
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        enforce_content_length(request, settings.genveil_max_image_bytes + _OVERHEAD_BYTES)
        return await _read_upload(request, settings.genveil_max_image_bytes)
    if "application/json" in content_type:
        return await _bytes_from_json(
            request,
            settings,
            max_bytes=settings.genveil_max_image_bytes,
            base64_field="image_base64",
        )
    raise DetectionError("invalid_input", "unsupported content type")


async def load_video_bytes(request: Request, settings: Settings) -> bytes:
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        enforce_content_length(request, settings.genveil_max_video_bytes + _OVERHEAD_BYTES)
        return await _read_upload(request, settings.genveil_max_video_bytes)
    if "application/json" in content_type:
        return await _bytes_from_json(
            request,
            settings,
            max_bytes=settings.genveil_max_video_bytes,
            base64_field="video_base64",
        )
    raise DetectionError("invalid_input", "unsupported content type")
