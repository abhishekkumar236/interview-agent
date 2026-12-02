from collections.abc import Generator
from contextlib import contextmanager

import openai

from ai_agent.llm.provider import (
    LLMError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUnavailableError,
)


@contextmanager
def translated_openai_errors() -> Generator[None]:
    """
    Turns openai SDK errors into our LLM errors, so nothing outside llm/ sees the SDK.
    with translated_openai_errors(): await client.embeddings.create(...)
    # an HTTP 429 from the provider -> raises LLMRateLimitedError
    """
    try:
        yield
    # Order matters: APITimeoutError is a subclass of APIConnectionError.
    except openai.APITimeoutError as exc:
        raise LLMTimeoutError("model call timed out") from exc
    except openai.RateLimitError as exc:
        raise LLMRateLimitedError("provider rate limit hit") from exc
    except (openai.APIConnectionError, openai.InternalServerError) as exc:
        raise LLMUnavailableError("provider unreachable or failing") from exc
    except openai.APIStatusError as exc:
        raise LLMError(
            f"provider rejected the request with status {exc.status_code}"
        ) from exc
