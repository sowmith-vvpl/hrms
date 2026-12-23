"""
Database Connection & Configuration for PostgreSQL
Uses SQLAlchemy with psycopg driver
"""

import logging
import time
from sqlalchemy import create_engine, event, exc, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool
from sqlalchemy.engine import Engine

from app.core.config import settings

logger = logging.getLogger(__name__)

# Normalize DATABASE_URL for Vercel/serverless
database_url = settings.DATABASE_URL

# Convert postgres:// to postgresql+psycopg://
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    # Add psycopg driver if using plain postgresql://
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

# Note: sslmode is handled via Supabase connection string itself, don't append

logger.info("[Database] Connecting with psycopg driver")

# Use NullPool for serverless (Vercel) to avoid connection pooling issues
# NullPool doesn't keep persistent connections
pool_config = {
    "poolclass": NullPool,
}

try:
    logger.info("[Database] Creating engine with NullPool for serverless")
    
    engine = create_engine(
        database_url,
        echo=False,
        **pool_config,
    )
    
    # Test connection on startup (non-blocking)
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            logger.info("✓ Database connection successful")
    except exc.SQLAlchemyError as e:
        logger.warning(f"⚠ Database connection test failed (retrying later): {e}")
        # Don't raise - let first request handle retry
        
except Exception as e:
    logger.error(f"✗ Failed to create database engine: {e}", exc_info=True)
    raise

# Session factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base class for all models
Base = declarative_base()

# Database models will inherit from Base
# Example: class User(Base): ...


def get_db() -> Session:
    """
    Dependency for getting database session in FastAPI routes
    Ensures connection is closed after request completes
    
    Usage:
        @app.get("/items")
        def get_items(db: Session = Depends(get_db)):
            return db.query(Item).all()
    """
    db = SessionLocal()
    try:
        yield db
    except exc.SQLAlchemyError as e:
        logger.error(f"Database session error: {e}")
        db.rollback()
        raise
    finally:
        db.close()


def test_database_connection(max_retries=3, retry_delay=1):
    """
    Test if database connection is successful.
    Retries on failure since Vercel/serverless may have slow DB startup.
    
    Args:
        max_retries: Number of times to retry
        retry_delay: Seconds to wait between retries
    
    Returns:
        True if connected, False if failed
    """
    from sqlalchemy.text import text
    
    for attempt in range(max_retries):
        try:
            with engine.connect() as conn:
                # Simple query to test connection
                conn.execute(text("SELECT 1"))
            logger.info("✓ Database connection successful")
            return True
        except exc.SQLAlchemyError as e:
            if attempt < max_retries - 1:
                logger.warning(f"Database connection attempt {attempt + 1} failed, retrying in {retry_delay}s: {e}")
                time.sleep(retry_delay)
            else:
                logger.error(f"✗ Database connection failed after {max_retries} attempts: {e}")
                return False
    
    return False
