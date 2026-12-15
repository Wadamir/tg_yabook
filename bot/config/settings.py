from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator

class Settings(BaseSettings):
    bot_token: str
    yabook_dir: str = "/opt/yabook"
    yabook_books_dir_name: str = "MyBooks"
    yabook_image: str = "yabook-downloader"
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
    app_debug: bool = False
    http_proxy: str = ""
    https_proxy: str = ""
    public_files_base_url: str = "http://127.0.0.1:8080"
    downloader_url: str = "http://downloader:8081"
    file_server_secret: str = "change-me-in-production"
    min_download_parameter_percent: int = 20
    max_download_parameter_percent: int = 40
    download_parameter_keys: str = "utm_place,utm_source,utm_medium,utm_campaign"
    worker_max_attempts: int = 3
    downloader_api_token: str = ""
    yabook_auth_token: str = ""
    downloader_max_parallel: int = 1
    downloader_memory_limit: str = "2g"
    downloader_cpu_quota: int = 150000
    downloader_cpu_period: int = 100000
    downloader_pids_limit: int = 128
    downloader_file_log_enabled: bool = True
    downloader_bot_log_enabled: bool = True

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_download_limits(self):
        if self.app_env == "prod" and not self.downloader_api_token:
            raise ValueError("downloader_api_token must be configured in production")
        if self.downloader_max_parallel < 1:
            raise ValueError("downloader_max_parallel must be at least 1")
        if self.app_env != "test" and (
            not self.file_server_secret
            or self.file_server_secret == "change-me-in-production"
        ):
            raise ValueError(
                "file_server_secret must be configured outside test environment"
            )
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
