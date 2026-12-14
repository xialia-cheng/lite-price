from alembic import context
from app.core.db import engine
from app.core.schema import metadata

with engine.connect() as db:
    context.configure(connection=db, target_metadata=metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
