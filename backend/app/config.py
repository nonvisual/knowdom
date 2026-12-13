import os


def database_url() -> str:
    port = os.environ.get("KNOWDOM_POSTGRES_PORT", "55432")
    return os.environ.get(
        "KNOWDOM_DATABASE_URL",
        f"postgresql://knowdom:knowdom@127.0.0.1:{port}/knowdom",
    )
