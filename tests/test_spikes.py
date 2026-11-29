"""Rolling-median spike detection on UTC days and hours."""

from __future__ import annotations

from decimal import Decimal

from tokenmeter.render import render_spikes
from tokenmeter.spikes import find_spikes

from conftest import priced_call


def test_flags_day_above_rolling_median():
    priced = [priced_call(1_000_000, f"2026-04-{day:02d}T12:00:00Z") for day in range(1, 8)]
    priced.append(priced_call(4_000_000, "2026-04-08T12:00:00Z"))
    found = find_spikes(priced, window="day", multiple=Decimal("3"), periods=7)
    assert [item.bucket for item in found.spikes] == ["2026-04-08"]
    spike = found.spikes[0]
    assert spike.median == Decimal("1")
    assert spike.threshold == Decimal("3")
    assert spike.spend == Decimal("4")
    assert spike.ratio == Decimal("4")
    assert found.skipped_without_timestamp == 0


def test_steady_spend_and_exact_multiple_are_not_spikes():
    steady = [priced_call(1_000_000, f"2026-04-{day:02d}T12:00:00Z") for day in range(1, 9)]
    found = find_spikes(steady, window="day", multiple=Decimal("3"), periods=7)
    assert found.spikes == []

    exact = [priced_call(1_000_000, f"2026-05-{day:02d}T12:00:00Z") for day in range(1, 8)]
    exact.append(priced_call(3_000_000, "2026-05-08T12:00:00Z"))
    found = find_spikes(exact, window="day", multiple=Decimal("3"), periods=7)
    assert found.spikes == []

    over = [priced_call(1_000_000, f"2026-06-{day:02d}T12:00:00Z") for day in range(1, 8)]
    over.append(priced_call(3_000_001, "2026-06-08T12:00:00Z"))
    found = find_spikes(over, window="day", multiple=Decimal("3"), periods=7)
    assert [item.bucket for item in found.spikes] == ["2026-06-08"]
    assert found.spikes[0].spend == Decimal("3.000001")


def test_hour_window_and_utc_offset():
    priced = [
        priced_call(1_000_000, "2026-03-02T10:00:00Z"),
        priced_call(1_000_000, "2026-03-02T11:00:00Z"),
        priced_call(10_000_000, "2026-03-02T12:00:00Z"),
    ]
    found = find_spikes(priced, window="hour", multiple=Decimal("3"), periods=2)
    assert [item.bucket for item in found.spikes] == ["2026-03-02T12"]
    assert found.spikes[0].ratio == Decimal("10")

    # 23:30 in UTC-5 is 04:30 the next day in UTC.
    shifted = find_spikes(
        [priced_call(10_000_000, "2026-03-02T23:30:00-05:00")],
        window="hour",
        multiple=Decimal("3"),
        periods=7,
    )
    assert shifted.buckets[0].bucket == "2026-03-03T04"
    assert shifted.buckets[0].spend == Decimal("10")
    day = find_spikes(
        [priced_call(10_000_000, "2026-03-02T23:30:00-05:00")],
        window="day",
        multiple=Decimal("3"),
        periods=7,
    )
    assert day.buckets[0].bucket == "2026-03-03"


def test_gaps_short_history_and_zero_median():
    gap = [
        priced_call(10_000_000, "2026-03-01T00:00:00Z"),
        priced_call(10_000_000, "2026-03-03T00:00:00Z"),
    ]
    found = find_spikes(gap, window="day", multiple=Decimal("3"), periods=2)
    assert [item.bucket for item in found.buckets] == ["2026-03-01", "2026-03-02", "2026-03-03"]
    assert found.buckets[1].spend == Decimal("0")
    assert found.buckets[2].median == Decimal("5")
    assert found.spikes == []

    burst = [
        priced_call(10_000_000, "2026-03-01T00:00:00Z"),
        priced_call(100_000_000, "2026-03-04T00:00:00Z"),
    ]
    found = find_spikes(burst, window="day", multiple=Decimal("3"), periods=3)
    assert [item.bucket for item in found.spikes] == ["2026-03-04"]
    assert found.spikes[0].median == Decimal("0")
    assert found.spikes[0].ratio is None
    rendered = render_spikes(found, "table", example_prices=False)
    assert "2026-03-04" in rendered
    assert "inf" in rendered

    short = [
        priced_call(1_000_000, "2026-03-01T00:00:00Z"),
        priced_call(100_000_000, "2026-03-02T00:00:00Z"),
        priced_call(1_000_000, None),
    ]
    found = find_spikes(short, window="day", multiple=Decimal("3"), periods=7)
    assert found.spikes == []
    assert found.skipped_without_timestamp == 1
