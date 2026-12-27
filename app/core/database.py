from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

# pool_pre_ping replaces connections that died, for example after a database restart
# hide_parameters keeps emails and password hashes out of the log when a query fails
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
    # Up to 40 connections. PostgreSQL itself allows 100.
    pool_size=20,
    max_overflow=20,
)

SessionLocal = sessionmaker(bind=engine)
