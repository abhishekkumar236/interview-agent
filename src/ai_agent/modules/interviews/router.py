from collections.abc import AsyncGenerator, AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ai_agent.api.errors import problem_for
from ai_agent.modules.auth import CurrentUserId
from ai_agent.modules.interviews.dependencies import (
    InterviewEngineDep,
    InterviewServiceDep,
    interview_for_answer,
    interview_for_audio_answer,
    interview_for_continue,
    limit_interview_steps,
    read_audio_answer,
)
from ai_agent.modules.interviews.models import Interview, InterviewTurn
from ai_agent.modules.interviews.schemas import (
    AnswerRequest,
    CreateInterviewRequest,
    Evaluation,
    InterviewEvent,
    InterviewListItem,
    InterviewListResponse,
    InterviewResponse,
    InterviewSummary,
    TurnResponse,
)
from ai_agent.modules.profiles import ProfileServiceDep

router = APIRouter(prefix="/v1/interviews", tags=["interviews"])

_STREAM_DOC = """
Server-sent events, in order:
- `status` {stage, tool?}: progress ("planning", "searching", "evaluating", "summarising")
- `token` {text}: pieces of the question as it's written
- `question` {number, total, text}: the final question text (use this, not the tokens)
- `evaluation` {number, score, strengths, improvements, stronger_answer} (answers only)
- `summary` {overall_score, summary, top_strengths, focus_areas}: after the last answer
- `done` {} on success, or `error` {Problem Details} instead. After an error, call /continue to retry the step.
"""


@router.post("", status_code=201)
async def create_interview(
    body: CreateInterviewRequest,
    user_id: CurrentUserId,
    interviews: InterviewServiceDep,
    profiles: ProfileServiceDep,
) -> InterviewResponse:
    """Both documents must be yours and `ready`. Then call /continue for the first question."""
    interview = await interviews.create(user_id, body, await profiles.find(user_id))
    return _response(interview, [])


@router.get("")
async def list_interviews(
    user_id: CurrentUserId,
    interviews: InterviewServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> InterviewListResponse:
    items, has_more = await interviews.list_for_user(user_id, limit, offset)
    return InterviewListResponse(
        items=[InterviewListItem.model_validate(item) for item in items],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.get("/{interview_id}")
async def get_interview(
    interview_id: UUID, user_id: CurrentUserId, interviews: InterviewServiceDep
) -> InterviewResponse:
    """The full transcript: questions, answers, evaluations and the summary."""
    interview, turns = await interviews.get(user_id, interview_id)
    return _response(interview, turns)


@router.delete("/{interview_id}", status_code=204)
async def delete_interview(
    interview_id: UUID, user_id: CurrentUserId, interviews: InterviewServiceDep
) -> Response:
    await interviews.delete(user_id, interview_id)
    return Response(status_code=204)


@router.post(
    "/{interview_id}/continue",
    response_class=EventSourceResponse,
    dependencies=[Depends(limit_interview_steps)],
    description="Runs the next step: the plan and a question, or the summary.\n"
    + _STREAM_DOC,
)
async def continue_interview(
    request: Request,
    interview: Annotated[Interview, Depends(interview_for_continue)],
    engine: InterviewEngineDep,
) -> AsyncIterator[ServerSentEvent]:
    async for event in _sse(engine.continue_interview(interview), request.url.path):
        yield event


@router.post(
    "/{interview_id}/answers",
    response_class=EventSourceResponse,
    dependencies=[Depends(limit_interview_steps)],
    description="Answers the waiting question; then the next question (or the summary) follows.\n"
    + _STREAM_DOC,
)
async def answer_question(
    request: Request,
    body: AnswerRequest,
    interview: Annotated[Interview, Depends(interview_for_answer)],
    engine: InterviewEngineDep,
) -> AsyncIterator[ServerSentEvent]:
    events = engine.submit_answer(interview, body.question_number, body.answer)
    async for event in _sse(events, request.url.path):
        yield event


@router.post(
    "/{interview_id}/answers/audio",
    response_class=EventSourceResponse,
    dependencies=[Depends(limit_interview_steps)],
    description="A spoken answer (multipart: `question_number`, `audio` as WAV). Streams "
    "`status` (transcribing), `transcript` {number, text}, then the same events as /answers. "
    "The audio is transcribed and discarded, never stored.\n" + _STREAM_DOC,
)
async def answer_question_by_voice(
    request: Request,
    question_number: Annotated[int, Form(ge=1, le=10)],
    audio: Annotated[bytes, Depends(read_audio_answer)],
    interview: Annotated[Interview, Depends(interview_for_audio_answer)],
    engine: InterviewEngineDep,
) -> AsyncIterator[ServerSentEvent]:
    events = engine.submit_audio_answer(interview, question_number, audio)
    async for event in _sse(events, request.url.path):
        yield event


async def _sse(
    events: AsyncGenerator[InterviewEvent, None], path: str
) -> AsyncGenerator[ServerSentEvent, None]:
    """Engine events -> SSE. The 200 is already sent, so a failure becomes an `error` event."""
    try:
        async for event in events:
            yield ServerSentEvent(event=event.name, data=event.model_dump())
    # Any failure must end the stream with a proper error event; problem_for logs it.
    except Exception as exc:  # noqa: BLE001
        problem = problem_for(exc, path)
        yield ServerSentEvent(event="error", data=problem.model_dump(exclude_none=True))
        return
    yield ServerSentEvent(event="done", data={})


def _response(interview: Interview, turns: list[InterviewTurn]) -> InterviewResponse:
    return InterviewResponse(
        **InterviewListItem.model_validate(interview).model_dump(),
        summary=InterviewSummary.model_validate(interview.summary)
        if interview.summary
        else None,
        turns=[
            TurnResponse(
                number=turn.number,
                question=turn.question,
                answer=turn.answer,
                evaluation=Evaluation.model_validate(turn.evaluation)
                if turn.evaluation
                else None,
                asked_at=turn.asked_at,
                answered_at=turn.answered_at,
            )
            for turn in turns
        ],
    )
