import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from app.api import create_app


def split_members(body: str, boundary: str) -> list[str]:
    groups = [""]
    for member in re.split(boundary, body):
        if groups[-1] and (groups[-1] + member).count("\n") > 480:
            groups.append("")
        groups[-1] += member
    return groups


def interface_files(target: Path, header: str, name: str, body: str, dependency: str) -> dict[Path, str]:
    groups = split_members(
        body.removeprefix(" {\n").removesuffix("}\n"), r'(?m)(?=^    (?:\w+|"[^"]+"): \{)',
    )

    files = {}
    base = f"generated{name.title()}"
    for index, group in enumerate(groups, start=1):
        basename = base if index == 1 else f"{base}{index}"
        next_import = ""
        extends = ""
        if index < len(groups):
            next_import = f'import type {{ {name} as More }} from "./{base}{index + 1}";\n'
            extends = " extends More"
        path = target if index == 1 and name == "paths" else target.with_name(f"{basename}.ts")
        source = "./generatedOperations" if name == "paths" else "./generated"
        files[path] = (
            header + f'import type {{ {dependency} }} from "{source}";\n' + next_import
            + f"\nexport interface {name}{extends} {{\n{group}}}\n"
        )
    return files


def component_files(target: Path, header: str, components: str) -> dict[Path, str]:
    body, tail = components.removeprefix(" {\n    schemas: {\n").split("\n    };\n", maxsplit=1)
    groups = split_members(body + "\n", r"(?m)(?=^        /\*\*)")
    imports = []
    schemas = []
    files = {}
    for index, group in enumerate(groups, start=1):
        basename = f"generatedSchemas{index}"
        name = f"Schemas{index}"
        imports.append(f'import type {{ {name} }} from "./{basename}";\n')
        schemas.append(name)
        reference = 'import type { components } from "./generatedComponents";\n' if 'components[' in group else ""
        files[target.with_name(f"{basename}.ts")] = (
            header + reference + f"export interface {name} {{\n{group}}}\n"
        )
    files[target.with_name("generatedComponents.ts")] = (
        header + "".join(imports) + "\nexport interface components {\n"
        + f"    schemas: {' & '.join(schemas)};\n" + tail
    )
    return files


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
        paths, components = types[len(header):].split("export interface components", maxsplit=1)
        paths, webhooks = paths.removeprefix("export interface paths").split("export type webhooks", maxsplit=1)
        components, definitions = components.split("export type $defs", maxsplit=1)
        files = {
            **component_files(target, header, components),
            **interface_files(target, header, "operations", operations, "components"),
            **interface_files(target, header, "paths", paths, "operations"),
        }
        files[target] += (
            'export type { components } from "./generatedComponents";\n'
            'export type { operations } from "./generatedOperations";\n'
            + "export type webhooks" + webhooks + "export type $defs" + definitions
        )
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
