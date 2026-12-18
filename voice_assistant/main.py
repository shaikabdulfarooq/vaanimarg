"""Entrypoint to run the voice assistant backend standalone.

Usage (PowerShell):
    cd voice_assistant
    python -m main
    # or
    uvicorn main:app --host 127.0.0.1 --port 8001
"""

from __future__ import annotations

import uvicorn

from .api.server import app
from .config.settings import settings


def main() -> None:
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
    )


if __name__ == "__main__":
    main()
