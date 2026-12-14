"""FastAPI REST and SSE backend for quality-8d-agent."""

from .app import app, create_app

__all__ = ["app", "create_app"]
