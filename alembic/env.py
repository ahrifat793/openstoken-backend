import logging

from sqlalchemy import Connection

from alembic import context
from app.core.database import engine
from app.models import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# The tests pass in a connection to their own database.
test_connection = context.config.attributes.get("connection")
if test_connection is not None:
    run_migrations(test_connection)
else:
    logging.basicConfig(format="%(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)
    with engine.connect() as connection:
        run_migrations(connection)
