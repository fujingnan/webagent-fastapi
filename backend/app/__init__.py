"""Web Agent FastAPI application package."""

from app.config import get_settings
from app.routers import qa, tasks, ws

__all__ = ["get_settings"]
