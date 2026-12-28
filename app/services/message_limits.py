"""Shared cross-post-safe text limits for Telegram and MAX delivery."""

MAX_CROSSPOST_TEXT_UTF16_UNITS = 3500


def utf16_length(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2
