from datetime import datetime
from typing import ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Focus = Literal["mixed", "behavioral", "role_specific"]
Status = Literal[
    "ready_for_question", "awaiting_answer", "ready_for_summary", "completed"
]

ANSWER_MAX_CHARS = 5000  # about 10 minutes of speaking

# --- requests ---


class CreateInterviewRequest(BaseModel):
    resume_id: UUID
    job_description_id: UUID
    question_count: int = Field(default=5, ge=3, le=10)
    # behavioral = past experience; role_specific = the skills this job needs.
    focus: Focus = "mixed"


class AnswerRequest(BaseModel):
    # Which question this answers. Retrying an answer that was already accepted
    # gets 409, not a second score.
    question_number: int = Field(ge=1, le=10)
    answer: str = Field(min_length=1, max_length=ANSWER_MAX_CHARS)


# --- what the model must return (JSON Schema sent with the request, validated after) ---


class PlanItem(BaseModel):
    topic: str = Field(description="What this question explores, in a few words.")
    reason: str = Field(
        description="Why: the line of the job description or resume it comes from."
    )
    kind: Literal["behavioral", "role_specific"]


class InterviewPlan(BaseModel):
    items: list[PlanItem] = Field(min_length=1, max_length=10)


class Evaluation(BaseModel):
    score: int = Field(
        ge=1, le=5, description="1-5, using the rubric's meaning of each number."
    )
    strengths: list[str] = Field(min_length=1, max_length=3)
    improvements: list[str] = Field(min_length=1, max_length=3)
    stronger_answer: str = Field(
        description="A short sketch (2-4 sentences) of what a stronger answer would include."
    )


class SummaryText(BaseModel):
    """What the model writes at the end. The overall score is computed by us, not the model."""

    summary: str = Field(description="3-5 sentences on how the interview went.")
    top_strengths: list[str] = Field(min_length=1, max_length=3)
    focus_areas: list[str] = Field(min_length=1, max_length=3)


class InterviewSummary(SummaryText):
    overall_score: float  # mean of the answer scores, 1 decimal


# --- responses ---


class TurnResponse(BaseModel):
    number: int
    question: str
    answer: str | None
    evaluation: Evaluation | None
    asked_at: datetime
    answered_at: datetime | None


class InterviewListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: Status
    focus: Focus
    question_count: int
    current_number: int  # questions asked so far
    overall_score: float | None
    resume_id: UUID | None  # None if the document was deleted later
    job_description_id: UUID | None
    created_at: datetime
    completed_at: datetime | None


class InterviewResponse(InterviewListItem):
    summary: InterviewSummary | None
    turns: list[TurnResponse]


class InterviewListResponse(BaseModel):
    items: list[InterviewListItem]
    limit: int
    offset: int
    has_more: bool


# --- events streamed by /continue and /answers (SSE `event:` name = `name`) ---


class StatusEvent(BaseModel):
    """Progress, so the client can show "Planning..." or "Searching your resume..."."""

    name: ClassVar[str] = "status"
    stage: Literal["planning", "searching", "transcribing", "evaluating", "summarising"]
    tool: str | None = None


class TokenEvent(BaseModel):
    """A piece of the question as it's written. The `question` event that follows has the final text."""

    name: ClassVar[str] = "token"
    text: str


class TranscriptEvent(BaseModel):
    """What we heard in a spoken answer; this text is then evaluated as the answer."""

    name: ClassVar[str] = "transcript"
    number: int
    text: str


class QuestionEvent(BaseModel):
    name: ClassVar[str] = "question"
    number: int
    total: int
    text: str


class EvaluationEvent(Evaluation):
    name: ClassVar[str] = "evaluation"
    number: int


class SummaryEvent(InterviewSummary):
    name: ClassVar[str] = "summary"


InterviewEvent = (
    StatusEvent
    | TokenEvent
    | QuestionEvent
    | EvaluationEvent
    | SummaryEvent
    | TranscriptEvent
)
