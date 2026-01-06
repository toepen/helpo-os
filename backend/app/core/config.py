from pathlib import Path

from pydantic_settings import BaseSettings

ENV_FILE_PATH = Path(__file__).resolve().parents[2] / ".env.local"


class Settings(BaseSettings):
    # App Config
    ENV: str = "dev"
    PROJECT_NAME: str = "Helpo Gastro"
    FIREBASE_CREDENTIALS_PATH: str | None = None  # optional path for service account

    # GCP Config
    GCP_PROJECT: str
    GCP_REGION: str = "europe-west3"  # Frankfurt
    CLOUD_TASKS_QUEUE: str = "whatsapp-queue"
    WORKER_SERVICE_URL: str  # The internal URL of Cloud Run Worker service
    TASK_SA_EMAIL: str  # Service Account for OIDC Auth
    WHATSAPP_PHONE_ID: str  # Phone ID used for outbound notifications
    GCS_BUCKET_NAME: str  # Bucket for menu item images
    GCS_BUCKET_NAME_EU: str | None = None
    GCS_BUCKET_NAME_ID: str | None = None
    GOOGLE_MAPS_API_KEY: str  # Geocoding
    REDIS_HOST: str = "localhost"  # In prod: Memorystore IP
    REDIS_PORT: int = 6379
    DATABASE_URL: str | None = None  # Optional override for Alembic/migrations
    INVOICE_BUCKET_NAME: str | None = None  # Optional override for invoices (falls back to GCS_BUCKET_NAME)
    STRIPE_SECRET_KEY: str | None = None  # Optional for online payments
    STRIPE_WEBHOOK_SECRET: str | None = None  # For verifying Stripe webhooks
    SHOP_BASE_URL: str | None = None  # Base URL for web shop deep links
    SERVICE_FEE_CENTS: int = 99
    STORAGE_DRIVER: str = "gcs"  # gcs | local
    MEDIA_ROOT: str = "./storage/media"
    MEDIA_BASE_URL: str = "/media"
    FLOW_KEYS_DIR: str = "./storage/flow_keys"

    # Database (Cloud SQL)
    DB_USER: str
    DB_NAME: str = "helpo-gastro"
    DB_PASSWORD: str | None = None
    INSTANCE_CONNECTION_NAME: str  # e.g., project:region:instance

    # WhatsApp / Meta
    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_API_TOKEN: str
    WHATSAPP_API_VERSION: str = "v17.0"
    WHATSAPP_APP_SECRET: str | None = None
    WHATSAPP_VERIFY_SIGNATURE: bool = True
    WHATSAPP_WEBHOOK_LOCAL_PROCESS: bool = False

    # AI
    OPENAI_API_KEY: str
    GEMINI_API_KEY: str | None = None
    FIRECRAWL_API_KEY: str | None = None
    LLM_PROVIDER: str = "openai"  # openai | gemini
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_VISION_MODEL: str = "gpt-4o"
    LLM_TOOL_MODEL: str = "gpt-4o-mini"
    EMBEDDINGS_PROVIDER: str = "openai"  # openai | gemini
    EMBEDDINGS_MODEL: str = "text-embedding-3-small"
    STREAM_TOKEN_SECRET: str | None = None

    # Voice AI (ElevenLabs)
    ELEVENLABS_API_KEY: str | None = None
    ELEVENLABS_API_BASE_URL: str = "https://api.elevenlabs.io"
    ELEVENLABS_WEBHOOK_TOKEN: str | None = None
    PUBLIC_API_BASE_URL: str | None = None
    PUBLIC_PRIVACY_URL: str | None = None
    KNOWLEDGE_WARMUP_ENABLED: bool = False
    KNOWLEDGE_WARMUP_LIMIT: int = 50

    class Config:
        env_file = str(ENV_FILE_PATH)
        extra = "ignore"


settings = Settings()
