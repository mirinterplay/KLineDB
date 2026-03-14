"""Application settings loader.

This module centralizes environment variable parsing and provides a cached
settings object for all runtime components.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_FILE = Path(__file__).resolve().parents[2] / '.env'


class Settings(BaseSettings):
    """Runtime settings parsed from environment variables.

    Attributes:
        app_name: Service display name.
        env: Runtime environment label.
        api_host: Host address for FastAPI server.
        api_port: Port number for query FastAPI server.
        sync_api_port: Port number for sync FastAPI server.
        timezone: System timezone for scheduler jobs.
        mysql_host: MySQL host.
        mysql_port: MySQL port.
        mysql_user: MySQL username.
        mysql_password: MySQL password.
        mysql_db: MySQL database name.
        jvq_token: API token for jvQuant.
        jvq_log_level: Log level passed to jvQuant client.
        cron_full_sync: Cron expression for full K-line sync.
        cron_increment_sync: Cron expression for incremental K-line sync.
        cron_stock_list_sync: Cron expression for stock-list sync.
        max_workers: Thread pool size for data collection.
        batch_size: Reserved batch size setting.
        default_fq: Default adjustment mode for K-line requests.
        default_type: Default K-line type.
        full_sync_limit: Fetch window for full sync.
        increment_limit: Fetch window for incremental sync.
        allow_test_data_reset: Whether test-only table reset API is enabled.
    """

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding='utf-8',
        extra='ignore',
    )

    app_name: str = Field(default='KLine Data Infra', alias='APP_NAME')
    env: Literal['dev', 'test', 'prod'] = Field(default='dev', alias='ENV')
    api_host: str = Field(default='0.0.0.0', alias='API_HOST')
    api_port: int = Field(default=8000, alias='API_PORT')
    sync_api_port: int = Field(default=8001, alias='SYNC_API_PORT')
    timezone: str = Field(default='Asia/Shanghai', alias='TIMEZONE')

    mysql_host: str = Field(default='127.0.0.1', alias='MYSQL_HOST')
    mysql_port: int = Field(default=3306, alias='MYSQL_PORT')
    mysql_user: str = Field(default='root', alias='MYSQL_USER')
    mysql_password: str = Field(default='', alias='MYSQL_PASSWORD')
    mysql_db: str = Field(default='kline_db', alias='MYSQL_DB')

    jvq_token: str = Field(default='', alias='JVQ_TOKEN')
    jvq_log_level: str = Field(default='INFO', alias='JVQ_LOG_LEVEL')

    # 定时任务配置：5 段 cron（分 时 日 月 周）。
    # 优先读取 .env 中同名环境变量，未配置时使用这里的默认值。
    # 下面默认值对应中国时区交易日（周一到周五）晚间执行。
    cron_full_sync: str = Field(default='0 21 * * 1-5', alias='CRON_FULL_SYNC')
    cron_increment_sync: str = Field(default='30 21 * * 1-5', alias='CRON_INCREMENT_SYNC')
    cron_stock_list_sync: str = Field(default='0 20 * * 1-5', alias='CRON_STOCK_LIST_SYNC')

    max_workers: int = Field(default=8, alias='MAX_WORKERS')
    batch_size: int = Field(default=200, alias='BATCH_SIZE')
    default_fq: str = Field(default='前复权', alias='DEFAULT_FQ')
    default_type: str = Field(default='day', alias='DEFAULT_TYPE')
    full_sync_limit: int = Field(default=8000, alias='FULL_SYNC_LIMIT')
    increment_limit: int = Field(default=60, alias='INCREMENT_LIMIT')
    allow_test_data_reset: bool = Field(default=False, alias='ALLOW_TEST_DATA_RESET')

    @property
    def mysql_dsn(self) -> str:
        """Build SQLAlchemy DSN for MySQL.

        Returns:
            A SQLAlchemy connection string using PyMySQL driver.
        """
        return (
            f"mysql+pymysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return process-wide cached settings instance.

    Returns:
        Parsed ``Settings`` object.
    """
    return Settings()
