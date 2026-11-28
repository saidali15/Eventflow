from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    app_name: str = "EventFlow"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    database_url: str
    jwt_secret: SecretStr = Field(min_length=32)
    api_key_pepper: SecretStr = Field(min_length=32)
    token_minutes: int = Field(default=45, gt=0, le=1440)
    max_request_bytes: int = Field(default=524288, ge=1024)
    max_payload_bytes: int = Field(default=262144, ge=128)
    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    redis_url: SecretStr | None = None
    publish_requests_per_minute: int = Field(default=600, ge=1, le=100000)
    gateway_configured: bool = False
    rabbitmq_url: SecretStr | None = None
    webhook_signing_key: SecretStr | None = Field(default=None, min_length=32)
    webhook_local_receiver: bool = False
    webhook_docker_receiver: bool = False
    webhook_allowed_hosts: list[str] = Field(default_factory=list)
    webhook_max_attempts: int = Field(default=5, ge=1, le=12)

    @model_validator(mode="after")
    def check_configuration(self):
        if not self.database_url.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use postgresql+asyncpg")
        if self.jwt_secret == self.api_key_pepper:
            raise ValueError("Use independent secrets")
        if any(
            value.get_secret_value().startswith("REPLACE_")
            for value in (self.jwt_secret, self.api_key_pepper)
        ):
            raise ValueError("Replace the example secrets")
        if self.max_payload_bytes >= self.max_request_bytes:
            raise ValueError("Payload limit must be below request limit")
        if self.app_env == "production" and (
            self.debug
            or any(not origin.startswith("https://") for origin in self.cors_origins)
        ):
            raise ValueError("Production requires HTTPS origins and debug disabled")
        if (
            self.redis_url is not None
            and not self.redis_url.get_secret_value().startswith(
                ("redis://", "rediss://")
            )
        ):
            raise ValueError("REDIS_URL must use redis or rediss")
        if (
            self.webhook_local_receiver or self.webhook_docker_receiver
        ) and self.app_env != "development":
            raise ValueError(
                "The local webhook receiver is only available in development."
            )
        if self.rabbitmq_url is not None:
            if not self.rabbitmq_url.get_secret_value().startswith(
                ("amqp://", "amqps://")
            ):
                raise ValueError("RABBITMQ_URL must use amqp or amqps")
            if self.webhook_signing_key is None or not (
                self.webhook_allowed_hosts
                or self.webhook_local_receiver
                or self.webhook_docker_receiver
            ):
                raise ValueError(
                    "Configure WEBHOOK_SIGNING_KEY and a webhook destination"
                )
            if self.webhook_signing_key in (
                self.jwt_secret,
                self.api_key_pepper,
            ) or self.webhook_signing_key.get_secret_value().startswith("REPLACE_"):
                raise ValueError("Use a distinct random webhook signing key")
            if (
                self.app_env == "production"
                and not self.rabbitmq_url.get_secret_value().startswith("amqps://")
            ):
                raise ValueError("Production RabbitMQ requires TLS")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
