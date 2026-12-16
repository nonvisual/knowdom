import os
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

SERVER_CERT = "server.pem"
SERVER_KEY = "server.key"
SERVER_CA = "knowdom-server-ca.crt"
PHONE_CA = "phone-ca.pem"
PHONE_BUNDLE = "knowdom-one-phone.p12"


def issue_trial_identity(directory: Path, ip: str) -> str:
    password = secrets.token_urlsafe(24)
    with TemporaryDirectory(dir=directory) as work:
        staging = Path(work)
        config = staging / "openssl.cnf"
        config.write_text(
            "[req]\ndistinguished_name=dn\n[dn]\n"
            "[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n"
            "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n"
            "[leaf]\nbasicConstraints=critical,CA:FALSE\n"
            "keyUsage=critical,digitalSignature,keyEncipherment\n"
        )

        def openssl(*args: str) -> None:
            result = subprocess.run(
                ["openssl", *args], cwd=staging, check=False, capture_output=True, timeout=30,
                env={"PATH": os.environ.get("PATH", os.defpath),
                     "KNOWDOM_P12_PASSWORD": password},
            )
            if result.returncode:
                raise RuntimeError(f"OpenSSL {args[0]} failed while issuing the temporary trial identity.")

        for role, ca, cert, key in (
            ("server", directory / SERVER_CA, directory / SERVER_CERT, directory / SERVER_KEY),
            ("phone", directory / PHONE_CA, staging / "phone.pem", staging / "phone.key"),
        ):
            issuer_name = f"Knowdom trial {directory.name.rsplit('-', 1)[-1]} {role} CA"
            ca_key = f"{role}-ca.key"
            openssl(
                "req", "-new", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-config", str(config), "-extensions", "ca", "-subj", f"/CN={issuer_name}",
                "-keyout", ca_key, "-out", str(ca),
            )
            openssl(
                "req", "-new", "-newkey", "rsa:2048", "-nodes", "-config", str(config),
                "-subj", f"/CN=Knowdom trial {role}", "-keyout", str(key), "-out", f"{role}.csr",
            )
            extension = (
                f"extendedKeyUsage=serverAuth\nsubjectAltName=IP:{ip}\n"
                if role == "server" else "extendedKeyUsage=clientAuth\n"
            )
            leaf_config = staging / "leaf.cnf"
            leaf_config.write_text(config.read_text() + extension)
            openssl(
                "x509", "-req", "-in", f"{role}.csr", "-CA", str(ca), "-CAkey", ca_key,
                "-set_serial", f"0x{secrets.token_hex(16)}", "-days", "1", "-sha256",
                "-extfile", str(leaf_config), "-extensions", "leaf", "-out", str(cert),
            )
        openssl(
            "pkcs12", "-export", "-inkey", "phone.key", "-in", "phone.pem",
            "-certfile", str(directory / PHONE_CA), "-name", "Knowdom trial phone",
            "-out", str(directory / PHONE_BUNDLE), "-passout", "env:KNOWDOM_P12_PASSWORD",
        )
    return password
