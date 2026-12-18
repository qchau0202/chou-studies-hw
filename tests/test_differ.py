from src.differ import build_plan
from src.models import LocalDoc, RemoteDoc


def _local(aid: int, digest: str) -> LocalDoc:
    return LocalDoc(article_id=aid, filename=f"{aid}-a.md", markdown="x", content_hash=digest)


def test_build_plan_partitions_add_update_skip():
    remote = {
        1: RemoteDoc(name="s/d1", content_hash="same"),
        2: RemoteDoc(name="s/d2", content_hash="old"),
        99: RemoteDoc(name="s/d99", content_hash="orphan"),
    }
    local = [_local(1, "same"), _local(2, "new"), _local(3, "fresh")]

    plan = build_plan(remote, local)
    assert [d.article_id for d in plan.to_add] == [3]
    assert [(op.local.article_id, op.remote.name) for op in plan.to_update] == [(2, "s/d2")]
    assert plan.skipped == 1
    assert plan.to_remove == []


def test_build_plan_prune_removed_only_when_enabled():
    remote = {
        1: RemoteDoc(name="s/d1", content_hash="h1"),
        2: RemoteDoc(name="s/d2", content_hash="h2"),
    }
    local = [_local(1, "h1")]

    plan = build_plan(remote, local, prune_removed=True)
    assert plan.to_add == []
    assert plan.to_update == []
    assert plan.skipped == 1
    assert [r.name for r in plan.to_remove] == ["s/d2"]


def test_build_plan_empty_remote_adds_everything():
    local = [_local(10, "a"), _local(20, "b")]
    plan = build_plan({}, local)
    assert [d.article_id for d in plan.to_add] == [10, 20]
    assert plan.skipped == 0
