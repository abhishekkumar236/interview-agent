import asyncio
import json
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from fakes import (
    FakeTranscriber,
    ScriptedProvider,
    json_reply,
    make_wav,
    text,
    tool_calls,
)
from fastapi import FastAPI
from helpers import (
    bearer,
    create_account,
    parse_events,
    query_row,
    query_value,
    run_sql,
)
from httpx import AsyncClient

from ai_agent.core.config import get_settings
from ai_agent.llm.provider import LLMTimeoutError
from ai_agent.modules.documents.processor import DocumentProcessor
from ai_agent.modules.interviews.errors import LeaseLostError
from ai_agent.modules.interviews.schemas import (
    Evaluation,
    InterviewPlan,
    PlanItem,
    SummaryText,
)
from ai_agent.modules.interviews.store import InterviewStore

RESUME = (
    "Experience. Sales lead at Acme for 4 years. Led a team of 6 and grew revenue 40%.\n\n"
    "Education. B.Com from Delhi University."
)
JOB = "Sales Manager at a fintech. Lead a team of 8. Must have B2B SaaS sales and CRM skills."
Q1 = "What did you sell at Acme?"
Q2 = "How did you grow revenue by 40%?"
Q3 = "How would you lead a team of 8 here?"
STEP = ("ready_for_question", "ready_for_summary")
LEASE = timedelta(seconds=60)


def plan(count: int = 3) -> InterviewPlan:
    return InterviewPlan(
        items=[
            PlanItem(topic=f"topic {i}", reason=f"reason {i}", kind="behavioral")
            for i in range(1, count + 1)
        ]
    )


def evaluation(score: int) -> Evaluation:
    return Evaluation(
        score=score,
        strengths=["clear"],
        improvements=["add a result"],
        stronger_answer="Name the result.",
    )


SUMMARY = SummaryText(
    summary="Solid interview.", top_strengths=["clarity"], focus_areas=["results"]
)


class Session:
    """One signed-in user with a ready resume and job description."""

    def __init__(
        self, client: AsyncClient, headers: dict[str, str], resume: str, job: str
    ):
        self.client = client
        self.headers = headers
        self.resume_id = resume
        self.job_id = job

    async def create(self, question_count: int = 3, **extra: Any) -> Any:
        return await self.client.post(
            "/v1/interviews",
            json={
                "resume_id": self.resume_id,
                "job_description_id": self.job_id,
                "question_count": question_count,
                **extra,
            },
            headers=self.headers,
        )

    async def start(self, question_count: int = 3) -> str:
        response = await self.create(question_count)
        assert response.status_code == 201, response.text
        interview_id: str = response.json()["id"]
        return interview_id

    async def step(
        self, interview_id: str, answer: str | None = None, number: int = 1
    ) -> tuple[int, list[tuple[str, Any]]]:
        """POST /continue (no answer) or /answers; returns (status, parsed events)."""
        if answer is None:
            response = await self.client.post(
                f"/v1/interviews/{interview_id}/continue", headers=self.headers
            )
        else:
            response = await self.client.post(
                f"/v1/interviews/{interview_id}/answers",
                json={"question_number": number, "answer": answer},
                headers=self.headers,
            )
        if response.status_code != 200:
            return response.status_code, [("problem", response.json())]
        return 200, parse_events(response.text)

    async def get(self, interview_id: str) -> Any:
        return (
            await self.client.get(
                f"/v1/interviews/{interview_id}", headers=self.headers
            )
        ).json()


async def add_document(
    client: AsyncClient, headers: dict[str, str], kind: str, content: str
) -> str:
    response = await client.post(
        "/v1/documents/text",
        json={
            "kind": kind,
            "title": "Sales Manager" if kind != "resume" else "CV",
            "text": content,
        },
        headers=headers,
    )
    assert response.status_code == 202, response.text
    document_id: str = response.json()["id"]
    return document_id


async def new_session(
    client: AsyncClient, processor: DocumentProcessor, email: str = "asha@example.com"
) -> Session:
    headers = bearer(await create_account(client, email))
    resume = await add_document(client, headers, "resume", RESUME)
    job = await add_document(client, headers, "job_description", JOB)
    while await processor.process_next():
        pass
    return Session(client, headers, resume, job)


@pytest.fixture
async def session(client: AsyncClient, processor: DocumentProcessor) -> Session:
    return await new_session(client, processor)


def names(events: list[tuple[str, Any]]) -> list[str]:
    """Event names, with runs of `token` collapsed into one."""
    collapsed: list[str] = []
    for name, _ in events:
        if not (name == "token" and collapsed and collapsed[-1] == "token"):
            collapsed.append(name)
    return collapsed


def data(events: list[tuple[str, Any]], name: str) -> Any:
    return next(payload for event, payload in events if event == name)


# --- create ---


async def test_create_needs_sign_in(client: AsyncClient) -> None:
    response = await client.post("/v1/interviews", json={})

    assert response.status_code == 401


async def test_create_starts_an_interview_waiting_for_its_first_question(
    session: Session,
) -> None:
    response = await session.create(question_count=4, focus="behavioral")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "ready_for_question"
    assert body["focus"] == "behavioral"
    assert body["question_count"] == 4
    assert body["current_number"] == 0
    assert body["turns"] == []
    assert body["summary"] is None


@pytest.mark.parametrize("count", [2, 11])
async def test_create_rejects_question_counts_outside_3_to_10(
    session: Session, count: int
) -> None:
    assert (await session.create(question_count=count)).status_code == 422


async def test_create_rejects_documents_of_the_wrong_kind(session: Session) -> None:
    session.resume_id, session.job_id = session.job_id, session.resume_id

    response = await session.create()

    assert response.status_code == 422
    assert response.json()["code"] == "wrong_document_kind"


async def test_create_rejects_a_document_that_is_not_ready(
    session: Session, client: AsyncClient
) -> None:
    session.resume_id = await add_document(client, session.headers, "resume", "new CV")

    response = await session.create()

    assert response.status_code == 409
    assert response.json()["code"] == "document_not_ready"


async def test_create_rejects_someone_elses_documents(
    session: Session, client: AsyncClient, processor: DocumentProcessor
) -> None:
    other = await new_session(client, processor, "ravi@example.com")
    session.resume_id = other.resume_id

    response = await session.create()

    assert response.status_code == 404
    assert response.json()["code"] == "document_not_found"


# --- the whole interview ---


async def test_full_interview_plan_questions_evaluations_and_summary(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start(question_count=3)

    model.replies += [json_reply(plan(3)), text(Q1)]
    status, first = await session.step(interview_id)
    assert status == 200
    assert names(first) == ["status", "token", "question", "done"]
    assert data(first, "status") == {"stage": "planning", "tool": None}
    assert data(first, "question") == {"number": 1, "total": 3, "text": Q1}
    assert "".join(p["text"] for e, p in first if e == "token") == Q1

    model.replies += [json_reply(evaluation(4)), text(Q2)]
    _, second = await session.step(interview_id, "I sold CRM software.", number=1)
    assert names(second) == ["status", "evaluation", "token", "question", "done"]
    assert data(second, "evaluation")["score"] == 4
    assert data(second, "evaluation")["number"] == 1
    assert data(second, "question")["number"] == 2

    model.replies += [json_reply(evaluation(2)), text(Q3)]
    await session.step(interview_id, "We just worked hard.", number=2)

    model.replies += [json_reply(evaluation(3)), json_reply(SUMMARY)]
    _, last = await session.step(interview_id, "Weekly coaching.", number=3)
    assert names(last) == ["status", "evaluation", "status", "summary", "done"]
    assert data(last, "summary") == {
        "summary": "Solid interview.",
        "top_strengths": ["clarity"],
        "focus_areas": ["results"],
        "overall_score": 3.0,  # (4 + 2 + 3) / 3, computed by us
    }

    final = await session.get(interview_id)
    assert final["status"] == "completed"
    assert final["overall_score"] == 3.0
    assert [t["question"] for t in final["turns"]] == [Q1, Q2, Q3]
    assert [t["evaluation"]["score"] for t in final["turns"]] == [4, 2, 3]
    assert final["turns"][0]["answer"] == "I sold CRM software."
    assert await query_value(app, "SELECT lease_id FROM interviews") is None


async def test_each_step_sends_the_right_request_to_the_model(
    session: Session, model: ScriptedProvider, client: AsyncClient
) -> None:
    await client.put(
        "/v1/profile",
        json={
            "full_name": "Asha",
            "target_role": "Sales Manager",
            "industry": "Fintech",
        },
        headers=session.headers,
    )
    interview_id = await session.start()
    model.replies += [
        json_reply(plan(3)),
        text(Q1),
        json_reply(evaluation(4)),
        text(Q2),
    ]

    await session.step(interview_id)
    await session.step(interview_id, "I sold CRM software.", number=1)

    planning, asking, evaluating, _ = model.calls
    # Plan: one structured call with the full documents, no tools.
    assert planning.output_type is InterviewPlan
    assert planning.tools == []
    assert "Target role: Sales Manager." in planning.messages[1].content
    assert "<resume>\n" + RESUME + "\n</resume>" in planning.messages[1].content
    assert JOB in planning.messages[1].content
    # Ask: streamed, with the two search tools.
    assert asking.streamed
    assert asking.tools == ["search_resume", "search_job_description"]
    assert "topic 1" in asking.messages[0].content
    # Evaluate: structured, with tools, the answer fenced as data.
    assert evaluating.output_type is Evaluation
    assert evaluating.tools == ["search_resume", "search_job_description"]
    assert "<answer>\nI sold CRM software.\n</answer>" in evaluating.messages[1].content


async def test_the_interviewer_can_search_the_resume_while_asking(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [
        json_reply(plan(3)),
        tool_calls(("search_resume", '{"query": "team size revenue"}')),
        text("You led a team of 6 at Acme. How did you coach them?"),
    ]

    _, events = await session.step(interview_id)

    assert ("status", {"stage": "searching", "tool": "search_resume"}) in events
    tool_result = json.loads(model.calls[2].messages[-1].content)
    assert any("team of 6" in passage for passage in tool_result["results"])
    assert data(events, "question")["text"].startswith("You led a team of 6")


# --- safe to repeat ---


async def test_continue_while_a_question_waits_resends_it_without_the_model(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)

    _, again = await session.step(interview_id)

    assert names(again) == ["question", "done"]
    assert data(again, "question")["text"] == Q1
    assert len(model.calls) == 2  # plan + question; the repeat made no call


async def test_continue_after_the_end_resends_the_summary(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)
    for number in (1, 2, 3):
        model.replies += [json_reply(evaluation(5))]
        model.replies += (
            [text(f"Q{number + 1}")] if number < 3 else [json_reply(SUMMARY)]
        )
        await session.step(interview_id, "an answer", number=number)
    calls = len(model.calls)

    _, again = await session.step(interview_id)

    assert names(again) == ["summary", "done"]
    assert data(again, "summary")["overall_score"] == 5.0
    assert len(model.calls) == calls


async def test_an_answer_sent_twice_is_scored_once(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [
        json_reply(plan(3)),
        text(Q1),
        json_reply(evaluation(4)),
        text(Q2),
    ]
    await session.step(interview_id)
    await session.step(interview_id, "my answer", number=1)

    status, problem = await session.step(interview_id, "my answer", number=1)

    assert status == 409
    assert problem[0][1]["code"] == "question_mismatch"


async def test_an_answer_before_any_question_is_rejected(session: Session) -> None:
    interview_id = await session.start()

    status, problem = await session.step(interview_id, "too early", number=1)

    assert status == 409
    assert problem[0][1]["code"] == "not_awaiting_answer"


@pytest.mark.parametrize(
    "body",
    [
        {"question_number": 1, "answer": ""},
        {"question_number": 1, "answer": "a" * 5001},
        {"question_number": 0, "answer": "hi"},
    ],
)
async def test_answers_are_validated(session: Session, body: dict[str, Any]) -> None:
    interview_id = await session.start()

    response = await session.client.post(
        f"/v1/interviews/{interview_id}/answers", json=body, headers=session.headers
    )

    assert response.status_code == 422


# --- failures: nothing half-done is saved, and the step can be retried ---


async def test_model_failure_while_evaluating_keeps_the_question_waiting(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1), LLMTimeoutError("slow")]
    await session.step(interview_id)

    _, failed = await session.step(interview_id, "my answer", number=1)

    assert names(failed) == ["status", "error"]
    assert data(failed, "error")["code"] == "llm_timeout"
    assert await query_row(
        app, "SELECT status, current_number, lease_id FROM interviews"
    ) == ("awaiting_answer", 1, None)
    assert await query_value(app, "SELECT answer FROM interview_turns") is None

    model.replies += [json_reply(evaluation(4)), text(Q2)]
    _, retried = await session.step(interview_id, "my answer", number=1)
    assert data(retried, "question")["number"] == 2


async def test_model_failure_on_the_next_question_keeps_the_saved_evaluation(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [
        json_reply(plan(3)),
        text(Q1),
        json_reply(evaluation(4)),
        LLMTimeoutError("slow"),
    ]
    await session.step(interview_id)

    _, failed = await session.step(interview_id, "my answer", number=1)
    middle = await session.get(interview_id)

    assert names(failed) == ["status", "evaluation", "error"]
    assert middle["status"] == "ready_for_question"
    assert middle["turns"][0]["evaluation"]["score"] == 4

    model.replies += [text(Q2)]  # no new plan: it was saved in step 1
    _, resumed = await session.step(interview_id)
    assert data(resumed, "question") == {"number": 2, "total": 3, "text": Q2}


async def test_unusable_evaluation_json_is_an_error_and_nothing_is_saved(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1), text('{"score": 9}')]
    await session.step(interview_id)

    _, failed = await session.step(interview_id, "my answer", number=1)

    assert data(failed, "error")["code"] == "llm_invalid_output"
    assert await query_value(app, "SELECT score FROM interview_turns") is None


async def test_a_plan_with_too_few_questions_is_rejected_and_retried(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start(question_count=3)
    model.replies += [json_reply(plan(2))]

    _, failed = await session.step(interview_id)

    assert data(failed, "error")["code"] == "llm_invalid_output"
    assert await query_value(app, "SELECT plan FROM interviews") is None

    model.replies += [json_reply(plan(5)), text(Q1)]  # too many is fine: we keep 3
    _, retried = await session.step(interview_id)
    assert data(retried, "question")["total"] == 3
    stored = await query_value(app, "SELECT plan FROM interviews")
    assert len(stored["items"]) == 3


async def test_a_deleted_resume_makes_the_search_tool_report_it(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)
    await session.client.delete(
        f"/v1/documents/{session.resume_id}", headers=session.headers
    )
    model.replies += [
        tool_calls(("search_resume", '{"query": "team"}')),
        json_reply(evaluation(3)),
        text(Q2),
    ]

    _, events = await session.step(interview_id, "my answer", number=1)

    assert json.loads(model.calls[3].messages[-1].content) == {
        "error": "this document was deleted"
    }
    assert data(events, "question")["number"] == 2
    assert (await session.get(interview_id))["resume_id"] is None


# --- one step at a time ---


async def test_a_second_request_during_a_step_gets_409(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    model.gate = asyncio.Event()
    first = asyncio.create_task(session.step(interview_id))
    # Now the first request holds the lease, waiting on the model.
    await model.entered.wait()

    try:
        # With a timeout: if the lease didn't stop it, the second request would wait on
        # the model's gate too, and the test would hang instead of failing.
        second_status, second = await asyncio.wait_for(session.step(interview_id), 5)
    finally:
        model.gate.set()
    first_status, first_events = await first

    assert (second_status, second[0][1]["code"]) == (409, "interview_busy")
    assert first_status == 200
    assert data(first_events, "question")["text"] == Q1
    assert len(model.calls) == 2  # only one plan, one question
    assert await query_value(app, "SELECT lease_id FROM interviews") is None


async def test_a_lease_left_by_a_crashed_step_expires(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    await run_sql(
        app,
        "UPDATE interviews SET lease_id = gen_random_uuid(), lease_until = now() + interval '1 minute'",
    )

    busy, _ = await session.step(interview_id)
    await run_sql(
        app, "UPDATE interviews SET lease_until = now() - interval '1 second'"
    )
    model.replies += [json_reply(plan(3)), text(Q1)]
    after_expiry, events = await session.step(interview_id)

    assert busy == 409
    assert after_expiry == 200
    assert data(events, "question")["number"] == 1


# --- ownership, listing, deleting, limits ---


async def test_users_cannot_see_or_use_each_others_interviews(
    session: Session, client: AsyncClient, processor: DocumentProcessor
) -> None:
    interview_id = await session.start()
    ravi = await new_session(client, processor, "ravi@example.com")

    responses = [
        await client.get(f"/v1/interviews/{interview_id}", headers=ravi.headers),
        await client.post(
            f"/v1/interviews/{interview_id}/continue", headers=ravi.headers
        ),
        await client.post(
            f"/v1/interviews/{interview_id}/answers",
            json={"question_number": 1, "answer": "hi"},
            headers=ravi.headers,
        ),
        await client.delete(f"/v1/interviews/{interview_id}", headers=ravi.headers),
    ]

    assert [r.status_code for r in responses] == [404, 404, 404, 404]
    assert (await client.get("/v1/interviews", headers=ravi.headers)).json()[
        "items"
    ] == []
    assert (await session.get(interview_id))["id"] == interview_id


async def test_list_is_newest_first_and_paginated(session: Session) -> None:
    first = await session.start()
    second = await session.start()

    page = (
        await session.client.get(
            "/v1/interviews", params={"limit": 1}, headers=session.headers
        )
    ).json()
    rest = (
        await session.client.get(
            "/v1/interviews", params={"limit": 1, "offset": 1}, headers=session.headers
        )
    ).json()

    assert [i["id"] for i in page["items"]] == [second]
    assert page["has_more"] is True
    assert [i["id"] for i in rest["items"]] == [first]
    assert rest["has_more"] is False


async def test_delete_removes_the_interview_and_its_turns(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)

    first = await session.client.delete(
        f"/v1/interviews/{interview_id}", headers=session.headers
    )
    second = await session.client.delete(
        f"/v1/interviews/{interview_id}", headers=session.headers
    )

    assert (first.status_code, second.status_code) == (204, 404)
    assert await query_value(app, "SELECT count(*) FROM interview_turns") == 0


async def test_deleting_the_account_deletes_its_interviews(
    session: Session, model: ScriptedProvider, app: FastAPI
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)

    await run_sql(app, "DELETE FROM users")

    assert await query_value(app, "SELECT count(*) FROM interviews") == 0
    assert await query_value(app, "SELECT count(*) FROM interview_turns") == 0


async def test_interview_steps_have_their_own_rate_limit(
    session: Session, model: ScriptedProvider
) -> None:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    statuses = [(await session.step(interview_id))[0] for _ in range(11)]

    assert statuses == [200] * 10 + [429]  # the repeats replay, but still count


async def test_a_step_whose_lease_was_taken_over_cannot_save(
    session: Session, app: FastAPI
) -> None:
    interview_id = await session.start()
    store = InterviewStore(app.state.database)
    user_id = (await session.client.get("/v1/me", headers=session.headers)).json()["id"]
    slow = await store.claim(UUID(interview_id), UUID(user_id), STEP, LEASE)
    assert slow is not None
    await run_sql(
        app, "UPDATE interviews SET lease_until = now() - interval '1 second'"
    )
    fast = await store.claim(UUID(interview_id), UUID(user_id), STEP, LEASE)
    assert fast is not None

    with pytest.raises(LeaseLostError):
        await store.save_plan(slow, plan(3).model_dump())
    await store.save_plan(fast, plan(3).model_dump())

    assert await query_value(app, "SELECT plan IS NOT NULL FROM interviews")


# --- spoken answers ---


async def answer_by_voice(
    session: Session, interview_id: str, audio: bytes, number: int = 1
) -> tuple[int, list[tuple[str, Any]]]:
    response = await session.client.post(
        f"/v1/interviews/{interview_id}/answers/audio",
        data={"question_number": str(number)},
        files={"audio": ("answer.wav", audio, "audio/wav")},
        headers=session.headers,
    )
    if response.status_code != 200:
        return response.status_code, [("problem", response.json())]
    return 200, parse_events(response.text)


async def started_interview(session: Session, model: ScriptedProvider) -> str:
    interview_id = await session.start()
    model.replies += [json_reply(plan(3)), text(Q1)]
    await session.step(interview_id)
    return interview_id


async def test_a_spoken_answer_is_transcribed_then_evaluated_like_a_typed_one(
    session: Session, model: ScriptedProvider, transcriber: FakeTranscriber
) -> None:
    interview_id = await started_interview(session, model)
    audio = make_wav()
    model.replies += [json_reply(evaluation(4)), text(Q2)]

    status, events = await answer_by_voice(session, interview_id, audio)

    assert status == 200
    assert names(events) == [
        "status",
        "transcript",
        "status",
        "evaluation",
        "token",
        "question",
        "done",
    ]
    assert data(events, "status") == {"stage": "transcribing", "tool": None}
    assert data(events, "transcript") == {"number": 1, "text": transcriber.text}
    assert transcriber.received == [audio]
    # The question goes along as context, so names in it are spelled right.
    assert transcriber.contexts == [Q1]
    # The evaluator is told the answer was transcribed, so misheard words cost nothing.
    assert "transcribed automatically" in model.calls[-2].messages[0].content
    # The evaluator graded the transcript, fenced like any answer.
    assert (
        f"<answer>\n{transcriber.text}\n</answer>"
        in model.calls[-2].messages[1].content
    )
    saved = await session.get(interview_id)
    assert saved["turns"][0]["answer"] == transcriber.text


@pytest.mark.parametrize(
    ("audio", "code"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"0" * 64, "unsupported_audio"),
        (b"RIFF" + b"0" * 64, "unsupported_audio"),  # RIFF, but not WAVE
        (b"", "unsupported_audio"),
    ],
)
async def test_audio_that_isnt_wav_is_refused_before_anything_else(
    session: Session,
    model: ScriptedProvider,
    transcriber: FakeTranscriber,
    app: FastAPI,
    audio: bytes,
    code: str,
) -> None:
    interview_id = await started_interview(session, model)

    status, problem = await answer_by_voice(session, interview_id, audio)

    assert (status, problem[0][1]["code"]) == (415, code)
    assert transcriber.received == []
    assert await query_value(app, "SELECT lease_id FROM interviews") is None


async def test_a_recording_over_the_limit_is_refused(
    session: Session, model: ScriptedProvider, transcriber: FakeTranscriber
) -> None:
    interview_id = await started_interview(session, model)
    too_big = make_wav() + bytes(get_settings().audio_answer_max_bytes)

    status, problem = await answer_by_voice(session, interview_id, too_big)

    assert (status, problem[0][1]["code"]) == (413, "audio_too_large")
    assert transcriber.received == []


async def test_silence_tells_the_user_nothing_was_heard_and_keeps_the_question(
    session: Session,
    model: ScriptedProvider,
    transcriber: FakeTranscriber,
    app: FastAPI,
) -> None:
    interview_id = await started_interview(session, model)
    transcriber.text = ""

    _, events = await answer_by_voice(session, interview_id, make_wav())

    assert names(events) == ["status", "error"]
    assert data(events, "error")["code"] == "no_speech"
    assert await query_row(
        app, "SELECT status, current_number, lease_id FROM interviews"
    ) == ("awaiting_answer", 1, None)


async def test_a_transcript_over_the_answer_limit_is_rejected(
    session: Session, model: ScriptedProvider, transcriber: FakeTranscriber
) -> None:
    interview_id = await started_interview(session, model)
    transcriber.text = "word " * 1001  # 5005 characters

    _, events = await answer_by_voice(session, interview_id, make_wav())

    assert data(events, "error")["code"] == "answer_too_long"


async def test_a_transcription_failure_keeps_the_question_waiting(
    session: Session,
    model: ScriptedProvider,
    transcriber: FakeTranscriber,
    app: FastAPI,
) -> None:
    interview_id = await started_interview(session, model)
    transcriber.error = LLMTimeoutError("slow")

    _, events = await answer_by_voice(session, interview_id, make_wav())

    assert data(events, "error")["code"] == "llm_timeout"
    assert await query_value(app, "SELECT answer FROM interview_turns") is None
    assert await query_value(app, "SELECT lease_id FROM interviews") is None


async def test_a_spoken_answer_for_the_wrong_question_is_refused(
    session: Session, model: ScriptedProvider, transcriber: FakeTranscriber
) -> None:
    interview_id = await started_interview(session, model)

    status, problem = await answer_by_voice(session, interview_id, make_wav(), number=2)

    assert (status, problem[0][1]["code"]) == (409, "question_mismatch")
    assert transcriber.received == []


async def test_nobody_can_answer_someone_elses_interview_by_voice(
    session: Session,
    model: ScriptedProvider,
    client: AsyncClient,
    processor: DocumentProcessor,
    transcriber: FakeTranscriber,
) -> None:
    interview_id = await started_interview(session, model)
    ravi = await new_session(client, processor, "ravi@example.com")

    status, _ = await answer_by_voice(ravi, interview_id, make_wav())

    assert status == 404
    assert transcriber.received == []
