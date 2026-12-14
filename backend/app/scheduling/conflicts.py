"""Deterministic interval overlap detection and immovable-block guards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable
from uuid import UUID

from app.scheduling.types import ExistingBlock, PlannedBlock, ScheduleConflict


class SchedulingConflictError(Exception):
    """Raised when proposed or approved blocks violate zero-overlap invariants."""


@dataclass(frozen=True)
class _IntervalRef:
    block_id: UUID | None
    title: str
    start_time: datetime
    end_time: datetime


def is_immovable_block(block: ExistingBlock) -> bool:
    """Return True if a block must never be moved or overwritten."""
    return block.is_immovable


def detect_overlaps(
    existing_blocks: Iterable[ExistingBlock],
    planned_blocks: Iterable[PlannedBlock] = (),
) -> list[ScheduleConflict]:
    """Detect all pairwise overlaps across active existing blocks and planned blocks.

    Touching boundaries (e.g., 10:00-11:00 and 11:00-12:00) do NOT conflict.
    """
    intervals: list[_IntervalRef] = [
        _IntervalRef(
            block_id=block.id,
            title=block.title,
            start_time=block.start_time,
            end_time=block.end_time,
        )
        for block in existing_blocks
        if block.is_active
    ]
    intervals.extend(
        _IntervalRef(
            block_id=None,
            title=block.title,
            start_time=block.start_time,
            end_time=block.end_time,
        )
        for block in planned_blocks
    )

    intervals.sort(key=lambda item: (item.start_time, item.end_time, item.title))

    conflicts: list[ScheduleConflict] = []
    for i, current in enumerate(intervals):
        for j in range(i + 1, len(intervals)):
            nxt = intervals[j]
            # Sorted by start_time, so once nxt starts at or after current.end_time, stop scanning
            if nxt.start_time >= current.end_time:
                break
            overlap_end = min(current.end_time, nxt.end_time)
            overlap_minutes = max(
                1, int((overlap_end - nxt.start_time).total_seconds() // 60)
            )
            conflicts.append(
                ScheduleConflict(
                    block_a_id=current.block_id,
                    block_a_title=current.title,
                    block_a_start=current.start_time,
                    block_a_end=current.end_time,
                    block_b_id=nxt.block_id,
                    block_b_title=nxt.title,
                    block_b_start=nxt.start_time,
                    block_b_end=nxt.end_time,
                    overlap_minutes=overlap_minutes,
                )
            )

    return conflicts


def assert_no_overlaps(
    existing_blocks: Iterable[ExistingBlock],
    planned_blocks: Iterable[PlannedBlock] = (),
) -> None:
    """Raise SchedulingConflictError if any overlap exists."""
    conflicts = detect_overlaps(existing_blocks, planned_blocks)
    if conflicts:
        first = conflicts[0]
        raise SchedulingConflictError(
            f"Schedule overlap detected between '{first.block_a_title}' and "
            f"'{first.block_b_title}' ({first.overlap_minutes}m)."
        )
