import uuid
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_agent.db.database import Database
from ai_agent.modules.interviews.errors import LeaseLostError
from ai_agent.modules.interviews.models import Interview, InterviewTurn


class InterviewStore:
    """
    All SQL for interviews. Unlike other modules' repositories, every method opens its own
    session and commits: an interview step interleaves short database writes with model
    calls that take seconds, and no transaction (or connection) may stay open across those.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    async def create(
        self,
        *,
        user_id: UUID,
        resume_id: UUID,
        job_description_id: UUID,
        focus: str,
        question_count: int,
        candidate: dict[str, Any],
    ) -> Interview:
        async with self._database.session() as session:
            interview = Interview(
                user_id=user_id,
                resume_id=resume_id,
                job_description_id=job_description_id,
                focus=focus,
                question_count=question_count,
                candidate=candidate,
            )
            session.add(interview)
            await session.commit()
            await session.refresh(interview)  # load server defaults (id, status, ...)
            return interview

    async def get(self, interview_id: UUID, user_id: UUID) -> Interview | None:
        """The owner check is part of the query: another user's id finds nothing."""
        async with self._database.session() as session:
            return await session.scalar(
                select(Interview).where(
                    Interview.id == interview_id, Interview.user_id == user_id
                )
            )

    async def turns(self, interview_id: UUID) -> list[InterviewTurn]:
        async with self._database.session() as session:
            rows = await session.scalars(
                select(InterviewTurn)
                .where(InterviewTurn.interview_id == interview_id)
                .order_by(InterviewTurn.number)
            )
            return list(rows)

    async def list_for_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[Interview]:
        async with self._database.session() as session:
            rows = await session.scalars(
                select(Interview)
                .where(Interview.user_id == user_id)
                .order_by(Interview.id.desc())  # uuidv7: newest first
                .limit(limit)
                .offset(offset)
            )
            return list(rows)

    async def delete(self, interview_id: UUID, user_id: UUID) -> bool:
        async with self._database.session() as session:
            deleted = await session.scalar(
                delete(Interview)
                .where(Interview.id == interview_id, Interview.user_id == user_id)
                .returning(Interview.id)
            )
            await session.commit()
            return deleted is not None

    # --- leases: one step at a time per interview ---

    async def claim(
        self,
        interview_id: UUID,
        user_id: UUID,
        statuses: tuple[str, ...],
        lease: timedelta,
        question_number: int | None = None,
    ) -> Interview | None:
        """
        Takes the interview's lease if it's in one of `statuses` and nobody holds a live lease.
        One conditional UPDATE: of two requests at the same moment, only one gets the row.
        """
        conditions = [
            Interview.id == interview_id,
            Interview.user_id == user_id,
            Interview.status.in_(statuses),
            or_(Interview.lease_until.is_(None), Interview.lease_until < func.now()),
        ]
        if question_number is not None:
            conditions.append(Interview.current_number == question_number)
        async with self._database.session() as session:
            interview = await session.scalar(
                update(Interview)
                .where(*conditions)
                .values(lease_id=uuid.uuid4(), lease_until=func.now() + lease)
                .returning(Interview)
            )
            await session.commit()
            return interview

    async def release(self, interview: Interview) -> None:
        async with self._database.session() as session:
            await session.execute(
                update(Interview)
                .where(
                    Interview.id == interview.id,
                    Interview.lease_id == interview.lease_id,
                )
                .values(lease_id=None, lease_until=None)
            )
            await session.commit()

    # --- step results; each write is fenced by lease_id ---

    async def save_plan(self, interview: Interview, plan: dict[str, Any]) -> None:
        async with self._database.session() as session:
            await self._fenced(session, interview, plan=plan)
            await session.commit()

    async def add_question(
        self, interview: Interview, number: int, question: str
    ) -> None:
        async with self._database.session() as session:
            await self._fenced(
                session,
                interview,
                Interview.status == "ready_for_question",
                Interview.current_number == number - 1,
                status="awaiting_answer",
                current_number=number,
            )
            await session.execute(
                insert(InterviewTurn).values(
                    interview_id=interview.id, number=number, question=question
                )
            )
            await session.commit()

    async def save_evaluation(
        self,
        interview: Interview,
        number: int,
        answer: str,
        evaluation: dict[str, Any],
        score: int,
        next_status: str,
    ) -> None:
        async with self._database.session() as session:
            await self._fenced(
                session,
                interview,
                Interview.status == "awaiting_answer",
                Interview.current_number == number,
                status=next_status,
            )
            await session.execute(
                update(InterviewTurn)
                .where(
                    InterviewTurn.interview_id == interview.id,
                    InterviewTurn.number == number,
                )
                .values(
                    answer=answer,
                    evaluation=evaluation,
                    score=score,
                    answered_at=func.now(),
                )
            )
            await session.commit()

    async def complete(
        self, interview: Interview, summary: dict[str, Any], overall_score: float
    ) -> None:
        async with self._database.session() as session:
            await self._fenced(
                session,
                interview,
                Interview.status == "ready_for_summary",
                status="completed",
                summary=summary,
                overall_score=overall_score,
                completed_at=func.now(),
            )
            await session.commit()

    async def _fenced(
        self,
        session: AsyncSession,
        interview: Interview,
        *conditions: Any,
        **values: Any,
    ) -> None:
        """
        Updates the interview only while this step still holds the lease (and the extra
        conditions hold). Matching nothing means another request took over: LeaseLostError,
        and the caller's transaction is rolled back.
        """
        updated = await session.scalar(
            update(Interview)
            .where(
                Interview.id == interview.id,
                Interview.lease_id == interview.lease_id,
                *conditions,
            )
            .values(**values)
            .returning(Interview.id)
        )
        if updated is None:
            raise LeaseLostError("fenced write matched nothing")
