"""Fail-closed errors. Client text is a fixed message, never an exception dump."""

DETAIL_MESSAGES = {
    "missing_api_key": (
        "No OpenRouter API key was provided. Set OPENROUTER_API_KEY or send "
        "the X-OpenRouter-Api-Key header."
    ),
    "invalid_input": (
        "The request could not be understood. Send multipart form field "
        "'file', or JSON with a url or base64 payload."
    ),
    "unsupported_media": "The file is not a supported image or video.",
    "fetch_failed": "The media URL could not be fetched.",
    "url_blocked": "The media URL is not allowed.",
    "image_decode_failed": "The image could not be decoded.",
    "video_decode_failed": "The video could not be decoded.",
    "video_too_long": "The video exceeds the configured maximum duration.",
    "no_frames": "No video frames could be extracted.",
    "payload_too_large": "The upload exceeds the configured size limit.",
    "openrouter_error": "The OpenRouter request failed.",
    "openrouter_timeout": "The OpenRouter request timed out.",
    "parse_error": "The model response could not be parsed as an NSFW verdict.",
    "internal_error": "An internal error occurred.",
}


class DetectionError(Exception):
    """A detection step failed. Callers must treat this as NSFW."""

    def __init__(self, reason: str, log_detail: str | None = None) -> None:
        if reason not in DETAIL_MESSAGES:
            reason = "internal_error"
        self.reason = reason
        self.log_detail = log_detail or reason
        super().__init__(reason)

    @property
    def client_detail(self) -> str:
        return DETAIL_MESSAGES[self.reason]
