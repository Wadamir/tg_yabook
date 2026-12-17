from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator

class Settings(BaseSettings):
    bot_token: str
    yabook_dir: str = "/opt/yabook"
    yabook_books_dir_name: str = "MyBooks"
    download_timeout: int = 3600
    allowed_user_ids: str = ""
    daily_download_limit: int = 3
    download_interval_min_seconds: int = 3600
    download_interval_max_seconds: int = 7200
    db_path: str = "storage/db/bot.sqlite3"
    bot_admin_id: str = ""
    app_env: str = "dev"
    app_debug: bool = False
    yabook_api_url: str = "http://yabooks:8000"
    min_download_parameter_percent: int = 20
    max_download_parameter_percent: int = 40
    download_parameter_keys: str = "utm_place,utm_source,utm_medium,utm_campaign"
    worker_max_attempts: int = 3

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_download_limits(self):
        if self.app_env not in {"dev", "test", "prod"}:
            raise ValueError("app_env must be one of: dev, test, prod")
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
