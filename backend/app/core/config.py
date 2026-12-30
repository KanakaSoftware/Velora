from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "Velora API"
    VERSION: str = "1.0.0"
    CORS_ORIGINS: str = "http://localhost:5173"
    APP_ENV: str = "development"

    # Google ADK / Gemini
    GOOGLE_API_KEY: str = ""

    # Model used by every agent: gemini-…, any LiteLLM provider/model, or a name ADK's registry knows.
    DEFAULT_MODEL: str | None = None
    # Cap on a repository bundle sent to the model; unset = sized from the model's context
    REPO_MAX_TOTAL_CHARS: int | None = None
    # Longest wait for one answer from a LiteLLM model; raise it for a slow local model
    MODEL_TIMEOUT_SECONDS: int = Field(default=600, gt=0)

    # Database (any SQLAlchemy async URL), shared by our models and ADK sessions; unset = saved in Settings
    DATABASE_URL: str | None = None
    # Separate database for the test suite; database tests are skipped when unset
    TEST_DATABASE_URL: str | None = None

    # Login: single (one account from the two values below) or oauth (an OpenID Connect provider)
    AUTH_PROVIDER: str = "single"
    SINGLE_USER_EMAIL: str = ""
    SINGLE_USER_PASSWORD: str = ""
    OAUTH_CLIENT_ID: str = ""
    OAUTH_CLIENT_SECRET: str = ""
    OAUTH_DISCOVERY_URL: str = ""
    OAUTH_PROVIDER_NAME: str | None = None
    OAUTH_REDIRECT_URI: str | None = None

    # Where files are stored: gs://bucket, s3://bucket or az://container (cloud only); unset = ./data
    STORAGE_URL: str | None = None

    # Encrypts secrets saved in Settings; unset = a key generated into the config file
    SECRET_KEY: str | None = None
    # Local file holding the database saved in Settings and the generated app key
    CONFIG_PATH: str = "instance/config.json"


settings = Settings()
