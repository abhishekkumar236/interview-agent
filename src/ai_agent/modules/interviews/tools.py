from uuid import UUID

from pydantic import BaseModel, Field

from ai_agent.agent.tools import Tool, ToolError
from ai_agent.modules.documents import (
    DocumentNotFoundError,
    DocumentNotReadyError,
    DocumentReader,
)

_RESULTS_PER_SEARCH = 3


class SearchArgs(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=300,
        description="What to look for, in a few words, e.g. 'team size managed'.",
    )


class SearchResults(BaseModel):
    results: list[str]  # the closest passages, best first


class SearchDocumentTool(Tool[SearchArgs]):
    """
    Semantic search in one of the interview's documents (agentic RAG: the model decides
    when to search and what for). Bound to one user and one document, so the model can
    never reach anyone else's data, whatever it asks.
    """

    args_model = SearchArgs

    def __init__(
        self,
        name: str,
        description: str,
        reader: DocumentReader,
        user_id: UUID,
        document_id: UUID | None,
    ) -> None:
        self.name = name
        self.description = description
        self._reader = reader
        self._user_id = user_id
        self._document_id = document_id

    async def run(self, args: SearchArgs) -> BaseModel:
        if self._document_id is None:
            return ToolError(error="this document was deleted")
        try:
            matches = await self._reader.search(
                self._user_id, self._document_id, args.query, _RESULTS_PER_SEARCH
            )
        except (DocumentNotFoundError, DocumentNotReadyError):
            return ToolError(error="this document is no longer available")
        return SearchResults(results=[match.text for match in matches])


def interview_tools(
    reader: DocumentReader,
    user_id: UUID,
    resume_id: UUID | None,
    job_description_id: UUID | None,
) -> list[Tool[SearchArgs]]:
    return [
        SearchDocumentTool(
            "search_resume",
            "Search the candidate's resume for facts: jobs, projects, skills, results.",
            reader,
            user_id,
            resume_id,
        ),
        SearchDocumentTool(
            "search_job_description",
            "Search the job description for requirements and responsibilities.",
            reader,
            user_id,
            job_description_id,
        ),
    ]
