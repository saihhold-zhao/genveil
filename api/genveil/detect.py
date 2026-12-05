"""Load an image or video and classify it. Every failure returns NSFW true."""

from __future__ import annotations

import base64
import logging
import os
import tempfile
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin

import httpx
from pydantic import BaseModel

from genveil.constants import (
    ENV_API_KEY,
    FETCH_TIMEOUT_SECONDS,
    MAX_IMAGE_BYTES,
    MAX_URL_REDIRECTS,
    MAX_VIDEO_BYTES,
    MODEL_ID,
)
from genveil.errors import MediaError
from genveil.frames import composites_from_frames, extract_video_frames
from genveil.images import prepare_image
from genveil.sniff import sniff_kind
from genveil.ssrf import assert_public_http_url

logger = logging.getLogger("genveil.detect")


class DetectResponse(BaseModel):
    nsfw: bool
    model: str = MODEL_ID
    media: str
    error: str | None = None
    frames: int = 0
    composites: int = 0


class Classifier(Protocol):
    async def classify(
        self,
        jpeg: bytes,
        api_key: str,
        *,
        composite: bool,
    ) -> tuple[bool, str | None]: ...


def resolve_api_key(header_value: str | None) -> str | None:
    """Per-request header wins. Otherwise the server environment variable."""
    if header_value and header_value.strip():
        return header_value.strip()
    env = os.environ.get(ENV_API_KEY, "").strip()
    return env or None


def fail(code: str, media: str, *, frames: int = 0, composites: int = 0) -> DetectResponse:
    return DetectResponse(
        nsfw=True,
        model=MODEL_ID,
        media=media,
        error=code,
        frames=frames,
        composites=composites,
    )


def byte_limit(kind: str) -> int:
    return MAX_IMAGE_BYTES if kind == "image" else MAX_VIDEO_BYTES


def decode_base64_payload(value: str, limit: int) -> bytes:
    raw = value.strip()
    if raw.startswith("data:"):
        comma = raw.find(",")
        if comma < 0:
            raise MediaError("invalid_input")
        raw = raw[comma + 1 :]
    raw = "".join(raw.split())
    if len(raw) > limit * 2:
        raise MediaError("too_large")
    try:
        data = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise MediaError("invalid_input") from exc
    if len(data) > limit:
        raise MediaError("too_large")
    if not data:
        raise MediaError("invalid_input")
    return data


async def fetch_public_url(
    url: str,
    limit: int,
    client: httpx.AsyncClient | None = None,
) -> bytes:
    current = url.strip()
    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient()
    try:
        for _ in range(MAX_URL_REDIRECTS + 1):
            assert_public_http_url(current)
            try:
                async with client.stream(
                    "GET",
                    current,
                    follow_redirects=False,
                    timeout=FETCH_TIMEOUT_SECONDS,
                ) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise MediaError("fetch_error")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise MediaError("fetch_error")
                    announced = response.headers.get("content-length")
                    if announced:
                        try:
                            if int(announced) > limit:
                                raise MediaError("too_large")
                        except ValueError as exc:
                            raise MediaError("fetch_error") from exc
                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > limit:
                            raise MediaError("too_large")
                        chunks.append(chunk)
                    data = b"".join(chunks)
                    if not data:
                        raise MediaError("invalid_input")
                    return data
            except MediaError:
                raise
            except httpx.TimeoutException as exc:
                raise MediaError("fetch_error") from exc
            except httpx.HTTPError as exc:
                raise MediaError("fetch_error") from exc
        raise MediaError("fetch_error")
    finally:
        if owns_client:
            await client.aclose()


async def read_request_bytes(request, kind: str) -> bytes:
    """Accept multipart ``file`` / ``url`` / ``base64`` or a JSON body."""
    limit = byte_limit(kind)
    content_type = request.headers.get("content-type", "")
    try:
        if "multipart/form-data" in content_type:
            form = await request.form()
            try:
                return await _bytes_from_mapping(form, limit)
            finally:
                close = getattr(form, "close", None)
                if close is not None:
                    await close()
        if "application/json" in content_type:
            try:
                body = await request.json()
            except Exception as exc:
                raise MediaError("invalid_input") from exc
            if not isinstance(body, dict):
                raise MediaError("invalid_input")
            return await _bytes_from_mapping(body, limit)
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError("invalid_input") from exc
    raise MediaError("invalid_input")


async def _bytes_from_mapping(mapping, limit: int) -> bytes:
    upload = mapping.get("file")
    if upload is not None and hasattr(upload, "read"):
        data = await upload.read()
        if not isinstance(data, (bytes, bytearray)):
            raise MediaError("invalid_input")
        data = bytes(data)
        if not data:
            raise MediaError("invalid_input")
        if len(data) > limit:
            raise MediaError("too_large")
        return data

    url = _first_str(mapping, ("url", "image_url", "video_url"))
    if url:
        return await fetch_public_url(url, limit)

    encoded = _first_str(mapping, ("base64", "image_base64", "video_base64"))
    if encoded:
        return decode_base64_payload(encoded, limit)
    raise MediaError("invalid_input")


def _first_str(mapping, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


async def classify_payloads(
    payloads: list[bytes],
    *,
    api_key: str,
    composite: bool,
    classifier: Classifier,
) -> tuple[bool, str | None, int]:
    """Classify each JPEG. Stop on NSFW or any error. Return checked count."""
    checked = 0
    for payload in payloads:
        checked += 1
        try:
            nsfw, error = await classifier.classify(
                payload,
                api_key,
                composite=composite,
            )
        except Exception:
            logger.warning("classifier raised")
            return True, "llm_error", checked
        if error or nsfw:
            return True, error, checked
    return False, None, checked


async def detect_bytes(
    data: bytes,
    *,
    kind: str,
    api_key: str | None,
    classifier: Classifier,
) -> DetectResponse:
    if kind not in {"image", "video"}:
        return fail("invalid_input", "image")
    if not api_key:
        return fail("missing_api_key", kind)
    sniffed = sniff_kind(data)
    if sniffed != kind:
        return fail("unsupported_type", kind)

    try:
        if kind == "image":
            payloads, frames = prepare_image(data)
            composite = frames > 1
        else:
            payloads, frames = _video_payloads(data)
            composite = True
    except MediaError as exc:
        return fail(exc.code, kind)
    except Exception:
        logger.warning("media prepare failed")
        return fail("invalid_input", kind)

    nsfw, error, checked = await classify_payloads(
        payloads,
        api_key=api_key,
        composite=composite,
        classifier=classifier,
    )
    return DetectResponse(
        nsfw=nsfw,
        model=MODEL_ID,
        media=kind,
        error=error,
        frames=frames,
        composites=checked,
    )


def _video_payloads(data: bytes) -> tuple[list[bytes], int]:
    with tempfile.TemporaryDirectory(prefix="genveil-") as directory:
        work = Path(directory)
        source = work / "input.bin"
        source.write_bytes(data)
        frames = extract_video_frames(source, work / "frames")
        return composites_from_frames(frames), len(frames)
