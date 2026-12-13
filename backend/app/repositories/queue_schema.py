from procrastinate.schema import SchemaManager
from sqlalchemy import Connection
from sqlalchemy.schema import CreateSchema, DropSchema

from app.repositories.database import QUEUE_SCHEMA


def install_queue_schema(connection: Connection, schema: str) -> None:
    connection.execute(CreateSchema(QUEUE_SCHEMA))
    connection.exec_driver_sql(f"SET LOCAL search_path TO {QUEUE_SCHEMA}")
    connection.exec_driver_sql(schema, execution_options={"no_parameters": True})


def drop_queue_schema(connection: Connection) -> None:
    connection.execute(DropSchema(QUEUE_SCHEMA, cascade=True))


def vendor_queue_schema() -> str:
    return SchemaManager.get_schema()
