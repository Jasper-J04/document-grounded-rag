import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .chat import router as chat_router
from .evidence import router as evidence_router
from .experiments import router as experiments_router
from .index import CorpusIndex
from .models import configured_clients
from .pipeline import Ask, Pipeline


WEB = Path(__file__).with_name("web")
HEARTBEAT_SECONDS = 10


def create_app(pipeline: Pipeline | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if pipeline is None:
            clients, embedder = configured_clients()
            active = Pipeline(CorpusIndex(), clients, embedder)
        else:
            active = pipeline
        app.state.pipeline = active
        app.state.local_chat_model = active.clients.get("local")
        try:
            yield
        finally:
            if pipeline is None:
                for client in active.clients.values():
                    client.client.close()
                active.embedder.client.close()

    app = FastAPI(title="Document-grounded QA", lifespan=lifespan)
    app.mount("/assets", StaticFiles(directory=WEB), name="assets")
    app.include_router(chat_router)
    app.include_router(evidence_router)
    app.include_router(experiments_router)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/chat", include_in_schema=False)
    def chat_page():
        return FileResponse(WEB / "chat.html", headers={"Cache-Control": "no-cache"})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/status")
    def status(request: Request):
        active: Pipeline = request.app.state.pipeline
        dense = active.index.vector_file(active.embedder).is_file()
        return {
            "collections": active.index.collections,
            "chunks": len(active.index.chunks),
            "backends": {
                "local": {"configured": True, "ready": active.clients["local"].ready(),
                          "model": active.clients["local"].model},
                "hosted": {"configured": "hosted" in active.clients},
            },
            "methods": ["bm25", "dense", "rrf"] if dense else ["bm25"],
        }

    @app.post("/api/ask")
    def ask(query: Ask, request: Request, compare_checking: bool = False):
        active: Pipeline = request.app.state.pipeline

        async def events():
            stream = iter(active.stream(query, compare_checking=compare_checking))
            while True:
                pending = asyncio.create_task(asyncio.to_thread(next, stream, None))
                while not pending.done():
                    done, _ = await asyncio.wait((pending,), timeout=HEARTBEAT_SECONDS)
                    if not done:
                        yield ": keep-alive\n\n"
                event = pending.result()
                if event is None:
                    return
                yield f"data: {json.dumps(event, ensure_ascii=False, separators=(',', ':'))}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })

    return app


app = create_app()
