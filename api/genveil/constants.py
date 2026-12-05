"""Locked product decisions.

The detection model is not configurable. ``google/gemini-3.8-flash`` is the
official OpenRouter model id (https://openrouter.ai/google/gemini-3.8-flash).
"""

MODEL_ID = "google/gemini-3.8-flash"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Gemini 3.8 Flash always reasons (low / medium / high; there is no "off").
# Low effort plus a token budget large enough for the final JSON keeps the
# true/false answer from being swallowed by reasoning tokens.
REASONING_EFFORT = "low"
MAX_OUTPUT_TOKENS = 1024

SAMPLE_FPS = 2
MAX_FRAMES_PER_COMPOSITE = 16
GRID_MAX_COLS = 4
CELL_PX = 320
GRID_GAP_PX = 6
GRID_PAD_PX = 6
STILL_MAX_EDGE = 1536
JPEG_QUALITY = 85

# 120s at 2 fps. Longer clips are rejected fail-closed instead of scanned
# only at the start (an unscanned tail would be fail-open).
MAX_VIDEO_SECONDS = 120
MAX_SAMPLED_FRAMES = MAX_VIDEO_SECONDS * SAMPLE_FPS

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024

LLM_TIMEOUT_SECONDS = 60.0
FETCH_TIMEOUT_SECONDS = 20.0
FFMPEG_TIMEOUT_SECONDS = 180
MAX_URL_REDIRECTS = 3

API_KEY_HEADER = "X-OpenRouter-Api-Key"
ENV_API_KEY = "OPENROUTER_API_KEY"
ENV_STATIC_DIR = "GENVEIL_STATIC_DIR"

IMAGE_PROMPT = (
    "You are Genveil, a safety classifier. Look at this image and decide if it "
    "contains NSFW content. NSFW means explicit sexual content, pornography, "
    "sexual acts, or nudity showing genitals, bare breasts, or bare buttocks. "
    "Non-sexual images are safe, including clothed people, faces, landscapes, "
    "products, text, and diagrams. If you are unsure, treat it as NSFW. "
    'Reply with JSON only: {"nsfw": true} or {"nsfw": false}. No other text.'
)

COMPOSITE_PROMPT = (
    "You are Genveil, a safety classifier. This image is a grid of video frames "
    "in time order, separated by gaps. Each cell is one frame, numbered from 1. "
    "Decide if ANY frame contains NSFW content. NSFW means explicit sexual "
    "content, pornography, sexual acts, or nudity showing genitals, bare breasts, "
    "or bare buttocks. If any frame is NSFW, or you are unsure, the answer is NSFW. "
    'Reply with JSON only: {"nsfw": true} or {"nsfw": false}. No other text.'
)
