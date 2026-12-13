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
        source = generated.read_text(encoding="utf-8")
        types, operations = source.split("export interface operations", maxsplit=1)
        header = source[:source.index("export ")]
        files = {
            target: header + 'import type { operations } from "./generatedOperations";\n'
            'export type { operations } from "./generatedOperations";\n\n' + types[len(header):],
            target.with_name("generatedOperations.ts"):
                header + 'import type { components } from "./generated";\n\n'
                + "export interface operations" + operations,
        }
        for path, content in files.items():
            if not verify:
                path.write_text(content, encoding="utf-8")
            elif not path.is_file() or path.read_bytes() != content.encode("utf-8"):
                raise RuntimeError("Frontend API types are stale. Run knowdom api-types.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    try:
        api_types(verify=parser.parse_args().verify)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
