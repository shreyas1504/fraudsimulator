"""The online feature consumer killed after writing Redis but before committing: the re-delivered
batch is recognised (SET NX on event_id) and no event is counted twice."""

from __future__ import annotations


def _run(broker, client, hook_factory=None, max_kills=10):
    from fraudlab.features.online_redis import OnlineFeatureStore
    from streaming.feature_consumer import FeatureConsumer

    features, kills = {}, 0
    while True:
        fc = FeatureConsumer(
            broker.consumer("features", ["transactions"]),
            broker.producer(),
            OnlineFeatureStore(client),
            batch_size=300,
            fail_hook=hook_factory() if hook_factory and kills < max_kills else None,
        )
        try:
            fc.run_until_idle()
            features.update(fc.features)
            return features, kills, fc
        except BaseException as e:  # Killed
            if type(e).__name__ != "Killed":
                raise
            features.update(fc.features)
            kills += 1


def test_feature_consumer_kill_before_commit_counts_nothing_twice(stream, killer, events):
    import fakeredis

    clean, _, _ = _run(stream(), fakeredis.FakeRedis())
    crashed, kills, _ = _run(stream(), fakeredis.FakeRedis(), lambda: killer("before_commit", 2))
    assert kills == 10
    assert crashed == clean
    assert set(crashed) == {e["event_id"] for e in events}
