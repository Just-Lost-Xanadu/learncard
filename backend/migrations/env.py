from alembic import context
from app import models
from app.db import engine


def run(connection):
    context.configure(connection=connection, target_metadata=models.Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is None:
    with engine.begin() as conn:
        run(conn)
else:
    run(connection)
