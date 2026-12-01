"""FastAPI application entrypoint for Magic AI Audio Studio."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from backend.api import generation, models_downloads, system, training_datasets_jobs, voices_projects_media
from backend.api.deps import get_context, init_context


def _configure_logging() -> None:
    logs_dir = STUDIO_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "backend.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )


def create_app(start_queue: bool = True, studio_root: Path = STUDIO_ROOT) -> FastAPI:
    _configure_logging()
    os.environ.setdefault("HF_HOME", str(studio_root / "model_cache" / "huggingface"))
    os.environ.setdefault("TORCH_HOME", str(studio_root / "model_cache" / "torch"))

    ctx = init_context(studio_root)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        ctx.hub.set_loop(asyncio.get_running_loop())
        if start_queue:
            ctx.queue.start(auto_recover=True)
        try:
            yield
        finally:
            if start_queue:
                ctx.queue.stop()

    app = FastAPI(
        title="Magic AI Audio Studio V1.0",
        version="1.0.0",
        description="Local-first AI music, voice cloning, singing conversion, dubbing, mastering, and training studio.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(system.router)
    app.include_router(models_downloads.router)
    app.include_router(generation.router)
    app.include_router(voices_projects_media.router)
    app.include_router(training_datasets_jobs.router)

    @app.websocket("/ws/events")
    async def ws_events(ws: WebSocket) -> None:
        c = get_context()
        await c.hub.connect(ws)
        try:
            await ws.send_json({"type": "hello", "telemetry": c.rm.get_live_telemetry()})
            while True:
                # Keep-alive ping or client telemetry pull
                msg = await ws.receive_text()
                if msg == "telemetry":
                    await ws.send_json({"type": "telemetry", "telemetry": c.rm.get_live_telemetry()})
        except WebSocketDisconnect:
            c.hub.disconnect(ws)
        except Exception:
            c.hub.disconnect(ws)

    dist_dir = studio_root / "frontend" / "dist"
    if (dist_dir / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="frontend_assets")

    @app.get("/")
    def serve_index():
        index_html = dist_dir / "index.html"
        if index_html.is_file():
            return FileResponse(str(index_html))
        return {
            "service": "Magic AI Audio Studio API",
            "docs": "/docs",
            "note": "Frontend bundle not built yet. Run 'npm run build' in frontend/ or start Vite dev server.",
        }

    return app


app = create_app()
