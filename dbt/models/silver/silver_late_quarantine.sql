-- Events that arrived more than the allowed lateness behind their partition's watermark: kept for
-- inspection and backfill, never fed to the features.
select *
from {{ ref('silver_events_all') }}
where arrival_class = 'too_late'
