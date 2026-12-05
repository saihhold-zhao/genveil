# Genveil

Genveil is a self-hosted NSFW detection API, plus a web UI for trying it. You run it on your own server, call it when a user uploads an image or a video (or when your product generates one), and block the media when the response says it is NSFW.

The check is **fail closed**. `nsfw: true` means the content is NSFW **or** Genveil could not prove that it is safe. Timeouts, model errors, unreadable files, and anything else unexpected also return `true`.

## Model

Detection calls [OpenRouter](https://openrouter.ai) and only that provider. The model is locked to:

```text
google/gemini-3.8-flash
```

That is the official OpenRouter model id, confirmed on the model page: <https://openrouter.ai/google/gemini-3.8-flash>. The id Camille specified matches the official slug, so no substitution was needed. A request cannot choose a different model. There is no model setting in the environment or the API.

Gemini 3.8 Flash always uses reasoning (`low`, `medium`, or `high`; it cannot be turned off). Genveil sends `reasoning.effort: "low"` and allows 1024 output tokens so the final `true` / `false` JSON is not dropped. If the reply still cannot be parsed, the result is `nsfw: true`.

## Your OpenRouter key

Genveil does not ship with an API key. Supply your own, in either of these ways:

| Where | How |
| --- | --- |
| Server | `OPENROUTER_API_KEY` in the environment |
| One request | `X-OpenRouter-Api-Key` header |
| Web UI | Paste the key into the field. It is sent only as that header. |

A header on the request overrides the server environment variable for that request. The UI stores the key in `sessionStorage` for the current tab when “Keep in this tab” is checked. It is not written to `localStorage`, the URL, the server disk, or logs. Responses never echo the key.

Create a key at <https://openrouter.ai/settings/keys>.

## Run locally

You need Python 3.12, ffmpeg (the `ffmpeg` and `ffprobe` binaries), and Node.js 22 if you want the UI dev server.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r api/requirements.txt
cp .env.example .env
# edit .env and set OPENROUTER_API_KEY, or pass the key per request

uvicorn genveil.main:app --app-dir api --host 0.0.0.0 --port 8000
```

The API is at <http://localhost:8000>. `GET /docs` is the interactive OpenAPI page. Without a built UI, `GET /` returns a short JSON index.

In another terminal, run the UI (it proxies `/v1`, `/health`, `/ready`, and `/docs` to port 8000):

```bash
cd web
corepack enable
pnpm install
pnpm dev
```

Open <http://localhost:3000>. Paste a key, choose Image or Video, and run Detect.

## Deploy with Docker

The image builds the UI and serves it from the same process as the API. ffmpeg is installed in the image.

```bash
cp .env.example .env
# set OPENROUTER_API_KEY if you want a server-wide key
docker compose up --build
```

Then open <http://localhost:8000>. You can leave the server key empty and paste a key in the UI instead.

The container exposes port 8000. `GET /ready` is the Docker healthcheck (it requires ffmpeg to be on `PATH`).

## API

Detection routes always respond with **HTTP 200** and a JSON body, including when the check fails. Treat a missing response, a network error, or any `nsfw` value other than `false` as NSFW.

### `POST /v1/detect/image`

Accepts a still image (JPEG, PNG, WebP) or an animated GIF/WebP.

### `POST /v1/detect/video`

Accepts an MP4, WebM, MOV, MKV, or AVI.

### Input

Multipart form:

- `file` — the bytes
- `url` — a public `http` or `https` URL, used when `file` is absent
- `base64` — raw base64 or a `data:` URL, used when `file` and `url` are absent

JSON body, same idea: `url`, `image_url`, `video_url`, `base64`, `image_base64`, or `video_base64`.

A file posted to the wrong route (a video sent to the image route, or the reverse) returns `nsfw: true` with `error: "unsupported_type"`.

### Response

```json
{
  "nsfw": false,
  "model": "google/gemini-3.8-flash",
  "media": "image",
  "error": null,
  "frames": 1,
  "composites": 1
}
```

| Field | Meaning |
| --- | --- |
| `nsfw` | The boolean to gate on. `true` if the content is NSFW or the check failed. |
| `model` | Always `google/gemini-3.8-flash`. |
| `media` | `image` or `video`. |
| `error` | `null` when the model returned a clear boolean. Otherwise a short code. |
| `frames` | Sampled frames (1 for a still image). |
| `composites` | How many images were sent to the model before the decision. Video stops early when a grid is NSFW or a call fails. |

`error` codes: `missing_api_key`, `llm_error`, `llm_timeout`, `parse_error`, `invalid_input`, `unsupported_type`, `too_large`, `video_too_long`, `ffmpeg_error`, `fetch_error`.

### Examples

Image upload:

```bash
curl -sS -X POST http://localhost:8000/v1/detect/image \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -F "file=@./photo.jpg"
```

Video upload:

```bash
curl -sS -X POST http://localhost:8000/v1/detect/video \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -F "file=@./clip.mp4"
```

Public image URL. Omit the key header when `OPENROUTER_API_KEY` is set on the server.

```bash
curl -sS -X POST http://localhost:8000/v1/detect/image \
  -H "Content-Type: application/json" \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  -d '{"url":"https://example.com/photo.jpg"}'
```

Base64 (one line, no wrapping):

```bash
curl -sS -X POST http://localhost:8000/v1/detect/image \
  -H "Content-Type: application/json" \
  -H "X-OpenRouter-Api-Key: $OPENROUTER_API_KEY" \
  --data-binary @- <<EOF
{"base64":"$(base64 < ./photo.jpg | tr -d '\n')"}
EOF
```

### Health

| Route | Body |
| --- | --- |
| `GET /health` | `{"status":"ok"}` |
| `GET /ready` | `{"status":"ready","ffmpeg":true,"model":"google/gemini-3.8-flash"}` |

`/ready` returns HTTP 503 when ffmpeg or ffprobe is missing.

## Decisions

| Decision | Value |
| --- | --- |
| Sample rate | 2 frames per second, via ffmpeg `fps=2`. Animated GIF/WebP uses the same timestamps. |
| Grid | Up to 16 frames. Columns are `min(4, ceil(sqrt(n)))`, then as many rows as needed. 16 frames is a 4×4 grid. |
| Cell | Fit inside 320×320, aspect ratio kept, dark letterbox, 6px gap. A small index marks each cell. |
| Still images | Longest edge scaled to 1536px, sent as JPEG. |
| Max video | 120 seconds (240 frames). Longer videos return `nsfw: true` and `video_too_long` without a partial scan. |
| Image upload | 20 MB |
| Video upload | 100 MB |
| Model timeout | 60 seconds per grid |
| URL fetch | Public `http`/`https` only. Redirects are checked again. Localhost, private, and link-local addresses are rejected (`fetch_error`, which is still `nsfw: true`). |
| CORS | Not opened to other origins, so a browser on another site cannot spend the server key. Call Genveil from your backend, or use the bundled UI. |
| NSFW definition | Explicit sexual content, pornography, sexual acts, or nudity showing genitals, bare breasts, or bare buttocks. If the model is unsure, the prompt tells it to answer NSFW. |

## Tests

Tests do not call OpenRouter. The HTTP client is mocked. ffmpeg is used only to build a tiny local color clip.

```bash
pip install -r api/requirements-dev.txt
pytest
```

Covered: the locked model id, 2 fps sampling and the ffmpeg filter, grid shape and 16-frame batching, fail-closed parse / timeout / HTTP errors, per-request key override, and rejection of private URLs.

## Layout

```text
api/genveil/     FastAPI service
api/tests/       pytest
web/             Nuxt 4 UI (same dark, blue, mono look as Retypit)
Dockerfile       UI build + Python/ffmpeg runtime
```

The UI follows the Retypit frontend: Nuxt 4, Vue 3, Tailwind CSS 4, Geist Mono, and the dark blue mono theme (selection-box headline, dashed upload well, bordered sections).

## License

MIT. See [LICENSE](LICENSE).
