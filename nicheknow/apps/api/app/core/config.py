"""应用配置。骨架阶段只用环境变量，未接入 settings 文件。"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "泥车知道 API"
    api_prefix: str = "/v1"
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://nicheknow.cn",
    ]
    # 接入真实检索后使用
    meilisearch_url: str = "http://localhost:7700"
    meilisearch_key: str = ""
    # 留空 = 不连数据库，仓库层回落演示数据；本地开发在 .env 里填 sqlite+aiosqlite:///./dev.db
    database_url: str = ""
    # 一个人最多收藏多少条办事指南；超出时丢最旧的一条
    guide_favorite_limit: int = 30
    # 条目收藏上限；超出时丢最旧的一条
    item_favorite_limit: int = 100
    # 管理后台口令：留空 = 后台整体关闭（所有 /v1/admin/* 返回 503），避免演示环境裸奔
    admin_token: str = ""


settings = Settings()
