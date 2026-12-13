from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.repositories.database import lock_migrations, make_engine


def migration_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent))
    return config


def migration_heads() -> set[str]:
    return set(ScriptDirectory.from_config(migration_config()).get_heads())


def migrate(url: str, action: str) -> None:
    config = migration_config()
    engine = make_engine(url)
    try:
        with engine.begin() as connection:
            lock_migrations(connection)
            config.attributes["connection"] = connection
            if action == "upgrade":
                command.upgrade(config, "head")
            else:
                command.downgrade(config, "base")
    finally:
        engine.dispose()
