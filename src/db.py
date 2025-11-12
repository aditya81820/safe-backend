from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import DeclarativeMeta
from dotenv import load_dotenv
import os
from src.env import settings

load_dotenv()
# Get the DATABASE_URL from environment variables
DATABASE_URL = settings.DATABASE_URL

# Create the async database engine
engine = create_async_engine(
    DATABASE_URL, 
    echo=True, 
    future=True,
    # Connection pool settings optimized for Lambda
    pool_size=5,  # Smaller pool size for Lambda
    max_overflow=10,  # Allow some overflow connections
    pool_pre_ping=True,  # Validate connections before use
    pool_recycle=300,  # Recycle connections every 5 minutes
    pool_timeout=30,  # Timeout for getting connection from pool
)

# Create the session factory
async_session = sessionmaker(
    bind=engine,  # Use bind for the engine
    expire_on_commit=False,  # Do not expire objects on commit
    class_=AsyncSession  # Use AsyncSession for async database interactions
)


# Dependency for FastAPI routes
async def get_db():
    async with async_session() as session:
        yield session


# Initialize the database
async def init_db(Base: DeclarativeMeta):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)  # Create all tables
