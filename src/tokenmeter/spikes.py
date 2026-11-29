"""Flag spend buckets that jump above a rolling median.

Buckets are calendar days or hours in UTC. Gaps between the first and last
timestamp are filled with zero spend, so a quiet day pulls the baseline down.
A bucket is a spike when its spend is strictly greater than ``multiple`` times
the median of the previous ``periods`` buckets. The current bucket is not part
of its own baseline. A zero median flags any positive spend.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from tokenmeter.errors import TokenmeterError
from tokenmeter.pricing import PricedRecord

WINDOWS = ("day", "hour")


@dataclass(frozen=True)
class BucketStat:
    """Spend in one day or hour, with the baseline that applied to it."""

    bucket: str
    spend: Decimal
    median: Decimal | None
    threshold: Decimal | None
    ratio: Decimal | None
    spike: bool


@dataclass(frozen=True)
class SpikeReport:
    """Every bucket in the span, including ones that are not spikes."""

    window: str
    multiple: Decimal
    periods: int
    buckets: list[BucketStat]
    skipped_without_timestamp: int

    @property
    def spikes(self) -> list[BucketStat]:
        return [bucket for bucket in self.buckets if bucket.spike]


def find_spikes(
    priced: list[PricedRecord],
    *,
    window: str,
    multiple: Decimal,
    periods: int,
) -> SpikeReport:
    if window not in WINDOWS:
        raise TokenmeterError(f"window must be day or hour, got {window!r}")
    if periods < 1:
        raise TokenmeterError("periods must be >= 1")
    if not multiple.is_finite() or multiple <= 0:
        raise TokenmeterError("multiple must be > 0")

    spends: dict[str, Decimal] = {}
    skipped = 0
    stamps: list[datetime] = []
    for item in priced:
        stamp = item.record.timestamp
        if stamp is None:
            skipped += 1
            continue
        start = bucket_start(stamp, window)
        stamps.append(start)
        label = _label(start, window)
        spends[label] = spends.get(label, Decimal(0)) + item.cost

    if not stamps:
        return SpikeReport(
            window=window,
            multiple=multiple,
            periods=periods,
            buckets=[],
            skipped_without_timestamp=skipped,
        )

    step = timedelta(days=1) if window == "day" else timedelta(hours=1)
    cursor = min(stamps)
    end = max(stamps)
    previous: list[Decimal] = []
    buckets: list[BucketStat] = []
    while cursor <= end:
        label = _label(cursor, window)
        spend = spends.get(label, Decimal(0))
        median: Decimal | None = None
        threshold: Decimal | None = None
        ratio: Decimal | None = None
        spike = False
        if len(previous) >= periods:
            median = _median(previous[-periods:])
            threshold = multiple * median
            spike = spend > threshold
            if median != 0:
                ratio = spend / median
        buckets.append(
            BucketStat(
                bucket=label,
                spend=spend,
                median=median,
                threshold=threshold,
                ratio=ratio,
                spike=spike,
            )
        )
        previous.append(spend)
        cursor += step
    return SpikeReport(
        window=window,
        multiple=multiple,
        periods=periods,
        buckets=buckets,
        skipped_without_timestamp=skipped,
    )


def bucket_start(stamp: datetime, window: str) -> datetime:
    """Floor a timestamp to the UTC day or hour it belongs to."""

    stamp = stamp.astimezone(timezone.utc) if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    if window == "day":
        return stamp.replace(hour=0, minute=0, second=0, microsecond=0)
    return stamp.replace(minute=0, second=0, microsecond=0)


def _label(start: datetime, window: str) -> str:
    if window == "day":
        return start.strftime("%Y-%m-%d")
    return start.strftime("%Y-%m-%dT%H")


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    count = len(ordered)
    middle = count // 2
    if count % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2
