import os
import subprocess
from contextlib import ExitStack


def serve_roles() -> None:
    roles = (("TEACHER", 11435), ("GENERATOR", 11436), ("REVIEWER", 11437))
    with ExitStack() as stack:
        children = []
        for role, default in roles:
            port = int(os.environ.get(f"KNOWDOM_{role}_PORT", default))
            if not 1024 <= port <= 65535:
                raise ValueError(f"{role} requires a loopback port between 1024 and 65535.")
            env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_NO_CLOUD="1", OLLAMA_KEEP_ALIVE="0",
                       OLLAMA_DEBUG="0")
            print(f"{role.lower()} Ollama on {env['OLLAMA_HOST']}", flush=True)
            child = stack.enter_context(subprocess.Popen(["ollama", "serve"], env=env))
            stack.callback(child.terminate)
            children.append(child)
        try:
            status = children[0].wait()
            if status:
                raise RuntimeError("The teacher Ollama instance exited; check the console.")
        except KeyboardInterrupt:
            pass
