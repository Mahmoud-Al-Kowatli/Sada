"""ASGI entry point for Uvicorn."""

from app.bootstrap import create_app

app = create_app()
