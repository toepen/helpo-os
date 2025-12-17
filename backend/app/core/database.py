from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from google.cloud.sql.connector import Connector, IPTypes

from app.core.config import settings
from app.domain.models import Base

# Initialize Cloud SQL Connector
connector = Connector()


async def getconn():
    conn = await connector.connect_async(
        settings.INSTANCE_CONNECTION_NAME,
        "asyncpg",
        user=settings.DB_USER,
        db=settings.DB_NAME,
        enable_iam_auth=True,
        ip_types=IPTypes.PUBLIC,  # Use PRIVATE if using VPC Peering
    )
    return conn


# Create Async Engine
engine = create_async_engine(
    "postgresql+asyncpg://",
    creator=getconn,
    echo=(settings.ENV == "dev"),
)

AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        # In production, use Alembic for migrations!
        await conn.run_sync(Base.metadata.create_all)
