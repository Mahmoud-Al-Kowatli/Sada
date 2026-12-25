"""Local rehearsal only. Never targets an external server or a user-supplied database."""

import argparse
import base64
import hashlib
import io
import os
import secrets
import ssl
import subprocess
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

import httpx
from cryptography.fernet import Fernet

from stage_init import initialize, root

repo = root.parents[1]
compose = [
    "compose",
    "--env-file",
    "var/stage/stage.env",
    "-f",
    "docker-compose.stage.yml",
    "-p",
    "sada-local-stage",
]
query = """SELECT version_num FROM alembic_version;
SELECT COUNT(*),COALESCE(SUM(available_balance),0),COALESCE(SUM(frozen_balance),0) FROM bank_account;
SELECT COUNT(*),COALESCE(SUM(CASE WHEN entry_type='CREDIT' THEN amount ELSE -amount END),0) FROM ledger_entry;
SELECT COUNT(*) FROM ledger_transaction;
SELECT COUNT(*) FROM audit_log;
SELECT COUNT(*) FROM notification;
SELECT COUNT(*) FROM delivery;
SELECT COUNT(*) FROM beneficiary;
SELECT COUNT(*) FROM support_ticket;
SELECT COUNT(*) FROM audio_file;
SELECT account_id,available_balance,frozen_balance FROM bank_account ORDER BY account_id;
"""


def docker(*args, content=None):
    return subprocess.run(
        ["docker", *args], input=content, cwd=repo, stdout=subprocess.PIPE, check=True
    ).stdout


def stage(*args):
    return docker(*compose, *args)


def pg(*args):
    return stage("exec", "-T", "postgres", *args)


def evidence():
    script = """import io,sys,zipfile
from pathlib import Path
with zipfile.ZipFile(sys.stdout.buffer,'w') as z:
    for p in Path('/app/var/evidence').glob('*.enc'):
        if p.is_file() and not p.is_symlink():
            z.write(p,p.name)
"""
    return stage("run", "--rm", "-T", "--no-deps", "backend", "python", "-c", script)


def backup():
    # All writes in this isolated stack come from the API and the queue worker.
    if not {"backend", "worker", "postgres"}.issubset(
        stage("ps", "--services", "--status", "running").decode().split()
    ):
        raise RuntimeError("Start the local rehearsal before backing it up")
    payload = io.BytesIO()
    try:
        stage("stop", "worker", "backend")
        with zipfile.ZipFile(payload, "w") as z:
            z.writestr("db.dump", pg("pg_dump", "-Fc", "--no-owner", "-U", "sada", "sada"))
            z.writestr(
                "check",
                pg("psql", "-U", "sada", "-XAt", "-v", "ON_ERROR_STOP=1", "-c", query),
            )
            z.writestr("evidence.zip", evidence())
    finally:
        stage("up", "-d", "--no-build", "--wait", "backend", "worker")
    if payload.tell() > 128 * 1024 * 1024:
        raise ValueError("This in-memory rehearsal supports small datasets only")
    path = root / ("snapshot-" + uuid.uuid4().hex + ".enc")
    encrypted = Fernet((root / "backup.key").read_bytes()).encrypt(payload.getvalue())
    with path.open("xb") as out:
        out.write(encrypted)
    print("Encrypted snapshot", path.name, len(encrypted), "bytes")
    return path


def restore(path):
    # Authenticate before creating the disposable destination.
    data = Fernet((root / "backup.key").read_bytes()).decrypt(path.read_bytes())
    box = "sada-restore-" + uuid.uuid4().hex
    args = ["exec", "-i", box]
    docker(
        "run",
        "--rm",
        "--network",
        "none",
        "-d",
        "--name",
        box,
        "-e",
        "POSTGRES_HOST_AUTH_METHOD=trust",
        "-e",
        "POSTGRES_USER=sada",
        "postgres:16-alpine",
    )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for _ in range(50):
                if docker(*args, "sh", "-c", "pg_isready -U sada -h 127.0.0.1 || true").endswith(
                    b"accepting connections\n"
                ):
                    break
                time.sleep(0.5)
            docker(
                *args,
                "pg_restore",
                "--exit-on-error",
                "--no-owner",
                "-U",
                "sada",
                "-d",
                "sada",
                content=z.read("db.dump"),
            )
            actual = docker(
                *args,
                "psql",
                "-U",
                "sada",
                "-XAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                query,
            )
            if actual != z.read("check"):
                raise RuntimeError("Restored records differ")
            env = dict(line.split("=", 1) for line in (root / "stage.env").read_text().splitlines())
            cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(env["EVIDENCE_KEY"].encode()).digest()))
            with (
                zipfile.ZipFile(io.BytesIO(z.read("evidence.zip"))) as files,
                tempfile.TemporaryDirectory() as dest,
            ):
                for name in files.namelist():
                    if Path(name).name != name or not name.endswith(".enc"):
                        raise ValueError("Unexpected evidence path")
                    copy = Path(dest) / name
                    copy.write_bytes(files.read(name))
                    cipher.decrypt(copy.read_bytes())
                print("Restored and authenticated evidence files", len(files.namelist()))
            print(
                "Isolated database restore verified, revision",
                actual.splitlines()[0].decode(),
            )
    finally:
        docker("stop", "--time", "2", box)


def smoke():
    ctx = ssl.create_default_context(cafile=str(root / "tls" / "server.crt"))
    with httpx.Client(
        base_url="https://127.0.0.1:58443",
        verify=ctx,
        timeout=12,
        trust_env=False,
        headers={"X-Sada-Client": "web"},
    ) as client:
        assert client.get("/ready").raise_for_status().json()["status"] == "ready"
        assert client.get("/health").raise_for_status().json()["env"] == "production"
        assert "text/html" in client.get("/statements").raise_for_status().headers["content-type"]
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": uuid.uuid4().hex + "@example.com",
                "password": secrets.token_hex(20) + "!8",
                "full_name": "Stage Check",
            },
        ).raise_for_status()
        assert not res.json()["access_token"]
        assert all(c.secure for c in client.cookies.jar)
        accounts = client.get("/api/v1/accounts").raise_for_status().json()
        assert float(accounts[0]["available_balance"]) == 0
        assert client.post("/api/v1/notifications/read-all").status_code == 403
        client.headers["X-CSRF-Token"] = client.cookies["sada_csrf"]
        client.post("/api/v1/notifications/read-all").raise_for_status()
        assert client.get("/api/v1/admin/metrics").status_code == 403
        client.post("/api/v1/auth/logout").raise_for_status()
        assert client.get("/api/v1/accounts").status_code == 401
        print("Verified local TLS, readiness, production cookies, CSRF, account isolation and logout")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("up", "smoke", "backup", "rehearse", "down"))
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    if args.action == "up":
        initialize()
        stage("up", "--build", "-d", "--wait", "--wait-timeout", "150")
    if args.action == "smoke":
        smoke()
    if args.action == "backup":
        backup()
    if args.action == "rehearse":
        restore(args.snapshot or backup())
    if args.action == "down":
        stage("down")
