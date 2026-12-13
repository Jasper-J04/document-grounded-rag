from fastapi import APIRouter, HTTPException, Request

from .index import Chunk


router = APIRouter(tags=["Evidence"])


@router.get("/api/evidence/{chunk_id}")
def original_passage(chunk_id: str, request: Request) -> Chunk:
    """Return the indexed passage before the model's context window was selected."""
    chunk = request.app.state.pipeline.index.chunks.get(chunk_id)
    if chunk is None:
        raise HTTPException(status_code=404, detail="Passage not found in the current index.")
    return chunk
