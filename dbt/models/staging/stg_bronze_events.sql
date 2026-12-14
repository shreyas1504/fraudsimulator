-- Bronze as the streaming sink wrote it: one row per delivered record (duplicates included),
-- with the raw JSON payload and its Kafka coordinates. A daily run sees bronze up to its own day
-- (var max_event_date), so a partition never reads the future.
select
    event_id,
    event_ts,
    card_id,
    payload,
    kafka_topic,
    kafka_partition,
    kafka_offset,
    event_date as bronze_event_date
from read_parquet('{{ var("bronze_glob") }}', hive_partitioning = true)
where cast(event_date as date) <= cast('{{ var("max_event_date") }}' as date)
