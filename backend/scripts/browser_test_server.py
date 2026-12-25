"""Local, ephemeral banking API for Playwright. No external AI or shared database."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn


def run():
    with TemporaryDirectory(prefix="sada-browser-") as temp:
        root = Path(temp)
        os.environ.update(
            SADA_ENVIRONMENT="test",
            SADA_DATABASE_URL="sqlite:///" + (root / "test.db").as_posix(),
            SADA_MODEL_REPORTS_DIR=temp,
            SADA_EVIDENCE_DIR=str(root / "evidence"),
            SADA_OTP_DEV_ECHO="true",
            SADA_AI_SERVICE_URL="http://127.0.0.1:1",
        )
        fixture = {
            "model_version": "fixture",
            "conditions": [
                {"condition": "clean", "eer": 0.125, "auc": 0.91, "confusion_matrix": [[10, 1], [2, 7]]}
            ],
        }
        (root / "fixture.json").write_text(json.dumps(fixture))
        from scripts.seed import run as seed

        seed()
        uvicorn.run("app.main:app", host="127.0.0.1", port=58062, access_log=False, log_level="warning")


if __name__ == "__main__":
    run()
