"""Identify uploads by magic bytes, not by the client filename."""


def sniff_kind(data: bytes) -> str:
    """Return ``image``, ``video``, or ``unknown``."""
    if len(data) < 12:
        return "unknown"
    if data.startswith(b"\xff\xd8\xff"):
        return "image"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image"
    if data.startswith(b"RIFF") and data[8:12] == b"AVI ":
        return "video"
    if data[4:8] == b"ftyp":
        return "video"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video"
    return "unknown"
