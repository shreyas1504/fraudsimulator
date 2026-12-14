-- One training row per silver event: features plus the label and when it becomes available.
select
    f.event_id,
    f.event_ts,
    s.event_date,
    s.source,
    s.entity_id,
    s.card_id,
    s.session_id,
    s.agent_action,
    s.merchant_category,
    s.channel,
    s.amount_cents,
    f.card_tx_count_1h,
    f.card_tx_count_24h,
    f.card_distinct_devices_24h,
    f.amount_vs_card_median_30d,
    l.is_fraud,
    l.scenario,
    l.attack_type,
    l.variant,
    l.label_available_ts
from {{ ref('gold_features') }} as f
join {{ ref('silver_events') }} as s using (event_id)
join {{ ref('gold_labels') }} as l using (event_id)
