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
    public_files_base_url: str = "http://127.0.0.1:8080"
    min_download_parameter_percent: int = 20
    max_download_parameter_percent: int = 40

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_download_limits(self):
        if self.app_env not in {"dev", "test", "prod"}:
            raise ValueError("app_env must be one of: dev, test, prod")
        if self.file_retention_seconds < 0:
            raise ValueError("file_retention_seconds must not be negative")
        if not 0 <= self.min_download_parameter_percent <= 100:
            raise ValueError("min_download_parameter_percent must be between 0 and 100")
        if not 0 <= self.max_download_parameter_percent <= 100:
            raise ValueError("max_download_parameter_percent must be between 0 and 100")
        if self.max_download_parameter_percent < self.min_download_parameter_percent:
            raise ValueError(
                "max_download_parameter_percent must be greater than or equal "
                "to min_download_parameter_percent"
            )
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

settings = Settings.model_validate({})
