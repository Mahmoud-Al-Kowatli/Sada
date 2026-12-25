"""Exercise the revision chain in a subprocess so no app engine can see the test URL."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def test_legacy_upgrade_preserves_balances_and_backfills_grants(tmp_path):
    path = tmp_path / "legacy.db"
    env = {**os.environ, "SADA_DATABASE_URL": "sqlite:///" + path.as_posix(), "SADA_ENVIRONMENT": "test"}

    def run(*args):
        subprocess.run(
            [sys.executable, "-m", *args], cwd=Path(__file__).resolve().parents[2], env=env, check=True
        )

    def snapshot(conn):
        return conn.execute(
            "SELECT account_id,customer_id,account_number,available_balance,frozen_balance FROM bank_account ORDER BY account_id"
        ).fetchall()

    run("alembic", "upgrade", "head")
    run("scripts.seed")
    run("alembic", "downgrade", "0007")
    with sqlite3.connect(path) as conn:
        baseline = snapshot(conn)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='notification'").fetchall()
    run("alembic", "upgrade", "head")
    with sqlite3.connect(path) as conn:
        assert snapshot(conn) == baseline
        assert conn.execute("SELECT COUNT(*) FROM notification").fetchone()[0] == 0
    run("alembic", "downgrade", "0004_assessment_link")
    conn = sqlite3.connect(path)
    try:
        before = snapshot(conn)
        assert len(before) > 0
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='opening_balance'").fetchall()
    finally:
        conn.close()
    run("alembic", "upgrade", "head")
    run("alembic", "check")
    conn = sqlite3.connect(path)
    try:
        assert snapshot(conn) == before
        assert conn.execute("SELECT count(*) FROM opening_balance WHERE origin='INFERRED'").fetchone()[
            0
        ] == len(before)
        assert (
            conn.execute(
                "SELECT count(*) FROM role_permission JOIN role USING(role_id) WHERE role_name='CUSTOMER' AND permission='transfers.create'"
            ).fetchone()[0]
            == 1
        )
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        conn.close()
