"""
Database Connection & Configuration for MySQL
Uses SQLAlchemy with mysql-connector-python driver
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool, QueuePool
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)

# Create database engine with connection pooling
# Using QueuePool for better connection management
# This reduces connection overhead significantly
pool_class = QueuePool
pool_config = {
    "pool_size": 20,          # Number of connections to keep open
    "max_overflow": 10,       # Additional connections if needed
    "pool_pre_ping": True,    # Test connections before using them
    "pool_recycle": 3600,     # Recycle connections every hour
    "echo_pool": False        # Don't log pool operations
}

_connect_args = {
    "charset": "utf8mb4",
    "autocommit": True,
}
if settings.MYSQL_AUTH_PLUGIN.strip():
    _connect_args["auth_plugin"] = settings.MYSQL_AUTH_PLUGIN.strip()

engine = create_engine(
    settings.DATABASE_URL,
    echo=False,  # DISABLE SQL LOGGING - this is slowing things down!
    poolclass=pool_class,
    **pool_config,
    connect_args=_connect_args,
)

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
    finally:
        db.close()


def test_database_connection():
    """Test if database connection is successful"""
    try:
        db = SessionLocal()
        # Simple query to test connection
        db.execute("SELECT 1")
        db.close()
        logger.info("✓ Database connection successful")
        return True
    except Exception as e:
        logger.error(f"✗ Database connection failed: {str(e)}")
        return False
