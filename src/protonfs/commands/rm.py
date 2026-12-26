"""Remove a protonfs-tracked path from Proton Drive.

``rm`` trashes the remote copy (reversible). ``rm -f`` additionally attempts a
*permanent* delete of the trashed node.

Permanent limitation — duplicate basenames
------------------------------------------
proton-drive's ``filesystem delete`` addresses a trashed node by its **path
under /trash**, i.e. ``/trash/<basename>``. There is no working way to address a
specific trashed node by its stable UID: as of 2026-07-16, both ``/trash/<uid>``
and a bare ``<uid>`` are rejected (``Trashed node not found`` / path-not-found),
even though ``filesystem delete --help`` advertises UID addressing for
name-conflicting nodes elsewhere. ``test_live_uid_addressed_permanent_delete_
still_unsupported`` probes this and fails loudly if a future proton-drive starts
accepting it — at which point this guard can be lifted.

Consequence: when two or more trashed items share a basename, protonfs cannot
tell which one is the user's, so ``rm -f`` refuses to permanently delete and
leaves the item **trashed (still reversible)**. The instructive fallback is to
empty that item from trash via the Proton Drive app/web, or simply leave it
trashed — trash is reversible, so nothing is lost.

.. versionadded:: 1.0.0
"""

from __future__ import annotations

import logging
from pathlib import PurePosixPath

import click

from protonfs.context import RepoContext
from protonfs.drive import DriveError, DriveTrashListTimeoutError, decrypted_name

logger = logging.getLogger(__name__)


def rm(
    ctx: RepoContext,
    rel_path: str,
    recursive: bool,
    force: bool,
    confirmed: bool,
    reporter=None,
    manifest_forget: list | None = None,
) -> None:
    """Remove ``rel_path`` from Drive: trash it (recoverable) or, with ``force``,
    permanently delete it (trash then delete).

    :param ctx: the loaded repo context.
    :param rel_path: the file/directory to remove, repo-root-relative.
    :param recursive: required to remove a directory; without it a directory is refused.
    :param force: permanently delete instead of leaving the item in Drive's trash.
    :param confirmed: skip the interactive confirmation (the ``--yes`` flag).
    :param reporter: :class:`~protonfs.reporting.Reporter` to narrate progress through;
        defaults to the process reporter (:func:`~protonfs.reporting.get_reporter`).
    :param manifest_forget: a list to append the removed path to, for the caller to drop
        from the remote manifest once (#146); ``None`` updates the manifest here.
    :raises click.ClickException: on a directory without ``recursive``, or a Drive error
        (including a same-basename trash ambiguity that blocks a safe permanent delete).

    .. versionchanged:: 3.4.1
       ``force`` deletes only when the single name match also has the node's UID.

    .. versionchanged:: 2.1.0
       Removes the path (and anything under it) from the remote manifest when the repo
       maintains one (#146).
    """
    from protonfs.reporting import get_reporter

    reporter = reporter or get_reporter()
    local_target = ctx.root / rel_path
    if local_target.is_dir() and not recursive:
        raise click.ClickException(
            f"'{ctx.shown(rel_path)}' is a directory; pass -r/--recursive to remove it."
        )

    if not confirmed:
        kind = "permanently delete" if force else "trash"
        click.confirm(f"{kind.capitalize()} '{ctx.shown(rel_path)}' on Drive?", abort=True)

    entry = ctx.index.get(rel_path)
    remote_path = entry.remote_path if entry else f"{ctx.config.remote_root}/{rel_path}"

    # --force: take the node's UID while it still has a path. It is the only thing that
    # tells the trashed node apart from another /trash entry listed under its name.
    node_uid = None
    if force:
        try:
            node_uid = ctx.drive.node_uid(remote_path)
        except DriveError as exc:
            logger.debug("could not read the UID of %s: %s", remote_path, exc)

    reporter.item("trash", rel_path)
    ctx.drive.trash([remote_path])
    if force:
        # D2.2: permanent delete works only against /trash/<basename>, and with
        # duplicate basenames the CLI deletes one arbitrarily. So only delete when
        # exactly one trashed item carries this basename; otherwise leave it trashed
        # (still reversible) and tell the user to resolve it manually.
        name = PurePosixPath(remote_path).name
        try:
            matches = [entry for entry in ctx.drive.list_trash() if decrypted_name(entry) == name]
        except DriveTrashListTimeoutError as exc:
            # #193: the node is already trashed (recoverable); only the permanent delete
            # could not be checked, so say exactly that and carry on with the bookkeeping.
            click.echo(
                f"'{name}' was trashed but NOT permanently deleted, because the trash "
                f"could not be listed to find it: {exc} It remains trashed and reversible.",
                err=True,
            )
            matches = None
        if matches is None:
            pass
        elif len(matches) == 1 and (node_uid is None or matches[0].get("uid") != node_uid):
            click.echo(
                f"'{name}' was trashed but NOT permanently deleted, because the only "
                f"trashed item with that name could not be confirmed to be this one; "
                f"it remains trashed and reversible."
            )
        elif len(matches) == 1:
            reporter.item("delete", rel_path)
            ctx.drive.delete([f"/trash/{name}"])
        elif len(matches) > 1:
            click.echo(
                f"{len(matches)} items named '{name}' are in trash; protonfs can't "
                f"safely pick yours for permanent deletion. Resolve it via the Proton "
                f"Drive app/web, or leave it trashed (it is already reversible)."
            )
        else:
            click.echo(
                f"'{name}' was trashed but could not be found in trash for permanent "
                f"deletion (it may still be processing); it remains trashed and reversible."
            )

    for indexed_rel in list(ctx.index.all()):
        if indexed_rel == rel_path or indexed_rel.startswith(rel_path + "/"):
            ctx.index.remove(indexed_rel)
    # #146: the file is off the remote now, so the manifest must stop promising it.
    if manifest_forget is not None:
        manifest_forget.append(rel_path)
    else:
        from protonfs import manifest

        manifest.update(ctx, forget=[rel_path], reporter=reporter)
    ctx.index.save()
