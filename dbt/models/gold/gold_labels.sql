-- Labels with a chargeback delay: a fraud label only exists once the chargeback arrives.
-- Fraud delay = min + Exponential(mean extra), capped at max, drawn deterministically from
-- md5(event_id). 'Not fraud' is only known when the chargeback window closes (max days).
with u as (
    select
        event_id,
        event_ts,
        is_fraud,
        scenario,
        source,
        attack_type,
        variant,
        (cast(('0x' || substr(md5(event_id), 1, 8)) as ubigint) + 0.5) / 4294967296.0 as u
    from {{ ref('silver_events') }}
),

delayed as (
    select
        *,
        cast(
            case
                when is_fraud then least(
                    round(86400 * ({{ var('chargeback_min_days') }}
                        - {{ var('chargeback_mean_extra_days') }} * ln(1 - u))),
                    86400 * {{ var('chargeback_max_days') }}
                )
                else 86400 * {{ var('chargeback_max_days') }}
            end as bigint
        ) as label_delay_seconds
    from u
)

select
    event_id,
    event_ts,
    is_fraud,
    scenario,
    source,
    attack_type,
    variant,
    label_delay_seconds,
    event_ts + label_delay_seconds as label_available_ts
from delayed
