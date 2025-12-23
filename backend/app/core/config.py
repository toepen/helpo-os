from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App Config
    ENV: str = "dev"
    PROJECT_NAME: str = "Helpo Gastro"
    FIREBASE_CREDENTIALS_PATH: str | None = None  # optional path for service account

    # GCP Config
    GCP_PROJECT: str
    GCP_REGION: str = "europe-west3"  # Frankfurt
    CLOUD_TASKS_QUEUE: str = "whatsapp-queue"
    WORKER_SERVICE_URL: str  # The internal URL of your Cloud Run Worker service
    TASK_SA_EMAIL: str  # Service Account for OIDC Auth
    WHATSAPP_PHONE_ID: str  # Phone ID used for outbound notifications
    GCS_BUCKET_NAME: str  # Bucket for menu item images
    GOOGLE_MAPS_API_KEY: str  # Geocoding
    REDIS_HOST: str = "localhost"  # In prod: Memorystore IP
    REDIS_PORT: int = 6379
    DATABASE_URL: str | None = None  # Optional override for Alembic/migrations
    INVOICE_BUCKET_NAME: str | None = None  # Optional override for invoices (falls back to GCS_BUCKET_NAME)
    STRIPE_SECRET_KEY: str | None = None  # Optional for online payments
    STRIPE_WEBHOOK_SECRET: str | None = None  # For verifying Stripe webhooks
    SHOP_BASE_URL: str | None = None  # Base URL for web shop deep links
    SERVICE_FEE_CENTS: int = 99

    # Database (Cloud SQL)
    DB_USER: str
    DB_NAME: str = "helpo-gastro"
    DB_PASSWORD: str | None = None
    INSTANCE_CONNECTION_NAME: str  # e.g., project:region:instance

    # WhatsApp / Meta
    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_API_TOKEN: str

    # AI
    OPENAI_API_KEY: str

    # Voice AI (ElevenLabs)
    ELEVENLABS_API_KEY: str | None = None
    ELEVENLABS_API_BASE_URL: str = "https://api.elevenlabs.io"
    ELEVENLABS_WEBHOOK_TOKEN: str | None = None
    PUBLIC_API_BASE_URL: str | None = None

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
