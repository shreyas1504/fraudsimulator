-- A label visible at the as-of time must have its chargeback delay behind it.
select *
from {{ ref('gold_labels_as_of') }}
where (label_known and label_available_ts > as_of_ts)
   or (not label_known and label is not null)
   or event_ts > as_of_ts
