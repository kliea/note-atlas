"""On-demand paper learning. Recheck the authorized source after retrieval and generation."""

from fastapi import APIRouter, HTTPException
from app import knowledge, learn, llm
from app.routers.knowledge import Source, authorized

router = APIRouter(prefix="/learn", tags=["learn"])


class Request(Source):
    topic: learn.Topic
    generate: bool = False


@router.post("/guide")
def guide(request: Request):
    digest = authorized(request)
    if not knowledge.ensure_index(request.module, request.id, digest):
        raise HTTPException(409, "No readable text yet. Check processing and retry.")
    index = learn.generation(digest)

    def check():
        if (
            authorized(request) != digest
            or not index
            or learn.generation(digest) != index
        ):
            raise HTTPException(409, "The paper changed. Reload the guide.")

    check()
    data = None if request.generate else learn.cached(index, request.topic)
    if data is not None:
        check()
        return data
    passages, fallback = learn.retrieve(digest, request.topic)
    check()
    data = dict(
        fields=learn.GUIDES[request.topic].fields,
        passages=passages,
        fallback=fallback,
        entries=[],
        rejected=0,
        generated=False,
    )
    if request.generate and passages:
        try:
            data.update(learn.analyze(request.topic, passages), generated=True)
        except (llm.LlmError, ValueError):
            raise HTTPException(
                503,
                "Could not generate a valid guide. Check the local model and retry.",
            ) from None
        check()
        if data["entries"]:
            learn.save(index, request.topic, data)
    return data
