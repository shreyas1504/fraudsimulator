-- Point-in-time card features over silver in event-time order: the same definitions as
-- fraudlab/features (open windows, ties excluded, this payment included in the counts).
-- Keyed by entity_id: the card for card events, 'user:<customer>' for agent events.
with ordered as (
    select
        row_number() over (order by event_ts, event_id) as seq,
        event_id,
        event_ts,
        entity_id,
        device_id,
        cast(amount_cents as double) as amount
    from {{ ref('silver_events') }}
)

select
    e.event_id,
    e.event_ts,
    1 + count(f.seq) filter (where f.event_ts > e.event_ts - 3600) as card_tx_count_1h,
    1 + count(f.seq) filter (where f.event_ts > e.event_ts - 86400) as card_tx_count_24h,
    1 + count(distinct f.device_id) filter (
        where f.event_ts > e.event_ts - 86400 and f.device_id <> e.device_id
    ) as card_distinct_devices_24h,
    e.amount / median(f.amount) as amount_vs_card_median_30d
from ordered as e
left join ordered as f
    on f.entity_id = e.entity_id
    and f.seq < e.seq
    and f.event_ts < e.event_ts
    and f.event_ts > e.event_ts - 30 * 86400
group by e.event_id, e.event_ts, e.device_id, e.amount
