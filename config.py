from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "舆情告警服务"
    PROJECT_VERSION: str = "1.0.0"

    DATABASE_URL: str = "sqlite:///./alert_service.db"

    SMS_API_URL: str = "https://api.sms-provider.com/send"
    SMS_API_KEY: str = "demo-sms-key"
    WECHAT_WEBHOOK_URL: str = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send"
    DINGTALK_WEBHOOK_URL: str = "https://oapi.dingtalk.com/robot/send"

    ALERT_QUEUE_INTERVAL: int = 5
    MAX_RETRY_TIMES: int = 3

    model_config = {
        "env_file": ".env",
        "case_sensitive": True
    }


settings = Settings()
