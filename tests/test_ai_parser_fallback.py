import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors as gemini_errors

from app.ai.parser import FuelAIParser
from app.ai.schema import BatchInput
from app.config import Settings


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = {model: list(values) for model, values in outcomes.items()}
        self.calls = []

    async def generate_content(self, *, model, **_kwargs):
        self.calls.append(model)
        outcome = self.outcomes[model].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def server_error():
    return gemini_errors.ServerError(503, {"error": {"code": 503, "message": "high demand"}})


def response():
    return SimpleNamespace(
        parsed={
            "results": [
                {
                    "source_message_id": 1,
                    "classification": "QUESTION",
                    "has_new_fuel_information": False,
                    "reports": [],
                }
            ]
        },
        text=None,
    )


def parser_with(fake_models):
    parser = FuelAIParser.__new__(FuelAIParser)
    parser.client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))
    parser.models = ("primary", "fallback-one", "fallback-two")
    return parser


def test_transient_primary_failure_uses_fallback(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.parser.retry_async", _retry_without_sleep)
    models = FakeModels({
        "primary": [server_error(), server_error(), server_error()],
        "fallback-one": [response()],
        "fallback-two": [],
    })

    result = asyncio.run(parser_with(models).parse_batch([BatchInput(source_message_id=1, message_date="2026-12-04T17:00:00Z", text="Где бензин?")]))

    assert result.results[0].classification == "QUESTION"
    assert models.calls == ["primary", "primary", "primary", "fallback-one"]


def test_non_transient_failure_does_not_change_model(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.parser.retry_async", _retry_without_sleep)
    error = ValueError("invalid structured request")
    models = FakeModels({"primary": [error], "fallback-one": [response()], "fallback-two": []})

    with pytest.raises(ValueError, match="invalid structured request"):
        asyncio.run(parser_with(models).parse_batch([BatchInput(source_message_id=1, message_date="2026-12-04T17:00:00Z", text="АИ-95 есть")]))

    assert models.calls == ["primary"]


async def _retry_without_sleep(operation, *, is_retryable, operation_name, **_kwargs):
    del operation_name
    for attempt in range(3):
        try:
            return await operation()
        except Exception as exc:
            if attempt == 2 or not is_retryable(exc):
                raise


def test_settings_parse_fallback_model_list() -> None:
    settings = Settings(
        telegram_api_id=1,
        telegram_api_hash="hash",
        gemini_api_key="key",
        gemini_fallback_models="one, two,one",
    )

    assert settings.gemini_fallback_models == ["one", "two", "one"]


def test_invalid_fact_retries_then_uses_valid_fallback(monkeypatch):
    monkeypatch.setattr("app.ai.parser.retry_async", _retry_without_sleep)
    invalid = SimpleNamespace(parsed={"results": [{"source_message_id": 1, "classification": "FACT", "has_new_fuel_information": True, "reports": []}]}, text=None)
    models = FakeModels({"primary": [invalid] * 3, "fallback-one": [response()], "fallback-two": []})
    result = asyncio.run(parser_with(models).parse_batch([BatchInput(source_message_id=1, message_date="2026-12-04T17:00:00Z", text="Где бензин?")]))
    assert result.results[0].classification == "QUESTION"
    assert models.calls == ["primary"] * 3 + ["fallback-one"]


def test_all_invalid_responses_fail_without_exposing_input(monkeypatch):
    monkeypatch.setattr("app.ai.parser.retry_async", _retry_without_sleep)
    invalid = SimpleNamespace(parsed={"results": [{"private": "sensitive"}]}, text=None)
    models = FakeModels({name: [invalid] * 3 for name in ("primary", "fallback-one", "fallback-two")})
    with pytest.raises(RuntimeError, match="invalid structured output") as error:
        asyncio.run(parser_with(models).parse_batch([BatchInput(source_message_id=1, message_date="2026-12-04T17:00:00Z", text="Где бензин?")]))
    assert "sensitive" not in str(error.value)
    assert len(models.calls) == 9
