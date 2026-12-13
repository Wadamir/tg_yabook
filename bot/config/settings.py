from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator

class Settings(BaseSettings):
    bot_token: str
    yabook_dir: str = "/opt/yabook"
    yabook_image: str = "yabook_img"
    download_timeout: int = 3600
    file_retention_seconds: int = 86400
    allowed_user_ids: str = ""
    daily_download_limit: int = 3
    download_interval_min_seconds: int = 3600
    download_interval_max_seconds: int = 7200
    db_path: str = "storage/db/bot.sqlite3"
    bot_admin_id: str = ""
    bot_moderator_ids: str = ""
    app_env: str = "dev"
    app_debug: bool = True
    http_proxy: str = ""
    https_proxy: str = ""
    telegram_document_limit_mb: int = 50

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_download_limits(self):
        if self.app_env not in {"dev", "test", "prod"}:
            raise ValueError("app_env must be one of: dev, test, prod")
        if self.telegram_document_limit_mb < 1:
            raise ValueError("telegram_document_limit_mb must be at least 1")
        if self.file_retention_seconds < 0:
            raise ValueError("file_retention_seconds must not be negative")
        if self.daily_download_limit < 1:
            raise ValueError("daily_download_limit must be at least 1")
        if self.download_interval_min_seconds < 3600:
            raise ValueError("download_interval_min_seconds must be at least 3600")
        if self.download_interval_max_seconds < self.download_interval_min_seconds:
            raise ValueError(
                "download_interval_max_seconds must be greater than or equal "
                "to download_interval_min_seconds"
            )
        return self

settings = Settings()
