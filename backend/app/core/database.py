from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Cloud SQL connector optional for local dev
try:
    from google.cloud.sql.connector import Connector, IPTypes  # type: ignore
except ImportError:  # pragma: no cover
    Connector = None  # type: ignore
    IPTypes = None  # type: ignore

from app.core.config import settings
from app.domain.models import Base

connector = None


def _get_connector():
    if not Connector:
        return None
    global connector
    if connector is None:
        connector = Connector()
    return connector


async def getconn():
    connector_instance = _get_connector()
    if not connector_instance or not IPTypes:
        raise RuntimeError("Cloud SQL Connector not available. Set DATABASE_URL for local dev.")
    conn = await connector_instance.connect_async(
        settings.INSTANCE_CONNECTION_NAME,
        "asyncpg",
        user=settings.DB_USER,
        db=settings.DB_NAME,
        enable_iam_auth=True,
        ip_types=IPTypes.PUBLIC,  # Use PRIVATE if using VPC Peering
    )
    return conn


# Create Async Engine (local DATABASE_URL overrides Cloud SQL)
if settings.DATABASE_URL:
    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=(settings.ENV == "dev"),
    )
elif Connector:
    engine = create_async_engine(
        "postgresql+asyncpg://",
        creator=getconn,
        echo=(settings.ENV == "dev"),
    )
else:
    raise RuntimeError("No DATABASE_URL set and Cloud SQL connector not installed; cannot create engine.")

AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    """
    Dev-only helper. Production MUST use Alembic migrations.
    """
    if settings.ENV != "dev":
        raise RuntimeError("init_db is for local dev only. Run Alembic migrations in prod.")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
