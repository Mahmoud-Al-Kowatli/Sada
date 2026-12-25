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
        from app.main import app
        from app.modules.identity.infrastructure.delivery import local
        from scripts.seed import run as seed

        # Only this ephemeral loopback test process exposes its in-memory mail adapter.
        @app.get("/test-mail", include_in_schema=False)
        def test_mail(recipient: str):
            return next(
                (
                    m["code"]
                    for m in reversed(local.messages)
                    if m["recipient"] == recipient and m["template"] == "RESET"
                ),
                None,
            )

        if os.environ.get("SADA_MEDIA_URL"):
            import asyncio
            from contextlib import asynccontextmanager

            from sqlalchemy import select

            from app.core.db import SessionLocal
            from app.models.media import Room
            from scripts import media

            original = app.router.lifespan_context

            @asynccontextmanager
            async def lifespan(server):
                async with original(server):
                    task = asyncio.create_task(media.main())
                    try:
                        yield
                    finally:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)

            app.router.lifespan_context = lifespan

            @app.get("/test-score-received")
            def received():
                with SessionLocal() as db:
                    return db.scalar(select(Room.scored_at).where(Room.scored_at.is_not(None))) is not None

        seed()
        uvicorn.run(app, host="127.0.0.1", port=58062, access_log=False, log_level="warning")


if __name__ == "__main__":
    run()
