-- Silver: every unique event within the allowed lateness, typed. Late events keep their own
-- event_date, so they land in the partition of the day they happened, not the day they arrived.
select *
from {{ ref('silver_events_all') }}
where arrival_class <> 'too_late'
