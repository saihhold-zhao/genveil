"""Run the API with ``python -m app``."""

import uvicorn

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    level = settings.genveil_log_level.lower()
    if level not in {"critical", "error", "warning", "info", "debug", "trace"}:
        level = "info"
    uvicorn.run("app.main:app", host="0.0.0.0", port=8080, log_level=level)


if __name__ == "__main__":
    main()
