import re
import socket
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from starlette.responses import FileResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.home_trial_tls import PHONE_CA, SERVER_CERT, SERVER_KEY

_UUID = rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
_MISSION = rb"/api/v1/kid/missions/" + _UUID
_CHILD_OPS = {
    "GET": re.compile(rb"/api/v1/kid/(?:session|practice|treasury)|" + _MISSION + rb"/progress"),
    "POST": re.compile(
        rb"/api/v1/kid/(?:tablet|unlock|lock|missions)|"
        + _MISSION + rb"/exercises/" + _UUID + rb"/attempts|"
        + _MISSION + rb"/attempts/" + _UUID + rb"/dispute"
    ),
}
_ASSET = re.compile(r"[A-Za-z0-9_.-]+\.(?:js|css|woff2|svg|png|webp)")
_STATIC_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def trial_http(api: ASGIApp, *, host: str, build: Path, kid: bool) -> ASGIApp:
    assets = {
        f"/assets/{path.name}".encode("ascii"): path for path in (build / "assets").iterdir()
        if _ASSET.fullmatch(path.name) and path.is_file() and not path.is_symlink()
    }
    if not assets or not (build / "index.html").is_file():
        raise ValueError("Missing trial frontend build.")
    assets[b"/kid" if kid else b"/"] = build / "index.html"
    origin = f"{'https' if kid else 'http'}://{host}".encode("ascii")
    expected_host = host.encode("ascii")

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await api(scope, receive, send)
            return
        if scope["type"] != "http":
            return
        headers = scope["headers"]
        method, raw = scope["method"], scope["raw_path"]
        if not (
            [value for name, value in headers if name == b"host"] == [expected_host]
            and all(value == origin for name, value in headers if name == b"origin")
            and (not kid or all(name != b"authorization" for name, _ in headers))
        ):
            response = Response(status_code=403, headers=_STATIC_HEADERS)
        elif method == "GET" and raw in assets:
            response = FileResponse(assets[raw], headers=_STATIC_HEADERS)
        elif (kid and (operation := _CHILD_OPS.get(method)) and operation.fullmatch(raw)
              and not scope["query_string"]) or (not kid and raw.startswith(b"/api/v1/")):
            await api(scope, receive, send)
            return
        else:
            response = Response(status_code=404, headers=_STATIC_HEADERS)
        await response(scope, receive, send)

    return app


class TrialServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


def make_server(
    api: ASGIApp, listener: socket.socket, build: Path, directory: Path, *, kid: bool,
) -> TrialServer:
    address, port = listener.getsockname()
    return TrialServer(uvicorn.Config(
        trial_http(api, host=f"{address}:{port}", build=build, kid=kid),
        host=address, port=port, http="h11", ws="none", proxy_headers=False, access_log=False,
        lifespan="on", log_level="critical", timeout_graceful_shutdown=5, limit_concurrency=32,
        ssl_certfile=str(directory / SERVER_CERT) if kid else None,
        ssl_keyfile=str(directory / SERVER_KEY) if kid else None,
        ssl_ca_certs=str(directory / PHONE_CA) if kid else None,
        ssl_cert_reqs=ssl.CERT_REQUIRED if kid else ssl.CERT_NONE,
    ))
