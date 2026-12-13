from app.migrations import migration_heads
from app.repositories.database import database_readiness, make_engine


class ReadinessProbe:
    def __init__(self, url: str) -> None:
        self.engine = make_engine(url, readiness_probe=True)
        self.heads = migration_heads()

    def status(self) -> str:
        return database_readiness(self.engine, self.heads).value

    def close(self) -> None:
        self.engine.dispose()
