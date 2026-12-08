from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://onlyreporter:onlyreporter@127.0.0.1:3306/onlyreporter"
    redis_url: str = "redis://127.0.0.1:6379/0"
    data_dir: Path = Path("./data")
    models_dir: Path = Path("./models")

    # 32 bajty zakodowane base64. Klucz główny do AES-256 i podpisu sesji.
    master_key: str = ""
    jwt_secret: str = ""
    session_hours: int = 12
    cookie_secure: bool = False
    # Na czas testów można wyłączyć 2FA (REQUIRE_2FA=false). W produkcji musi być true.
    require_2fa: bool = True

    admin_login: str = "admin"
    admin_password: str = ""

    default_daily_limit_sec: int = 8 * 3600
    timezone: str = "Europe/Warsaw"

    max_duration_sec: int = 1800
    max_upload_mb: int = 8192

    whisper_model: str = "small"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    live_chunk_sec: int = 5

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def originals_dir(self) -> Path:
        return self.data_dir / "originals"

    @property
    def reporters_dir(self) -> Path:
        return self.data_dir / "reporters"

    @property
    def live_dir(self) -> Path:
        return self.data_dir / "live"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.uploads_dir, s.outputs_dir, s.originals_dir, s.reporters_dir, s.live_dir, s.models_dir):
        d.mkdir(parents=True, exist_ok=True)
    return s
