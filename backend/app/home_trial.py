import asyncio
import errno
import fcntl
import ipaddress
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from sys import stdin
from types import FrameType

from app.api import create_app
from app.home_trial_db import (
    docker_env,
    local_docker_context,
    remove_database,
    start_database,
)
from app.home_trial_http import make_server
from app.home_trial_tls import PHONE_BUNDLE, SERVER_CA, issue_trial_identity
from app.migrations import migrate
from app.services.parent_auth import provision_local_parent
from app.worker import run_worker

_PRIVATE = [ipaddress.IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
_EMAIL = "trial-parent@example.test"
_SESSION_SECONDS = 2 * 60 * 60


def private_address(host: str) -> str:
    ip = ipaddress.IPv4Address(host)
    if not any(ip in network for network in _PRIVATE):
        raise ValueError("Set --host to the Mac's private home Wi-Fi IPv4 address (RFC 1918).")
    return str(ip)


def _run_path(run_id: str) -> Path:
    if re.fullmatch(r"knowdom-home-trial-[a-f0-9]{16}", run_id) is None:
        raise ValueError("Use the disposable run ID printed by home-trial start.")
    return Path(tempfile.gettempdir()).resolve() / run_id


@contextmanager
def _lock(directory: Path) -> Iterator[None]:
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        stat = os.fstat(fd)
        if stat.st_uid != os.getuid() or stat.st_mode & 0o777 != 0o700:
            raise ValueError("The trial folder is not owned by this user with private permissions.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("The trial is still running. Stop it with Ctrl+C in its terminal.") from error
        yield
    finally:
        os.close(fd)


def _assert_closed(address: tuple[str, int]) -> None:
    with socket.socket() as test:
        test.settimeout(1)
        if test.connect_ex(address) != errno.ECONNREFUSED:
            raise RuntimeError("Could not verify a trial port closed. Reconnect to the same Wi-Fi and retry cleanup.")


def _clean(directory: Path) -> None:
    context_file = directory / "docker-context"
    ports_file = directory / "listen-ports"
    for path in directory.iterdir():
        if path not in (context_file, ports_file):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    if context_file.exists():
        remove_database(directory.name, local_docker_context(context_file.read_text()))
        context_file.unlink()
    if ports_file.exists():
        for line in ports_file.read_text().splitlines():
            host, port = line.split()
            _assert_closed((host, int(port)))
    shutil.rmtree(directory)
    if directory.exists():
        raise RuntimeError("The private trial folder still exists.")
    print("Trial sockets closed; disposable database and Mac trial files removed.", flush=True)


def cleanup_trial(run_id: str) -> None:
    directory = _run_path(run_id)
    with _lock(directory):
        _clean(directory)


def _build(directory: Path) -> None:
    vite = Path("node_modules/vite/bin/vite.js")
    if not (Path("frontend") / vite).is_file():
        raise ValueError("Run from the repository root with the locked frontend dependencies installed.")
    print("Building the local parent and Android child apps.", flush=True)
    for build in ("parent", "kid"):
        subprocess.run(
            ["node", str(vite), "build", "--mode", f"home-trial-{build}",
             "--outDir", str(directory / build), "--logLevel", "error"],
            cwd="frontend", env=docker_env(), check=True, timeout=90,
        )


async def _serve(
    directory: Path, parent: socket.socket, kid: socket.socket, db_url: str,
    parent_password: str, bundle_password: str,
) -> None:
    parent_host, parent_port = parent.getsockname()
    kid_host, kid_port = kid.getsockname()
    servers = [
        make_server(create_app(), parent, directory / "parent", directory, kid=False),
        make_server(create_app(), kid, directory / "kid", directory, kid=True),
    ]
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    async with asyncio.TaskGroup() as tasks:
        listeners = [
            tasks.create_task(server.serve(sockets=[sock]))
            for server, sock in zip(servers, (parent, kid), strict=True)
        ]
        worker = tasks.create_task(run_worker(db_url, install_signal_handlers=False))
        stop_task = tasks.create_task(stop.wait())
        try:
            async with asyncio.timeout(10):
                while not all(server.started for server in servers) and not stop.is_set():
                    await asyncio.sleep(0.025)
            if not stop.is_set():
                print(
                    f"\nMac parent: http://{parent_host}:{parent_port}/"
                    f"\nSynthetic sign-in: {_EMAIL} / {parent_password}"
                    f"\nAndroid child: https://{kid_host}:{kid_port}/kid"
                    f"\nTransfer only these two files to the designated phone:\n{directory / SERVER_CA}"
                    f"\n{directory / PHONE_BUNDLE}\nPhone bundle password: {bundle_password}"
                    "\nKeep this terminal open. Ctrl+C stops sharing and wipes the Mac trial."
                    "\nSharing also ends automatically after two hours.",
                    flush=True,
                )
                done, _ = await asyncio.wait(
                    [*listeners, worker, stop_task], timeout=_SESSION_SECONDS,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if done - {stop_task}:
                    raise RuntimeError("A trial service stopped unexpectedly.")
        finally:
            for server in servers:
                server.should_exit = True
            stop_task.cancel()
            worker.cancel()


def _interrupt(_signum: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def start_trial(host: str) -> None:
    host = private_address(host)
    if not stdin.isatty():
        raise ValueError("Start a trial in an interactive terminal; do not capture its credentials.")
    context = local_docker_context()
    environment = docker_env()
    os.environ.clear()
    os.environ.update(environment)
    os.umask(0o077)
    directory = _run_path(f"knowdom-home-trial-{secrets.token_hex(8)}")
    directory.mkdir(mode=0o700)
    signal.signal(signal.SIGTERM, _interrupt)
    with _lock(directory):
        try:
            print(
                f"Recovery after exit if needed: uv run --locked knowdom home-trial cleanup {directory.name}",
                flush=True,
            )
            with socket.socket() as parent, socket.socket() as kid:
                parent.bind(("127.0.0.1", 0))
                kid.bind((host, 0))
                _build(directory)
                bundle_password = issue_trial_identity(directory, host)
                (directory / "docker-context").write_text(context)
                db_url, db_port = start_database(directory.name, context)
                (directory / "listen-ports").write_text("".join(
                    f"{address} {port}\n" for address, port in (
                        parent.getsockname(), kid.getsockname(), ("127.0.0.1", db_port),
                    )
                ))
                migrate(db_url, "upgrade")
                parent_password = secrets.token_urlsafe(24)
                provision_local_parent(db_url, _EMAIL, parent_password)
                os.environ.update({
                    "KNOWDOM_DATABASE_URL": db_url,
                    "KNOWDOM_PARENT_AUTH_KEY": secrets.token_hex(32),
                    "KNOWDOM_SYNTHETIC_ONBOARDING": "1",
                    "KNOWDOM_VISION_PROVIDER": "fake",
                    "KNOWDOM_SUMMARY_PROVIDER": "templates",
                })
                try:
                    asyncio.run(_serve(directory, parent, kid, db_url, parent_password, bundle_password))
                except Exception:
                    raise RuntimeError("Trial server or worker failed; sharing stopped.") from None
        except KeyboardInterrupt:
            print("\nStopping the trial.", flush=True)
        finally:
            _clean(directory)
