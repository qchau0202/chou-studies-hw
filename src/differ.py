"""Pure diff logic: compare remote store state with freshly converted local articles."""

from src.models import LocalDoc, RemoteDoc, SyncPlan, UpdateOp


def build_plan(
    remote: dict[int, RemoteDoc],
    local: list[LocalDoc],
    prune_removed: bool = False,
) -> SyncPlan:
    """Partition local docs into added, updated, skipped, and (optionally) removed."""
    to_add: list[LocalDoc] = []
    to_update: list[UpdateOp] = []
    skipped = 0
    local_ids: set[int] = set()

    for doc in local:
        local_ids.add(doc.article_id)
        existing = remote.get(doc.article_id)
        if existing is None:
            to_add.append(doc)
        elif existing.content_hash != doc.content_hash:
            to_update.append(UpdateOp(local=doc, remote=existing))
        else:
            skipped += 1

    to_remove = (
        [doc for aid, doc in remote.items() if aid not in local_ids] if prune_removed else []
    )
    return SyncPlan(to_add=to_add, to_update=to_update, skipped=skipped, to_remove=to_remove)
