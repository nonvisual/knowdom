import os
import subprocess
from contextlib import ExitStack
from time import sleep


def _stop(child: subprocess.Popen[bytes]) -> None:
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def serve_roles() -> None:
    roles = (("TEACHER", 11435), ("GENERATOR", 11436), ("REVIEWER", 11437))
    try:
        with ExitStack() as stack:
            children: dict[str, subprocess.Popen[bytes]] = {}
            for role, default in roles:
                try:
                    port = int(os.environ.get(f"KNOWDOM_{role}_PORT", default))
                    if not 1024 <= port <= 65535:
                        raise ValueError
                except ValueError:
                    raise ValueError(f"{role} requires a loopback port between 1024 and 65535.") from None
                env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NO_CLOUD="1", OLLAMA_KEEP_ALIVE="0",
                           OLLAMA_DEBUG="0")
                name = role.lower()
                print(f"{name} Ollama on {env['OLLAMA_HOST']}", flush=True)
                try:
                    child = subprocess.Popen(["ollama", "serve"], env=env)
                except OSError as error:
                    raise RuntimeError(f"Could not launch the {name} Ollama instance: {error}") from None
                stack.callback(_stop, child)
                children[name] = child
            while True:
                for name, child in children.items():
                    if (status := child.poll()) is not None:
                        raise RuntimeError(f"The {name} Ollama instance exited (status {status}); check the console.")
                sleep(0.1)
    except KeyboardInterrupt:
        pass
