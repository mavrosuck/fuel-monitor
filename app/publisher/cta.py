import os

from aiogram.types import MessageEntity

from app.services.formatter import FormattedSummary
from app.services.message_limits import utf16_length

MAX_CHANNEL_URL = "https://max.ru/join/oiHMRFAic1yM-C651OeC1giEOEcAdEnoM4gsbLUS9xI"
TELEGRAM_CHANNEL_URL = "https://t.me/+fbRdFGKMAPkxZTVi"

CTA_TITLE = "ВСЯ АКТУАЛЬНАЯ ИНФОРМАЦИЯ ПО ТОПЛИВУ 👇"
MAX_LABEL = "МЫ В МАКС"
TELEGRAM_LABEL = "МЫ В ТГ"


def _utf16_length(value: str) -> int:
    return utf16_length(value)


def _utf16_offset(value: str, offset: int) -> int:
    return _utf16_length(value[:offset])


def with_cta(summary: str | FormattedSummary) -> tuple[str, list[MessageEntity]]:
    """Appends fixed CTA entities without applying a parse mode to the message."""
    summary_text = summary.text if isinstance(summary, FormattedSummary) else summary
    summary_entities = []
    if isinstance(summary, FormattedSummary):
        summary_entities = [
            MessageEntity(
                type=style.type,
                offset=_utf16_offset(summary.text, style.offset),
                length=_utf16_length(summary.text[style.offset : style.offset + style.length]),
            )
            for style in summary.styles
        ]
    prefix = f"{summary_text}\n\n"
    labels = f"{MAX_LABEL} | {TELEGRAM_LABEL}"
    text = f"{prefix}{CTA_TITLE}\n\n{labels}"
    title_offset = _utf16_length(prefix)
    max_offset = _utf16_length(f"{prefix}{CTA_TITLE}\n\n")
    telegram_offset = max_offset + _utf16_length(f"{MAX_LABEL} | ")
    max_url = os.environ.get('SUMMARY_MAX_URL', MAX_CHANNEL_URL)
    telegram_url = os.environ.get('SUMMARY_TELEGRAM_URL', TELEGRAM_CHANNEL_URL)
    entities = [
        *summary_entities,
        MessageEntity(type="italic", offset=title_offset, length=_utf16_length(CTA_TITLE)),
        MessageEntity(type="bold", offset=max_offset, length=_utf16_length(MAX_LABEL)),
    ]
    if max_url:
        entities.append(MessageEntity(type="text_link", offset=max_offset, length=_utf16_length(MAX_LABEL), url=max_url))
    entities.append(MessageEntity(type="bold", offset=telegram_offset, length=_utf16_length(TELEGRAM_LABEL)))
    if telegram_url:
        entities.append(MessageEntity(
            type="text_link",
            offset=telegram_offset,
            length=_utf16_length(TELEGRAM_LABEL),
            url=telegram_url,
        ))
    return text, entities
