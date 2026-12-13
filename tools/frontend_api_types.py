import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from app.api import create_app


def api_types(*, verify: bool) -> None:
    target = Path("frontend/src/api/generated.ts")
    with TemporaryDirectory(prefix="knowdom-openapi-") as directory:
        schema = Path(directory) / "openapi.json"
        generated = Path(directory) / target.name
        schema.write_text(json.dumps(create_app().openapi()), encoding="utf-8")
        subprocess.run(
            [
                "npm", "--prefix", "frontend", "run", "generate:api", "--",
                str(schema), "-o", str(generated),
            ],
            check=True,
        )
        if verify:
            if not target.is_file() or target.read_bytes() != generated.read_bytes():
                raise RuntimeError("Frontend API types are stale. Run knowdom api-types.")
        else:
            target.write_bytes(generated.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    try:
        api_types(verify=parser.parse_args().verify)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
