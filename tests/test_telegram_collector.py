import asyncio
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.collector.telegram_client import TelegramCollector
from app.config import Settings


class FakeClient:
    def __init__(self, messages_by_source):
        self.messages_by_source = messages_by_source
        self.connected = False

    async def connect(self):
        self.connected = True

    async def disconnect(self):
        self.connected = False

    async def is_user_authorized(self):
        return True

    async def get_entity(self, source):
        messages = self.messages_by_source[source]
        if isinstance(messages, Exception):
            raise messages
        return SimpleNamespace(id=abs(hash(source)) % 1_000_000, source=source)

    async def iter_messages(self, entity):
        for message in self.messages_by_source[entity.source]:
            yield message


def settings(source_chats):
    return SimpleNamespace(
        source_chats=source_chats,
        telethon_session_name="unused",
        telegram_api_id=1,
        telegram_api_hash=SecretStr("hash"),
    )


def message(message_id, date, text="Есть АИ-95"):
    return SimpleNamespace(id=message_id, date=date, raw_text=text, media=None)


def test_collector_skips_one_unavailable_source(monkeypatch, caplog) -> None:
    end = datetime(2026, 12, 4, 16, tzinfo=UTC)
    client = FakeClient(
        {
            -1004312672249: ValueError("renamed"),
            "benzin156ru": [message(7, end - timedelta(minutes=5))],
        }
    )
    monkeypatch.setattr("app.collector.telegram_client.create_telegram_client", lambda _settings: client)

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(TelegramCollector(settings([-1004312672249, "benzin156ru"])).collect_since(end - timedelta(minutes=30), end))

    assert [item.source_message_id for item in result] == [7]
    assert result[0].source_name == "benzin156ru"
    assert "telegram#1 unavailable; skipped (ValueError)" in caplog.text
    assert "renamed" not in caplog.text
    assert not client.connected


def test_collector_fails_when_all_sources_are_unavailable(monkeypatch) -> None:
    end = datetime(2026, 12, 4, 16, tzinfo=UTC)
    client = FakeClient({-1004312672249: ValueError("gone"), "benzin156ru": RuntimeError("private")})
    monkeypatch.setattr("app.collector.telegram_client.create_telegram_client", lambda _settings: client)

    with pytest.raises(RuntimeError, match="all Telegram sources are unavailable"):
        asyncio.run(TelegramCollector(settings([-1004312672249, "benzin156ru"])).collect_since(end - timedelta(minutes=30), end))
    assert not client.connected


def test_settings_parse_pinned_source_and_target_ids() -> None:
    configured = Settings(
        telegram_api_id=1,
        telegram_api_hash="hash",
        source_chats="-1004312672249,@benzin156ru",
        target_channel="-1002318867305",
        gemini_api_key="gemini",
    )

    assert configured.source_chats == [-1004312672249, "benzin156ru"]
    assert configured.target_channel == -1002318867305
