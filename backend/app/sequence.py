from datetime import UTC
from typing import TYPE_CHECKING

from app.domain import EventCreate, EventExtractionOutput, EventSequenceEdge

if TYPE_CHECKING:
    from app.providers.base import EventAssetInput


ORDERING_UNCERTAINTY = "多图事实的发生顺序未经时间或状态转换证据确认"


def add_captured_at_sequence_edges(
    output: EventExtractionOutput,
    assets: list["EventAssetInput"],
) -> EventExtractionOutput:
    """Build a total source order only when every source has a unique capture time.

    The rule is provider-independent because ``captured_at`` is trusted Asset
    metadata extracted before model inference. Existing model-supported visual
    edges take precedence and are never mixed with metadata-derived edges.
    """

    captured_at = {
        asset.asset_id: asset.captured_at for asset in assets if asset.captured_at is not None
    }
    normalized_events: list[EventCreate] = []
    for event in output.events:
        timed_sources = [
            (source_id, captured_at[source_id])
            for source_id in event.source_ids
            if source_id in captured_at
        ]
        comparable_times = [
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
            for _, value in timed_sources
        ]
        if (
            event.sequence_edges
            or len(timed_sources) != len(event.source_ids)
            or len(set(comparable_times)) != len(timed_sources)
        ):
            normalized_events.append(event)
            continue

        timed_sources.sort(
            key=lambda item: (
                item[1].replace(tzinfo=UTC) if item[1].tzinfo is None else item[1].astimezone(UTC)
            )
        )
        edges = [
            EventSequenceEdge(
                before_source_id=before_id,
                after_source_id=after_id,
                basis="captured_at",
                evidence=f"captured_at {before_time.isoformat()} < {after_time.isoformat()}",
            )
            for (before_id, before_time), (after_id, after_time) in zip(
                timed_sources, timed_sources[1:], strict=False
            )
        ]
        normalized_events.append(
            event.model_copy(
                update={
                    "sequence_edges": edges,
                    "uncertain_claims": [
                        claim for claim in event.uncertain_claims if claim != ORDERING_UNCERTAINTY
                    ],
                }
            )
        )
    return output.model_copy(update={"events": normalized_events})
