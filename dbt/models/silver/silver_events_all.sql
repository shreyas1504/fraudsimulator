-- Deduplicated, typed events with their arrival class.
-- Dedup: one row per event_id, the earliest delivery (lowest offset in its partition).
-- Watermark: per partition, the running max event time of the records delivered before this one
-- (offset order). An event behind it is 'late'; more than the allowed lateness behind is 'too_late'
-- and goes to quarantine instead of silver.
with deduped as (
    select *
    from {{ ref('stg_bronze_events') }}
    qualify row_number() over (partition by event_id order by kafka_partition, kafka_offset) = 1
),

watermarked as (
    select
        *,
        max(event_ts) over (
            partition by kafka_topic, kafka_partition
            order by kafka_offset
            rows between unbounded preceding and 1 preceding
        ) as partition_watermark
    from deduped
)

select
    event_id,
    cast(json_extract_string(payload, '$.schema_version') as varchar) as schema_version,
    cast(json_extract_string(payload, '$.source') as varchar) as source,
    cast(event_ts as double) as event_ts,
    cast(to_timestamp(event_ts) at time zone 'UTC' as date) as event_date,
    cast(json_extract_string(payload, '$.customer_id') as varchar) as customer_id,
    cast(card_id as varchar) as card_id,
    -- the entity card features are computed over: the card, or the user for agent payments
    coalesce(
        cast(card_id as varchar),
        'user:' || json_extract_string(payload, '$.customer_id')
    ) as entity_id,
    cast(json_extract_string(payload, '$.merchant_id') as varchar) as merchant_id,
    cast(json_extract_string(payload, '$.merchant_category') as varchar) as merchant_category,
    cast(json_extract(payload, '$.amount_cents') as bigint) as amount_cents,
    cast(json_extract_string(payload, '$.currency') as varchar) as currency,
    cast(json_extract_string(payload, '$.channel') as varchar) as channel,
    cast(json_extract_string(payload, '$.device_id') as varchar) as device_id,
    cast(json_extract_string(payload, '$.ip') as varchar) as ip,
    cast(json_extract_string(payload, '$.geo.country') as varchar) as country,
    coalesce(cast(json_extract(payload, '$.ground_truth.is_fraud') as boolean), false) as is_fraud,
    coalesce(json_extract_string(payload, '$.ground_truth.scenario'), 'unknown') as scenario,
    json_extract_string(payload, '$.ground_truth.attack_type') as attack_type,
    cast(json_extract(payload, '$.ground_truth.variant') as integer) as variant,
    json_extract_string(payload, '$.agent_context.agent_id') as agent_id,
    json_extract_string(payload, '$.agent_context.session_id') as session_id,
    cast(json_extract(payload, '$.agent_context.step_index') as integer) as step_index,
    json_extract_string(payload, '$.agent_context.action') as agent_action,
    json_extract_string(payload, '$.agent_context.intent_mandate_id') as intent_mandate_id,
    json_extract_string(payload, '$.agent_context.cart_mandate_id') as cart_mandate_id,
    json_extract_string(payload, '$.agent_context.cart_mandate_hash') as cart_mandate_hash,
    kafka_partition,
    kafka_offset,
    partition_watermark,
    greatest(coalesce(partition_watermark - event_ts, 0), 0) as lateness_seconds,
    case
        when partition_watermark is null or event_ts >= partition_watermark then 'on_time'
        when event_ts >= partition_watermark - {{ var('allowed_lateness_seconds') }} then 'late'
        else 'too_late'
    end as arrival_class
from watermarked
