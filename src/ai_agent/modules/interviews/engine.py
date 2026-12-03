import logging
from collections.abc import AsyncGenerator
from statistics import mean

from ai_agent.agent.loop import (
    Agent,
    AgentFinished,
    InvalidStructuredOutputError,
    ToolStarted,
)
from ai_agent.agent.tools import Toolbox
from ai_agent.llm.provider import LLMError, LLMProvider, TextDelta
from ai_agent.llm.transcription import Transcriber
from ai_agent.modules.documents import DocumentNotFoundError, DocumentReader
from ai_agent.modules.interviews.errors import AnswerTooLongError, NoSpeechError
from ai_agent.modules.interviews.models import Interview
from ai_agent.modules.interviews.prompts import InterviewPrompts
from ai_agent.modules.interviews.schemas import (
    ANSWER_MAX_CHARS,
    Evaluation,
    EvaluationEvent,
    InterviewEvent,
    InterviewPlan,
    InterviewSummary,
    QuestionEvent,
    StatusEvent,
    SummaryEvent,
    SummaryText,
    TokenEvent,
    TranscriptEvent,
)
from ai_agent.modules.interviews.store import InterviewStore
from ai_agent.modules.interviews.tools import interview_tools

logger = logging.getLogger(__name__)


class InterviewEngine:
    """
    The interview workflow. The server decides what happens next (plan, ask, evaluate,
    summarise); the model only does the language work inside each step:

    - plan:      one structured call with the full resume and job description
    - ask:       an agent with search tools, streamed (agentic RAG)
    - evaluate:  an agent with search tools, returning validated JSON
    - summarise: one structured call; the overall score is computed here, not by the model

    Every result is saved before the next step starts, so a failure (or a disconnect)
    loses at most the step in progress, and /continue picks up from there.
    """

    def __init__(
        self,
        store: InterviewStore,
        provider: LLMProvider,
        reader: DocumentReader,
        transcriber: Transcriber,
        prompts: InterviewPrompts,
        max_steps: int,
    ) -> None:
        self._store = store
        self._provider = provider
        self._reader = reader
        self._transcriber = transcriber
        self._prompts = prompts
        self._max_steps = max_steps

    async def continue_interview(
        self, interview: Interview
    ) -> AsyncGenerator[InterviewEvent, None]:
        """
        Runs whatever is due. Safe to repeat: if a question is already waiting for an answer
        (or the interview is finished), it's sent again without calling the model.
        """
        if interview.status == "awaiting_answer":
            turns = await self._store.turns(interview.id)
            last = turns[-1]
            yield QuestionEvent(
                number=last.number, total=interview.question_count, text=last.question
            )
            return
        if interview.status == "completed":
            yield SummaryEvent.model_validate(interview.summary)
            return
        async for event in self._next_step(interview):
            yield event

    async def submit_answer(
        self, interview: Interview, number: int, answer: str, spoken: bool = False
    ) -> AsyncGenerator[InterviewEvent, None]:
        """Evaluates the answer, saves it, then runs the next step (question or summary)."""
        turns = await self._store.turns(interview.id)
        turn = turns[number - 1]
        item = self._plan(interview).items[number - 1]

        yield StatusEvent(stage="evaluating")
        evaluation = await self._tool_agent(interview).run_structured(
            self._prompts.evaluate(
                interview.candidate, item, turn.question, answer, spoken=spoken
            ),
            Evaluation,
        )
        last = number == interview.question_count
        next_status = "ready_for_summary" if last else "ready_for_question"
        await self._store.save_evaluation(
            interview,
            number,
            answer,
            evaluation.model_dump(),
            evaluation.score,
            next_status,
        )
        interview.status = next_status
        yield EvaluationEvent(number=number, **evaluation.model_dump())

        async for event in self._next_step(interview):
            yield event

    async def submit_audio_answer(
        self, interview: Interview, number: int, wav_audio: bytes
    ) -> AsyncGenerator[InterviewEvent, None]:
        """
        A spoken answer: transcribe it, show what we heard, then the same steps as a typed
        answer. The audio is only passed to the transcriber; it is never stored or logged.
        """
        yield StatusEvent(stage="transcribing")
        turns = await self._store.turns(interview.id)
        question = turns[number - 1].question
        text = await self._transcriber.transcribe(wav_audio, context=question)
        if not text:
            raise NoSpeechError("empty transcript")
        if len(text) > ANSWER_MAX_CHARS:
            raise AnswerTooLongError(f"{len(text)} characters")
        yield TranscriptEvent(number=number, text=text)
        async for event in self.submit_answer(interview, number, text, spoken=True):
            yield event

    async def _next_step(
        self, interview: Interview
    ) -> AsyncGenerator[InterviewEvent, None]:
        if interview.status == "ready_for_summary":
            async for event in self._summarise(interview):
                yield event
        else:
            async for event in self._ask(interview):
                yield event

    async def _ask(self, interview: Interview) -> AsyncGenerator[InterviewEvent, None]:
        if interview.plan is None:
            yield StatusEvent(stage="planning")
            await self._make_plan(interview)
        number = interview.current_number + 1
        item = self._plan(interview).items[number - 1]
        turns = await self._store.turns(interview.id)

        question = ""
        messages = self._prompts.ask(
            interview.candidate, item, number, interview.question_count, turns
        )
        async for event in self._tool_agent(interview).stream_text(messages):
            if isinstance(event, TextDelta):
                yield TokenEvent(text=event.text)
            elif isinstance(event, ToolStarted):
                yield StatusEvent(stage="searching", tool=event.name)
            elif isinstance(event, AgentFinished):
                question = event.text.strip()
        if not question:
            raise LLMError("model wrote an empty question")

        await self._store.add_question(interview, number, question)
        interview.current_number = number
        interview.status = "awaiting_answer"
        yield QuestionEvent(
            number=number, total=interview.question_count, text=question
        )

    async def _summarise(
        self, interview: Interview
    ) -> AsyncGenerator[InterviewEvent, None]:
        yield StatusEvent(stage="summarising")
        turns = await self._store.turns(interview.id)
        text = await self._plain_agent().run_structured(
            self._prompts.summary(interview.candidate, turns), SummaryText
        )
        # Arithmetic is ours, not the model's: the overall score is the mean of the scores.
        overall = round(mean(turn.score or 0 for turn in turns), 1)
        summary = InterviewSummary(**text.model_dump(), overall_score=overall)
        await self._store.complete(interview, summary.model_dump(), overall)
        yield SummaryEvent(**summary.model_dump())

    async def _make_plan(self, interview: Interview) -> None:
        if interview.resume_id is None or interview.job_description_id is None:
            raise DocumentNotFoundError("a document of this interview was deleted")
        resume = await self._reader.get_ready(interview.user_id, interview.resume_id)
        job = await self._reader.get_ready(
            interview.user_id, interview.job_description_id
        )

        plan = await self._plain_agent().run_structured(
            self._prompts.plan(
                interview.candidate,
                resume.text,
                job.title,
                job.text,
                interview.focus,
                interview.question_count,
            ),
            InterviewPlan,
        )
        if len(plan.items) < interview.question_count:
            raise InvalidStructuredOutputError(
                f"plan has {len(plan.items)} items, needs {interview.question_count}"
            )
        plan = InterviewPlan(items=plan.items[: interview.question_count])
        await self._store.save_plan(interview, plan.model_dump())
        interview.plan = plan.model_dump()

    def _plan(self, interview: Interview) -> InterviewPlan:
        # JSON read from the database is validated like any other input.
        return InterviewPlan.model_validate(interview.plan)

    def _tool_agent(self, interview: Interview) -> Agent:
        tools = interview_tools(
            self._reader,
            interview.user_id,
            interview.resume_id,
            interview.job_description_id,
        )
        return Agent(self._provider, Toolbox(list(tools)), self._max_steps)

    def _plain_agent(self) -> Agent:
        return Agent(self._provider, Toolbox([]), self._max_steps)
