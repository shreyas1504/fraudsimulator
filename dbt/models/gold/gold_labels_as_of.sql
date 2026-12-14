-- What a model trained at label_as_of_ts can see: events up to that time, and a label only for
-- those whose chargeback delay has passed. is_fraud_truth is for evaluation only.
select
    event_id,
    event_ts,
    label_available_ts,
    label_available_ts <= {{ var('label_as_of_ts') }} as label_known,
    case when label_available_ts <= {{ var('label_as_of_ts') }} then is_fraud end as label,
    is_fraud as is_fraud_truth,
    cast({{ var('label_as_of_ts') }} as double) as as_of_ts
from {{ ref('gold_labels') }}
where event_ts <= {{ var('label_as_of_ts') }}
