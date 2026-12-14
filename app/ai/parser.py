import json
import logging

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.ai.prompt import SYSTEM_PROMPT
from app.ai.schema import BatchInput, BatchParseResult, ParseResult
from app.services.retry import is_transient_gemini_error, retry_async

logger = logging.getLogger(__name__)


class FuelAIParser:
    def __init__(self, api_key: str, model: str, fallback_models: list[str] | None = None) -> None:
        self.client = genai.Client(api_key=api_key)
        self.models = tuple(dict.fromkeys([model, *(fallback_models or [])]))

    async def parse(self, text: str) -> ParseResult:
        """Classifies one message for local diagnostics."""
        return await self._generate(text, ParseResult)

    async def parse_batch(self, messages: list[BatchInput]) -> BatchParseResult:
        """Classifies one non-empty batch, with bounded retries and model failover."""
        if not messages:
            return BatchParseResult(results=[])
        return await self._generate(
            json.dumps([item.model_dump(mode="json") for item in messages], ensure_ascii=False),
            BatchParseResult,
        )

    async def _generate(self, contents: str, schema: type[ParseResult] | type[BatchParseResult]):
        for index, model in enumerate(self.models):
            async def request(selected_model: str = model):
                response = await self.client.aio.models.generate_content(
                    model=selected_model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        response_schema=schema,
                    ),
                )
                return _parse_response(response, schema)

            try:
                response = await retry_async(
                    request,
                    is_retryable=lambda exc: isinstance(exc, ValidationError) or is_transient_gemini_error(exc),
                    operation_name=f"Gemini request ({model})",
                )
            except Exception as exc:
                retryable = isinstance(exc, ValidationError) or is_transient_gemini_error(exc)
                if not retryable or index == len(self.models) - 1:
                    if isinstance(exc, ValidationError):
                        raise RuntimeError("Gemini returned invalid structured output after bounded retries") from None
                    raise
                logger.warning("Gemini model %s unavailable after retries; trying fallback model", model)
                continue
            return response
        raise RuntimeError("no Gemini models configured")


def _parse_response(response, schema: type[ParseResult] | type[BatchParseResult]):
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        return schema.model_validate(parsed)
    if not response.text:
        raise RuntimeError("Gemini returned no structured output")
    return schema.model_validate_json(response.text)
