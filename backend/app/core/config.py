from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全部配置来自环境变量 / .env"""

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    # 数据库 / 队列
    database_url: str = "postgresql+psycopg://learncard:learncard_dev@localhost:5432/learncard"
    redis_url: str = "redis://localhost:6379/0"

    # 认证
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 10080  # 7 天

    # LLM
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-flash"
    llm_timeout: int = 90

    # 上传与切分
    max_upload_mb: int = 20
    max_doc_chars: int = 30000
    max_extract_chars: int = 200000
    chunk_size: int = 800
    chunk_overlap: int = 100
    upload_dir: str = "uploads"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
