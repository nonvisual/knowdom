from alembic import context
from sqlalchemy import Connection

connection = context.config.attributes.get("connection")
if not isinstance(connection, Connection):
    raise RuntimeError("Run migrations through knowdom migrate.")

context.configure(connection=connection, version_table_schema="public")
with context.begin_transaction():
    context.run_migrations()
