from datetime import UTC, datetime, timedelta

import pytest

from app.services.aggregator import AggregatedReport
from app.services.formatter import format_summary, format_styled_summary, select_recent_reports_for_message
from app.publisher.cta import with_cta
from app.services.message_limits import MAX_CROSSPOST_TEXT_UTF16_UNITS, utf16_length


def test_formatter_uses_strict_deterministic_format_and_orenburg_source_times() -> None:
    reports = [
        AggregatedReport(
            "r", "Роснефть", "Шоссейная", fuel_available=["АИ-92", "АИ-95"],
            additional_info="работает", station_state="AVAILABLE",
            reported_at=datetime(2026, 9, 14, 9, 42, tzinfo=UTC),
        ),
        AggregatedReport(
            "b", "Башнефть", "Монтажников", restrictions=["только ДТ"],
            station_state="LIMITED", reported_at=datetime(2026, 9, 14, 9, 57, tzinfo=UTC),
        ),
        AggregatedReport(
            "g", "Газпром", "Конституции", fuel_unavailable=["АИ-92", "АИ-95"],
            station_state="UNAVAILABLE", reported_at=datetime(2026, 9, 14, 10, 3, tzinfo=UTC),
        ),
    ]

    assert format_summary(reports, datetime(2026, 9, 14, 10, 27, tzinfo=UTC), "Asia/Yekaterinburg") == (
        "ГДЕ БЕНЗИН, ОРЕНБУРГ? — 15:27, 14 сентября\n\n"
        "🟢 Топливо есть\n\n"
        "• Роснефть · Шоссейная — АИ-92, АИ-95, работает · 14:42\n\n"
        "🟡 Есть ограничения\n\n"
        "• Башнефть · Монтажников — только ДТ · 14:57\n\n"
        "🔴 Топлива нет\n\n"
        "• Газпром · Конституции — АИ-92 нет, АИ-95 нет · 15:03"
    )


def test_formatter_omits_empty_sections_and_day_type_line() -> None:
    report = AggregatedReport(
        "x", "Лукойл", "Джангильдина", station_state="UNAVAILABLE",
        reported_at=datetime(2026, 8, 28, 13, 27, tzinfo=UTC),
    )
    text = format_summary([report], datetime(2026, 8, 28, 13, 27, tzinfo=UTC), "Asia/Yekaterinburg")

    assert "🟢" not in text and "🟡" not in text
    assert "ЧЕТНЫЙ" not in text and "НЕЧЕТНЫЙ" not in text
    assert text.endswith("· 18:27")


def test_formatter_requires_a_timezone_aware_source_timestamp() -> None:
    report = AggregatedReport("x", "Лукойл", "Джангильдина", station_state="UNAVAILABLE")

    with pytest.raises(ValueError, match="source timestamp"):
        format_summary([report], datetime(2026, 8, 28, 13, 27, tzinfo=UTC), "Asia/Yekaterinburg")


def test_oversized_summary_keeps_newest_reports_and_fits_with_cta() -> None:
    now = datetime(2026, 9, 14, 12, tzinfo=UTC)
    reports = [
        AggregatedReport(
            f"station-{index}", f"АЗС {index:03}", "Оренбург, длинная улица",
            fuel_available=["АИ-92", "АИ-95"],
            additional_info="Работает без ограничений",
            station_state="AVAILABLE",
            reported_at=now - timedelta(minutes=index),
        )
        for index in range(80)
    ]

    selected, omitted = select_recent_reports_for_message(reports, now, "Asia/Yekaterinburg")
    text, _ = with_cta(format_styled_summary(selected, now, "Asia/Yekaterinburg"))
    selected_times = [report.reported_at for report in selected]

    assert 0 < len(selected) < len(reports)
    assert omitted == len(reports) - len(selected)
    assert selected_times == sorted(selected_times, reverse=True)
    assert utf16_length(text) <= MAX_CROSSPOST_TEXT_UTF16_UNITS
