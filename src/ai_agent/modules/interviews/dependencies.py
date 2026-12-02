from collections.abc import AsyncGenerator
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends

from ai_agent.api.dependencies import (
    RateLimiterDep,
    SettingsDep,
    get_database,
    get_llm_provider,
)
from ai_agent.db.database import Database
from ai_agent.llm.provider import LLMProvider
from ai_agent.modules.auth import CurrentUserId
from ai_agent.modules.documents import DocumentReaderDep
from ai_agent.modules.interviews.engine import InterviewEngine
from ai_agent.modules.interviews.models import Interview
from ai_agent.modules.interviews.prompts import InterviewPrompts
from ai_agent.modules.interviews.schemas import AnswerRequest
from ai_agent.modules.interviews.service import InterviewService
from ai_agent.modules.interviews.store import InterviewStore


def get_interview_store(
    database: Annotated[Database, Depends(get_database)],
) -> InterviewStore:
    return InterviewStore(database)


StoreDep = Annotated[InterviewStore, Depends(get_interview_store)]


def get_interview_service(
    store: StoreDep, reader: DocumentReaderDep, settings: SettingsDep
) -> InterviewService:
    return InterviewService(
        store, reader, timedelta(seconds=settings.interview_lease_seconds)
    )


def get_interview_engine(
    store: StoreDep,
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    reader: DocumentReaderDep,
    settings: SettingsDep,
) -> InterviewEngine:
    return InterviewEngine(
        store, provider, reader, InterviewPrompts(), settings.interview_max_agent_steps
    )


InterviewServiceDep = Annotated[InterviewService, Depends(get_interview_service)]
InterviewEngineDep = Annotated[InterviewEngine, Depends(get_interview_engine)]


async def limit_interview_steps(
    user_id: CurrentUserId, rate_limiter: RateLimiterDep, settings: SettingsDep
) -> None:
    """Each step costs model calls, so steps get their own, lower limit."""
    await rate_limiter.hit(
        f"interview:{user_id}", settings.interview_rate_limit_per_minute
    )


# The two below take the lease before the stream starts, so "busy" or "not found" is a
# normal 409/404 response, not an error event. Code after `yield` runs once the streamed
# response has finished (or the client disconnected): that's where the lease is released.


async def interview_for_continue(
    interview_id: UUID, user_id: CurrentUserId, interviews: InterviewServiceDep
) -> AsyncGenerator[Interview, None]:
    interview = await interviews.open_for_continue(user_id, interview_id)
    try:
        yield interview
    finally:
        await interviews.release(interview)


async def interview_for_answer(
    interview_id: UUID,
    body: AnswerRequest,  # declared here too, so the lease is only taken for a valid body
    user_id: CurrentUserId,
    interviews: InterviewServiceDep,
) -> AsyncGenerator[Interview, None]:
    interview = await interviews.open_for_answer(
        user_id, interview_id, body.question_number
    )
    try:
        yield interview
    finally:
        await interviews.release(interview)
