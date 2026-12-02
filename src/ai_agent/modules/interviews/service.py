from datetime import timedelta
from uuid import UUID

import anyio

from ai_agent.modules.documents import DocumentReader
from ai_agent.modules.interviews.errors import (
    InterviewBusyError,
    InterviewNotFoundError,
    NotAwaitingAnswerError,
    QuestionMismatchError,
    WrongDocumentKindError,
)
from ai_agent.modules.interviews.models import Interview, InterviewTurn
from ai_agent.modules.interviews.schemas import CreateInterviewRequest
from ai_agent.modules.interviews.store import InterviewStore
from ai_agent.modules.profiles import Profile

# Steps that need the model, and so a lease. Waiting for an answer, or finished, only replays.
_STEP_STATUSES = ("ready_for_question", "ready_for_summary")


class InterviewService:
    """Create, read and delete interviews, and take/release the lease around a step."""

    def __init__(
        self, store: InterviewStore, reader: DocumentReader, lease: timedelta
    ) -> None:
        self._store = store
        self._reader = reader
        self._lease = lease

    async def create(
        self, user_id: UUID, request: CreateInterviewRequest, profile: Profile | None
    ) -> Interview:
        resume = await self._reader.get_ready(user_id, request.resume_id)
        job = await self._reader.get_ready(user_id, request.job_description_id)
        if resume.kind != "resume" or job.kind != "job_description":
            raise WrongDocumentKindError(f"got {resume.kind} and {job.kind}")
        # A copy, so editing the profile later doesn't change an interview in progress.
        candidate = {
            "target_role": profile.target_role if profile else None,
            "industry": profile.industry if profile else None,
            "years_experience": profile.years_experience if profile else None,
        }
        return await self._store.create(
            user_id=user_id,
            resume_id=resume.id,
            job_description_id=job.id,
            focus=request.focus,
            question_count=request.question_count,
            candidate=candidate,
        )

    async def get(
        self, user_id: UUID, interview_id: UUID
    ) -> tuple[Interview, list[InterviewTurn]]:
        interview = await self._get(user_id, interview_id)
        return interview, await self._store.turns(interview.id)

    async def list_for_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> tuple[list[Interview], bool]:
        rows = await self._store.list_for_user(user_id, limit + 1, offset)
        return rows[:limit], len(rows) > limit

    async def delete(self, user_id: UUID, interview_id: UUID) -> None:
        if not await self._store.delete(interview_id, user_id):
            raise InterviewNotFoundError("not found or not owned")

    async def open_for_continue(self, user_id: UUID, interview_id: UUID) -> Interview:
        """Leased if a model step is due; returned without a lease if it will only replay."""
        interview = await self._get(user_id, interview_id)
        if interview.status not in _STEP_STATUSES:
            return interview
        claimed = await self._store.claim(
            interview_id, user_id, _STEP_STATUSES, self._lease
        )
        if claimed is None:
            raise InterviewBusyError("lease held, or the status changed meanwhile")
        return claimed

    async def open_for_answer(
        self, user_id: UUID, interview_id: UUID, question_number: int
    ) -> Interview:
        claimed = await self._store.claim(
            interview_id, user_id, ("awaiting_answer",), self._lease, question_number
        )
        if claimed is not None:
            return claimed
        # Say precisely why (this read can be a moment stale; it only picks the message).
        interview = await self._get(user_id, interview_id)
        if interview.status != "awaiting_answer":
            raise NotAwaitingAnswerError(f"status {interview.status}")
        if interview.current_number != question_number:
            raise QuestionMismatchError(
                f"waiting for {interview.current_number}, got {question_number}"
            )
        raise InterviewBusyError("lease held")

    async def release(self, interview: Interview) -> None:
        """
        Frees the lease when the step ends, also when the client disconnected (the request
        is being cancelled then, so the release is shielded from that cancellation).
        """
        if interview.lease_id is None:
            return
        with anyio.CancelScope(shield=True):
            await self._store.release(interview)

    async def _get(self, user_id: UUID, interview_id: UUID) -> Interview:
        interview = await self._store.get(interview_id, user_id)
        if interview is None:
            raise InterviewNotFoundError("not found or not owned")
        return interview
