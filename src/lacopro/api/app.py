"""FastAPI 应用入口。"""

from __future__ import annotations

from typing import Optional

from fastapi import FastAPI

from lacopro.memory.store import Database

from lacopro.agent.events import EventQueue

from .routers import alerts, commands


def create_app(
    *,
    database: Optional[Database] = None,
    event_queue: Optional[EventQueue] = None,
) -> FastAPI:
    app = FastAPI(title="LacoPro API")
    if database is not None:
        app.state.database = database
    if event_queue is not None:
        app.state.event_queue = event_queue
    app.include_router(alerts, prefix="/api")
    app.include_router(commands, prefix="/api")
    return app


app = create_app()


__all__ = ["create_app", "app"]
