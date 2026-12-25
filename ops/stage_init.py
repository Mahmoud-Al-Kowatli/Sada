"""Generate isolated credentials and a private localhost test certificate once."""

import datetime as dt
import ipaddress
import os
import secrets
from pathlib import Path

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

root = Path(__file__).resolve().parents[1] / "var" / "stage"


def initialize():
    os.umask(0o077)
    tls = root / "tls"
    tls.mkdir(parents=True, exist_ok=True)
    env = root / "stage.env"
    if not env.exists():
        with env.open("x") as f:
            for key in ("DB_PASSWORD", "SESSION_SECRET", "TOTP_KEY", "EVIDENCE_KEY"):
                f.write(f"{key}={secrets.token_hex(32)}\n")
    if not (root / "backup.key").exists():
        with (root / "backup.key").open("xb") as f:
            f.write(Fernet.generate_key())
    if (tls / "server.crt").exists():
        return
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now - dt.timedelta(minutes=2))
        .not_valid_after(now + dt.timedelta(days=30))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    (tls / "server.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    (tls / "server.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))


if __name__ == "__main__":
    initialize()
