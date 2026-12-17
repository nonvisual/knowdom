from subprocess import DEVNULL, PIPE, SubprocessError, run

from app.services.llm.provider import ProviderUnavailable


def local_instances(
    ports: tuple[int, ...], timeout: float, *, allow_missing: tuple[int, ...] = (),
) -> tuple[int, ...]:
    try:
        inventory = run(
            ["lsof", "-nP", "+c", "0", "-iTCP", "-sTCP:LISTEN", "-Fpcn"],
            check=True, stdout=PIPE, stderr=DEVNULL, timeout=timeout, text=True,
        ).stdout
    except (OSError, SubprocessError):
        raise ProviderUnavailable("Cannot verify direct local Ollama listeners.") from None
    return distinct_listeners(inventory, ports, allow_missing=allow_missing)


def distinct_listeners(
    inventory: str, ports: tuple[int, ...], *, allow_missing: tuple[int, ...] = (),
) -> tuple[int, ...]:
    if len(set(ports)) != len(ports):
        raise ProviderUnavailable("Ollama roles do not have independent local listeners.")
    listeners: dict[str, set[tuple[int, str]]] = {}
    pid = 0
    command = ""
    for row in inventory.splitlines():
        if row.startswith("p"):
            pid = int(row[1:]) if row[1:].isdigit() else 0
            command = ""
        elif row.startswith("c"):
            command = row[1:]
        elif row.startswith("n"):
            listeners.setdefault(row[1:], set()).add((pid, command))
    result: list[int] = []
    for port in ports:
        owners = listeners.get(f"127.0.0.1:{port}", set())
        if not owners and port in allow_missing and not any(endpoint.endswith(f":{port}") for endpoint in listeners):
            continue
        if len(owners) != 1 or f"*:{port}" in listeners:
            raise ProviderUnavailable("Cannot verify direct local Ollama listeners.")
        pid, command = next(iter(owners))
        if not pid or command != "ollama" or pid in result:
            raise ProviderUnavailable("Ollama roles do not have independent local listeners.")
        result.append(pid)
    return tuple(result)
