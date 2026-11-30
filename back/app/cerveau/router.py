"""POST /api/question — the regulator asks Senna a free question in the thread."""

from fastapi import APIRouter

from .. import bus
from ..contract import QuestionAnswer, QuestionRequest
from . import writer


def make_router() -> APIRouter:
    router = APIRouter(tags=["brain"])

    @router.post("/api/question", response_model=QuestionAnswer)
    async def question(body: QuestionRequest) -> QuestionAnswer:
        # Claude answers from procedures/*.md and the live situation (current incident,
        # last SAEIV state seen by the observer) in < 10 s, else a fixed answer with
        # fallback: true. Never an error status for a well-formed request.
        state = bus.get_state()
        procedure, incident = state.procedure, state.incident
        return await writer.answer_question(
            body.question,
            procedure.procedure_id if procedure else None,
            incident.model_dump(mode="json") if incident else None,
            bus.decor_state("saeiv"),
        )

    return router
