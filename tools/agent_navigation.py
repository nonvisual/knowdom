"""Opt-in RTK OSS Git summaries for the Knowdom navigation skill."""

import argparse
import hashlib
import io
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.4.0"
RTK = Path.home() / ".local" / "share" / "knowdom" / f"rtk-{VERSION}" / "rtk"
RELEASES = {
    ("Darwin", "arm64"): ("aarch64-apple-darwin", "a8914701b8b7406924b48f2427e819c79fc6e0a56c7f4ef871301cf4fe1b56cc"),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin", "30c5fb9f9a72008fc0b66788035157cce4d8ff27e8d48bc52ce135fdcc5a615e"),
    ("Linux", "aarch64"): ("aarch64-unknown-linux-musl", "0e36be83aaffe3e7d035547b5c7bd496c27c9b1d0956353ed47fcae39f9f3f08"),
    ("Linux", "x86_64"): ("x86_64-unknown-linux-musl", "73a40ba6c7a1c4d2dc92f59976dfb043203e52d714d20efc906297a254a7a838"),
}
SUMMARIES = {
    "status": (["status"], ["status", "--short", "--branch"]),
    "log": (["log", "-10"], ["log", "--oneline", "-10"]),
    "diff": (["diff"], ["diff", "--stat"]),
}


def install(data: bytes, digest: str, target: Path) -> None:
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("RTK archive checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        member = archive.getmember("rtk")
        if not member.isfile() or member.size > 128 * 1024 * 1024:
            raise ValueError("Invalid RTK executable")
        source = archive.extractfile(member)
        if source is None:
            raise ValueError("Missing RTK executable")
        target.parent.mkdir(parents=True, exist_ok=True)
        with source, tempfile.TemporaryDirectory(dir=target.parent) as directory:
            binary = Path(directory) / "rtk"
            binary.write_bytes(source.read())
            binary.chmod(0o700)
            os.link(binary, target)


def command(action: str, binary: Path) -> list[str]:
    compact, native = SUMMARIES[action]
    return [str(binary), "git", *compact] if binary.is_file() else ["git", *native]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install-rtk", *SUMMARIES])
    action = parser.parse_args().action
    try:
        if action != "install-rtk":
            return subprocess.run(command(action, RTK)).returncode
        if RTK.exists():
            print(f"Already present: {RTK}")
            return 0
        target, digest = RELEASES[platform.system(), platform.machine()]
        url = f"https://github.com/rtk-ai/rtk/releases/download/v{VERSION}/rtk-oss-{target}.tar.gz"
        with urllib.request.urlopen(url, timeout=40) as response:
            install(response.read(64 * 1024 * 1024), digest, RTK)
        print(f"Installed {RTK}")
    except (OSError, KeyError, ValueError, tarfile.TarError) as error:
        print(f"RTK unavailable: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
