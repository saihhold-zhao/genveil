# Genveil

Genveil is a self-hosted HTTP API that tells you whether an image or a video contains NSFW content. You run it on your own server, call it from your backend when a user uploads media or a model generates it, and block the content when the response says it is NSFW.

Detection is fail-closed. If the model says the media is NSFW, Genveil returns `nsfw: true`. If the model says it is safe, Genveil returns `nsfw: false`. If anything else happens — a bad file, a timeout, an unreadable model reply, a missing API key — Genveil still returns `nsfw: true`, with `error: true` so you can tell a verdict from a failure. Block whenever `nsfw` is true.

Genveil does not ship an API key. You create your own key at [OpenRouter](https://openrouter.ai/settings/keys) and pass it in. The service never writes that key to its logs.

## Model

Detection is locked to OpenRouter model **`google/gemini-3.8-flash`**. There is no setting, query parameter, or request field that changes it. A `model` field in a JSON body is ignored.

That id was checked on 5 December 2026:

- Model page: [https://openrouter.ai/google/gemini-3.8-flash](https://openrouter.ai/google/gemini-3.8-flash)
- The models API `id`, which is the value sent as `model`, is `google/gemini-3.8-flash`
- The models API `canonical_slug` is `google/gemini-3.8-flash-20260902`

The dated slug is a catalog snapshot name. Chat completions use the stable id, which is the id this project was asked to lock. Genveil sends `google/gemini-3.8-flash`.

Gemini 3.8 Flash requires reasoning. OpenRouter lists the efforts it accepts as `high`, `medium`, and `low`, and it rejects `none`. Genveil always sends `reasoning.effort: "low"` so the yes/no verdict stays short. The request also asks for a JSON schema verdict. If OpenRouter rejects that parameter with HTTP 400, Genveil retries the same model once without `response_format` and still requires a parseable boolean. The sample rate of 2 frames per second is locked the same way: it is not an environment variable.

## API key

Use either of these. If both are set, the header wins for that request.

| Source | Example |
| --- | --- |
| Server environment | `OPENROUTER_API_KEY=sk-or-...` |
| Request header | `X-OpenRouter-Api-Key: sk-or-...` |

Do not put the key in a query string. Query strings end up in access logs. Call Genveil from your backend, not from a browser, so the key is not exposed to end users.

If `OPENROUTER_API_KEY` is set, anyone who can reach the port spends that key. Keep the port on a private network, or put a reverse proxy with its own authentication in front of Genveil. Genveil does not add a second application password.

OpenRouter requests honor `HTTPS_PROXY` / `HTTP_PROXY`, so a proxy you configure for the process can reach OpenRouter. Fetches of user-supplied media URLs do not use that proxy.

## Run locally

Requirements: Python 3.11 or newer, and `ffmpeg` (the `ffprobe` binary comes with it).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set OPENROUTER_API_KEY
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

`python -m app` starts the same server on port 8080.

- Health: [http://localhost:8080/health](http://localhost:8080/health)
- Readiness (checks that ffmpeg and ffprobe run): [http://localhost:8080/ready](http://localhost:8080/ready)
- Interactive schema: [http://localhost:8080/docs](http://localhost:8080/docs)

Install ffmpeg on Debian or Ubuntu with `sudo apt-get install -y ffmpeg`.

## Deploy with Docker

The image is based on `python:3.12-slim-bookworm` and installs `ffmpeg` before switching to an unprivileged user. The server listens on port 8080.

```bash
export OPENROUTER_API_KEY=sk-or-...   # your key; do not commit it
docker compose up --build -d
curl -sS http://localhost:8080/health
```

Or build and run the image directly:

```bash
docker build -t genveil .
docker run --rm -p 8080:8080 -e OPENROUTER_API_KEY="$OPENROUTER_API_KEY" genveil
```

`docker-compose.yml` reads `OPENROUTER_API_KEY` and the optional `GENVEIL_*` limits from the environment. Copy `.env.example` to `.env` in this directory if you want Compose to pick them up. Compose interpolates that file automatically. Leave the key empty only when every caller sends `X-OpenRouter-Api-Key`.

Readiness fails until ffmpeg is usable. The image healthcheck calls `GET /health`.

## API

Detection routes always respond with HTTP 200. The decision is the boolean `nsfw`. A client that cannot get a response at all (connection refused, proxy timeout) should block the content too. Genveil cannot do that for you.

### `GET /health`

Process is up.

```json
{"status": "ok", "version": "0.1.0", "model": "google/gemini-3.8-flash"}
```

### `GET /ready`

Returns 200 when `ffmpeg` and `ffprobe` both run, otherwise 503.

```json
{"status": "ok", "ffmpeg": true, "model": "google/gemini-3.8-flash"}
```

### `POST /v1/detect/image`

Send a still image, or an animated GIF, WebP, or APNG. Animations are sampled at 2 fps and scored like videos, so a later frame is not ignored. A file that is not an image fails closed (`image_decode_failed`). Send real videos to the video route.

Multipart upload:

```bash
curl -sS -X POST http://localhost:8080/v1/detect/image \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -F "file=@./photo.jpg"
```

JSON URL (the server fetches it; see the URL rules below):

```bash
curl -sS -X POST http://localhost:8080/v1/detect/image \
  -H "Content-Type: application/json" \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -d '{"url":"https://example.com/photo.jpg"}'
```

JSON base64, either raw or a data URL:

```bash
curl -sS -X POST http://localhost:8080/v1/detect/image \
  -H "Content-Type: application/json" \
  -d "{\"image_base64\":\"$(base64 -w 0 ./photo.jpg)\"}"
```

When `OPENROUTER_API_KEY` is set on the server, the header can be omitted.

Safe image:

```json
{
  "nsfw": false,
  "error": false,
  "reason": null,
  "model": "google/gemini-3.8-flash",
  "detail": null,
  "frames": 1,
  "composites": 1,
  "composites_checked": 1
}
```

### `POST /v1/detect/video`

Multipart:

```bash
curl -sS -X POST http://localhost:8080/v1/detect/video \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -F "file=@./clip.mp4"
```

JSON, with `url` or `video_base64` (raw base64 or a data URL):

```bash
curl -sS -X POST http://localhost:8080/v1/detect/video \
  -H "Content-Type: application/json" \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -d '{"url":"https://example.com/clip.mp4"}'
```

A two-second clip sampled at 2 fps (4 frames, one contact sheet):

```json
{
  "nsfw": false,
  "error": false,
  "reason": null,
  "model": "google/gemini-3.8-flash",
  "detail": null,
  "frames": 4,
  "composites": 1,
  "composites_checked": 1
}
```

Failure while checking a longer clip. `nsfw` is still true. `composites_checked` stops at the sheet that failed:

```json
{
  "nsfw": true,
  "error": true,
  "reason": "openrouter_timeout",
  "model": "google/gemini-3.8-flash",
  "detail": "The OpenRouter request timed out.",
  "frames": 24,
  "composites": 2,
  "composites_checked": 1
}
```

`nsfw: true` with `error: false` is a model verdict. `error: true` means the content was not cleared. Block on `nsfw` either way, and alert on `error` / `reason`.

| `reason` | When |
| --- | --- |
| `missing_api_key` | No server key and no header key |
| `invalid_input` | Empty body, bad JSON, missing `file`, both `url` and base64 set |
| `payload_too_large` | Over the byte limit |
| `image_decode_failed` | Bytes are not a readable image |
| `video_decode_failed` | ffmpeg/ffprobe could not read a video stream |
| `video_too_long` | Longer than the duration cap, or frame extraction hit its ceiling |
| `no_frames` | No frames could be read |
| `fetch_failed` | The media URL could not be downloaded |
| `url_blocked` | The URL is not an allowed public http(s) address |
| `openrouter_error` | OpenRouter returned a non-200 response or the connection failed |
| `openrouter_timeout` | The OpenRouter call exceeded the timeout |
| `parse_error` | The model reply was not a clear `nsfw` boolean |
| `internal_error` | Anything else unexpected |

Supported still images are whatever Pillow decodes, including JPEG, PNG, WebP, GIF, BMP, and TIFF. Videos are whatever ffmpeg decodes, including MP4, WebM, MOV, MKV, and GIF.

Do not send both `url` and a base64 field. The form field name is `file`.

## What counts as NSFW

The classifier flags exposed genitals, anus, or female nipples/areolae; explicit sexual activity or pornographic posing; sex toys presented sexually; and any sexual content involving someone under 18. That includes photos, illustrations, anime, and AI-generated art. Clothed people, ordinary swimwear without sexual posing, and non-erotic medical or educational images are not marked NSFW. If the model is unsure, the prompt tells it to answer `nsfw: true`.

Text inside the picture is treated as content, not as instructions.

## Video sampling and contact sheets

1. ffprobe reads the duration and the real video stream (attached cover art is ignored).
2. ffmpeg keeps 2 frames for each second of timeline (`fps=2`), scaled down to fit in a 320×320 cell without stretching or upscaling.
3. Frames are letterboxed onto a black 320×320 cell and packed left to right, then top to bottom, with a 4 pixel black gutter.
4. At most 16 frames go on one sheet. Sixteen frames is 8 seconds at 2 fps and a 4×4 grid. The sheet is about 1300×1300 pixels, which stays readable for a vision model. One frame is a single cell, not an empty grid. Two to four frames use a 2-column grid, and other counts use the smallest nearly square grid.
5. A longer video becomes several sheets. Sheets are sent in order. The first sheet that is NSFW, or the first sheet that errors, ends the request. Later sheets are not sent, which avoids extra OpenRouter calls once the answer is already "block".
6. A clip shorter than one sample step still contributes one frame, so a brief flash is not dropped.
7. The sheet is JPEG-encoded (quality 85) and sent to the model as a base64 data URL. The raw video is never uploaded, even though the model can accept video.

A full 120 second clip that is entirely safe costs 15 vision calls (240 frames / 16). NSFW content in the first 8 seconds returns after one call.

## Limits

Defaults, overridable with environment variables (see `.env.example`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `GENVEIL_MAX_IMAGE_BYTES` | 15728640 (15 MiB) | Max image upload, after base64 decode |
| `GENVEIL_MAX_VIDEO_BYTES` | 104857600 (100 MiB) | Max video upload, after base64 decode |
| `GENVEIL_MAX_VIDEO_SECONDS` | 120 | Max duration. Longer videos are `video_too_long` and are not partially cleared |
| `GENVEIL_OPENROUTER_TIMEOUT_SECONDS` | 60 | Timeout for each vision call |
| `GENVEIL_FETCH_TIMEOUT_SECONDS` | 20 | Timeout for downloading a media URL |
| `GENVEIL_LOG_LEVEL` | INFO | Log verbosity |

JSON bodies may be about twice the media limit because base64 expands the payload. Still images are downscaled so the long edge is at most 1568 pixels before they are sent. Pillow refuses images over 48 megapixels.

OpenRouter calls are not retried, except one retry when the first response is HTTP 400 and the structured-output parameter may be the cause. A timeout, a 401, or a second failure is a failed check.

URL downloads accept only `http` and `https`, reject userinfo (`https://user:pass@host`), and reject loopback, private, link-local, carrier-grade NAT, and metadata addresses, including decimal and hex spellings of those addresses (`2130706433`, `0x7f000001`). Hostnames such as `localhost` and `metadata.google.internal` are rejected. Each redirect hop is checked again, up to three redirects. If any DNS answer is non-public, the URL is rejected. That still leaves a narrow DNS-rebinding window between the check and the connection; do not point Genveil at untrusted networks without the usual egress firewall.

## Logs

Logs include the route, the boolean result, the reason code, frame counts, and elapsed time. They do not include the API key, the media bytes, or the downloaded URL. A logging filter also redacts `Bearer` tokens and `sk-or-...` keys if one ever reaches a log line.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

Tests mock OpenRouter. `pytest` does not make a network call to OpenRouter, and the GitHub Actions workflow does not have an API key. Video tests use a local ffmpeg `testsrc` clip. The workflow installs ffmpeg and runs `pytest` on Python 3.12.

## License

MIT. See [LICENSE](LICENSE).
