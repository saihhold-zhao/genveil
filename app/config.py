"""Process configuration. The detection model is intentionally absent."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import FRAMES_PER_SECOND


class Settings(BaseSettings):
    """Operational limits. Credentials come from the environment or a header."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openrouter_api_key: str = ""
    genveil_max_image_bytes: int = Field(default=15 * 1024 * 1024, gt=0)
    genveil_max_video_bytes: int = Field(default=100 * 1024 * 1024, gt=0)
    genveil_max_video_seconds: float = Field(default=120, gt=0)
    genveil_openrouter_timeout_seconds: float = Field(default=60, gt=0)
    genveil_fetch_timeout_seconds: float = Field(default=20, gt=0)
    genveil_log_level: str = "INFO"

    @property
    def max_video_frames(self) -> int:
        """Upper bound on frames extracted at the locked sample rate."""
        return max(1, int(self.genveil_max_video_seconds * FRAMES_PER_SECOND))


def get_settings() -> Settings:
    return Settings()
