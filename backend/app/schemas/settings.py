"""Request and response models for Settings (database, AI model, file storage) and setup state."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

DatabaseKind = Literal["postgresql", "mysql", "sqlite", "mssql", "oracle", "url"]
Provider = Literal["gemini", "anthropic", "openai", "openrouter", "openai_compatible", "ollama", "other"]
StorageType = Literal["local", "cloud"]

SERVER_DATABASE_KINDS = ("postgresql", "mysql", "mssql", "oracle")
# Cloud storage provider of each URL scheme; an s3:// URL with an endpoint is S3-compatible.
STORAGE_SCHEMES = {"gs": "gcs", "s3": "s3", "az": "azure"}
# Non-secret fields each cloud provider needs besides its URL.
STORAGE_FIELDS: dict[str, tuple[str, ...]] = {
    "gcs": (),
    "s3": ("region", "access_key_id"),
    "s3_compatible": ("region", "access_key_id", "endpoint"),
    "azure": ("account",),
}
# Secret fields of each cloud provider.
STORAGE_SECRETS: dict[str, tuple[str, ...]] = {
    "gcs": ("service_account_json",),
    "s3": ("secret_access_key",),
    "s3_compatible": ("secret_access_key",),
    "azure": ("account_key",),
}


def storage_provider(url: str | None, endpoint: str | None = None) -> str | None:
    """gcs, s3, s3_compatible or azure, by the URL's scheme; None when it isn't gs://, s3:// or az://."""
    scheme, sep, _ = (url or "").partition("://")
    provider = STORAGE_SCHEMES.get(scheme) if sep else None
    return "s3_compatible" if provider == "s3" and endpoint else provider


def _check_http_url(value: str | None) -> str | None:
    """Reject anything but an http(s):// URL."""
    if value and not value.startswith(("http://", "https://")):
        raise ValueError("must be an http(s):// URL")
    return value


class DatabaseSettingsIn(BaseModel):
    """A database, by kind: server fields, a SQLite file name, or any SQLAlchemy async URL."""
    kind: DatabaseKind
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str | None = Field(default=None, max_length=255)
    username: str | None = Field(default=None, max_length=255)
    password: str | None = None  # empty keeps the saved one when nothing else changed
    name: str | None = None  # SQLite: a file name in the data folder, checked by the endpoint
    url: str | None = None

    @model_validator(mode="after")
    def _required_fields(self) -> "DatabaseSettingsIn":
        """The fields the kind needs."""
        if self.kind in SERVER_DATABASE_KINDS:
            missing = [f for f in ("host", "database", "username") if not getattr(self, f)]
            if missing:
                raise ValueError(f"{', '.join(missing)} required for {self.kind}")
        elif self.kind != "sqlite" and not self.url:
            raise ValueError("url required")
        return self


class ModelSettingsIn(BaseModel):
    """An AI model: a provider and the model's name, with its API key and server address."""
    provider: Provider
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = None  # empty keeps the saved one
    api_base: str | None = None

    @field_validator("api_base")
    @classmethod
    def _http_api_base(cls, value: str | None) -> str | None:
        """api_base must be an http(s) URL."""
        return _check_http_url(value)

    @model_validator(mode="after")
    def _provider_fields(self) -> "ModelSettingsIn":
        """The fields the provider needs."""
        if self.provider == "other" and "/" not in self.model:
            raise ValueError("model must be provider/model for Other (LiteLLM)")
        if self.provider in ("openai_compatible", "ollama") and not self.api_base:
            raise ValueError(f"api_base required for {self.provider}")
        return self


class StorageSettingsIn(BaseModel):
    """File storage: the local folder, or a cloud URL (gs://, s3://, az://; checked by the endpoint) and its keys."""
    type: StorageType
    url: str | None = Field(default=None, max_length=1024)
    service_account_json: str | None = None
    region: str | None = Field(default=None, max_length=64)
    access_key_id: str | None = Field(default=None, max_length=255)
    secret_access_key: str | None = None
    endpoint: str | None = None
    account: str | None = Field(default=None, max_length=255)
    account_key: str | None = None

    @field_validator("endpoint")
    @classmethod
    def _http_endpoint(cls, value: str | None) -> str | None:
        """endpoint must be an http(s) URL."""
        return _check_http_url(value)

    @property
    def provider(self) -> str | None:
        """The cloud provider the URL names; None for local storage or a URL that isn't a cloud URL."""
        return storage_provider(self.url, self.endpoint) if self.type == "cloud" else None

    @model_validator(mode="after")
    def _provider_fields(self) -> "StorageSettingsIn":
        """The fields the URL's provider needs."""
        if self.provider is not None:
            missing = [f for f in STORAGE_FIELDS[self.provider] if not getattr(self, f)]
            if missing:
                raise ValueError(f"{', '.join(missing)} required for {self.provider}")
        return self


class ConnectionTestOut(BaseModel):
    """Result of Test connection; error is a short user message."""
    ok: bool
    error: str | None = None
    warnings: list[str] | None = None


class SetupOut(BaseModel):
    state: Literal["database_required", "database_unreachable", "ready"]
    detail: str | None = None


class DatabaseSavedOut(BaseModel):
    state: Literal["ready"]


class SettingsOut(BaseModel):
    """Each section's fields depend on its state."""
    model: dict[str, Any]
    storage: dict[str, Any]
    database: dict[str, Any]


def secret_out(value: str | None, show_last4: bool = True) -> dict[str, Any]:
    """How a secret is shown: whether it is set, and its last 4 characters for keys."""
    return {"set": bool(value), "last4": value[-4:] if value and show_last4 else None}

