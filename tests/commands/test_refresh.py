# tests/commands/test_refresh.py
from __future__ import annotations

from pathlib import Path

import pytest

from protonfs import refreshstate
from protonfs.commands.ls import remote_rel_paths
from protonfs.commands.pull import pull
from protonfs.commands.refresh import refresh
from protonfs.config import init_config
from protonfs.context import load_context
from protonfs.drive import DriveNotAFolderError, RemoteEntry
from protonfs.index import IndexEntry


def _seeded_entry(remote_path: str) -> IndexEntry:
    return IndexEntry(
        size=1,
        mtime=0.0,
        sha256="",
        sha1="",
        remote_path=remote_path,
        origin_device="unknown",
        local_state="metadata-only",
        last_synced="2026-07-08T00:00:00+00:00",
    )


def test_refresh_clears_frontier_state_on_completion(tmp_path: Path, make_fake_drive) -> None:
    # #33 item 2: a refresh that runs to completion leaves no resume state behind.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("dump", is_dir=False, size=3)])

    result = refresh(ctx, None, prune=False)

    assert result.resumed is False
    assert refreshstate.load_frontier(tmp_path, "/my-files/test") is None
    assert not (tmp_path / ".protonfs" / refreshstate.REFRESH_STATE_FILE).exists()


def test_refresh_resumes_from_saved_frontier(tmp_path: Path, make_fake_drive) -> None:
    # A saved frontier for this pass root is handed to walk(), and cleared when the
    # resumed pass completes.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    fake = make_fake_drive(walk_entries=[RemoteEntry("dump", is_dir=False, size=3)])
    ctx.drive = fake
    saved = [("/my-files/test/run2", "run2/")]
    refreshstate.save_frontier(tmp_path, "/my-files/test", saved)

    result = refresh(ctx, None, prune=False)

    assert result.resumed is True
    assert fake.walk_frontier == saved  # refresh passed the saved frontier through to walk
    assert refreshstate.load_frontier(tmp_path, "/my-files/test") is None  # cleared after


def test_resumed_pass_skips_deletion_detection(tmp_path: Path, make_fake_drive) -> None:
    # On resume, walk() only lists the remaining directories, so its entries are an
    # incomplete view -- deletion detection MUST be skipped so already-listed files are
    # not falsely pruned.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    # An index entry absent from this invocation's (empty) walk would look remote-deleted.
    ctx.index.set("earlier/dump", _seeded_entry("/my-files/test/earlier/dump"))
    ctx.index.save()
    ctx.drive = make_fake_drive(walk_entries=[])  # remaining frontier lists nothing here
    refreshstate.save_frontier(tmp_path, "/my-files/test", [("/my-files/test/rest", "rest/")])

    result = refresh(ctx, None, prune=True)

    assert result.resumed is True
    assert result.remote_deleted == 0
    assert result.pruned == 0
    assert ctx.index.get("earlier/dump") is not None  # not pruned


def test_stale_frontier_for_other_root_is_ignored(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    fake = make_fake_drive(walk_entries=[RemoteEntry("dump", is_dir=False, size=3)])
    ctx.drive = fake
    # Frontier saved for a DIFFERENT root -> stale -> fresh pass (no resume).
    refreshstate.save_frontier(tmp_path, "/my-files/other", [("/my-files/other/x", "x/")])

    result = refresh(ctx, None, prune=False)

    assert result.resumed is False
    assert fake.walk_frontier is None  # started fresh, not resumed


def test_refresh_seeds_metadata_only_for_new_remote_files(
    tmp_path: Path, make_fake_drive
) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(
        walk_entries=[
            RemoteEntry("run1", is_dir=True, size=0),
            RemoteEntry("run1/dump_0001", is_dir=False, size=100),
        ]
    )

    result = refresh(ctx, None, prune=False)

    assert result.seeded == 1
    entry = ctx.index.get("run1/dump_0001")
    assert entry is not None
    assert entry.local_state == "metadata-only"
    assert entry.size == 100
    assert entry.sha256 == ""
    assert entry.remote_path == "/my-files/test/run1/dump_0001"


def test_refresh_is_idempotent(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("a", is_dir=False, size=10)])
    refresh(ctx, None, prune=False)
    result2 = refresh(ctx, None, prune=False)
    assert result2.seeded == 0


def test_refresh_flags_remote_deleted_without_prune(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.index.set(
        "gone",
        IndexEntry(
            1,
            1.0,
            "",
            "",
            "/my-files/test/gone",
            "d1",
            "metadata-only",
            "2026-07-09T00:00:00+00:00",
        ),
    )
    ctx.drive = make_fake_drive(walk_entries=[])  # remote empty -> 'gone' is remote-deleted

    result = refresh(ctx, None, prune=False)

    assert result.remote_deleted == 1
    assert "gone" in result.deleted_paths
    assert ctx.index.get("gone") is not None  # NOT pruned without --prune


def test_refresh_prune_removes_remote_deleted(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.index.set(
        "gone",
        IndexEntry(
            1,
            1.0,
            "",
            "",
            "/my-files/test/gone",
            "d1",
            "metadata-only",
            "2026-07-09T00:00:00+00:00",
        ),
    )
    ctx.drive = make_fake_drive(walk_entries=[])

    result = refresh(ctx, None, prune=True)

    assert result.pruned == 1
    assert ctx.index.get("gone") is None


def test_refresh_subpath_seeds_reprefixed_paths(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    # walk is scoped to remote_root/run5 and returns paths relative to that root;
    # refresh must re-prefix them with the subpath to match index rel_path keys.
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("dump_0002", is_dir=False, size=200)])

    result = refresh(ctx, "run5", prune=False)

    assert result.seeded == 1
    entry = ctx.index.get("run5/dump_0002")
    assert entry is not None
    assert entry.size == 200
    assert entry.remote_path == "/my-files/test/run5/dump_0002"


def test_refresh_file_subpath_walks_its_folder_and_keeps_to_the_file(
    tmp_path: Path, make_fake_drive
) -> None:
    # `pull --refresh 'run5/*'` refreshes each matched file as its own subpath, and
    # proton-drive cannot list a file ("Invalid link type. Expected: folder, found:
    # file"). The file's folder is listed instead, and only that file is considered.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    for name in ("a.ev", "b.ev"):
        ctx.index.set(f"run5/{name}", _seeded_entry(f"/my-files/test/run5/{name}"))
    fake = make_fake_drive(
        walk_by_root={
            "/my-files/test/run5": [
                RemoteEntry("a.ev", is_dir=False, size=999),
                RemoteEntry("b.ev", is_dir=False, size=999),
                RemoteEntry("c.ev", is_dir=False, size=5),
            ]
        }
    )
    ctx.drive = fake

    result = refresh(ctx, "run5/a.ev", prune=True)

    assert fake.walk_roots == ["/my-files/test/run5"]
    assert result.changed_paths == ["run5/a.ev"]   # b.ev changed too, but was not asked for
    assert result.seeded == 0                      # nor c.ev
    assert ctx.index.get("run5/c.ev") is None
    assert result.remote_deleted == 0


def test_refresh_subpath_prune_leaves_out_of_scope_index_entries(
    tmp_path: Path, make_fake_drive
) -> None:
    # Regression: a subpath-scoped refresh --prune must NOT classify/prune index
    # entries that live outside the walked subpath. The remote walk never visited
    # them, so their absence from the (scoped) remote map is not a deletion signal.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.index.set(
        "otherdir/unrelated.bin",
        IndexEntry(
            5,
            1.0,
            "",
            "",
            "/my-files/test/otherdir/unrelated.bin",
            "d1",
            "metadata-only",
            "2026-07-09T00:00:00+00:00",
        ),
    )
    ctx.index.save()
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("newfile", is_dir=False, size=100)])

    result = refresh(ctx, "somedir", prune=True)

    # out-of-scope entry is untouched
    assert result.remote_deleted == 0
    assert result.pruned == 0
    assert ctx.index.get("otherdir/unrelated.bin") is not None
    # in-scope new file is still seeded
    assert ctx.index.get("somedir/newfile") is not None


def test_refresh_flags_remote_changed(tmp_path: Path, make_fake_drive) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.index.set(
        "f",
        IndexEntry(
            10, 1.0, "", "", "/my-files/test/f", "d1", "metadata-only", "2026-07-09T00:00:00+00:00"
        ),
    )
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("f", is_dir=False, size=999)])

    result = refresh(ctx, None, prune=False)

    assert result.remote_changed == 1
    assert "f" in result.changed_paths


def test_refresh_persists_seeded_entries_before_a_throttle_interruption(
    tmp_path: Path, make_fake_drive
) -> None:
    # #33: seeding is per-directory and persisted, so if the walk wedges under throttle on
    # a later directory, the progress already made survives for the next run.
    import pytest

    from protonfs.drive import DriveThrottleError
    from protonfs.index import IndexStore

    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive()

    def wedging_walk(
        remote_root, on_directory=None, *, sleep=None, frontier=None, on_progress=None
    ):
        # First directory seeds and persists...
        on_directory([RemoteEntry(rel_path="run1/a", is_dir=False, size=4)])
        # ...then the next directory throttles past the retry budget.
        raise DriveThrottleError("remote is throttling `list /root/run2`")

    ctx.drive.walk = wedging_walk

    with pytest.raises(DriveThrottleError):
        refresh(ctx, None, prune=False)

    # A fresh IndexStore (what a re-run loads) sees the seeded entry -> progress not lost.
    reloaded = IndexStore(tmp_path)
    assert reloaded.get("run1/a") is not None
    assert reloaded.get("run1/a").local_state == "metadata-only"


def test_refresh_narrates(tmp_path: Path, make_fake_drive, recording_reporter_cls) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry("dump", is_dir=False, size=3)])
    rep = recording_reporter_cls()

    result = refresh(ctx, None, prune=False, reporter=rep)

    kinds = [c[0] for c in rep.calls]
    assert kinds[0] == "phase"
    assert "item" in kinds
    assert kinds[-1] == "done"
    assert result.seeded == 1


def test_refresh_never_seeds_git_metadata_from_drive(tmp_path: Path, make_fake_drive) -> None:
    # Drive may hold a .git uploaded before 3.1.0; indexing it would let pull write it
    # over this clone's own repository.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(walk_entries=[
        RemoteEntry(".git/config", is_dir=False, size=10),
        RemoteEntry("sub/.git", is_dir=False, size=10),
        RemoteEntry("run1/dump_0001", is_dir=False, size=100),
    ])

    result = refresh(ctx, None, prune=False)

    assert result.seeded == 1
    assert set(ctx.index.all()) == {"run1/dump_0001"}


def test_refresh_seeds_git_metadata_the_include_file_names(
    tmp_path: Path, make_fake_drive
) -> None:
    init_config(tmp_path, "/my-files/test")
    (tmp_path / ".protonfs" / "include").write_text(".git/\n")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive(walk_entries=[RemoteEntry(".git/config", is_dir=False, size=10)])

    refresh(ctx, None, prune=False)

    assert ctx.index.get(".git/config") is not None


def _walk_then_wedge(dirs: int, wedge: bool):
    """A walk that seeds `dirs` folders, reporting the frontier after each, then
    optionally throttles past the retry budget."""
    from protonfs.drive import DriveThrottleError

    def walk(remote_root, on_directory=None, *, sleep=None, frontier=None, on_progress=None):
        for i in range(dirs):
            on_directory([RemoteEntry(rel_path=f"run{i}/a", is_dir=False, size=4)])
            on_progress([(f"{remote_root}/run{j}", f"uid{j}") for j in range(i + 1, dirs + 1)])
        if wedge:
            raise DriveThrottleError("remote is throttling")
        return []

    return walk


def test_refresh_saves_progress_per_interval_not_per_folder(
    tmp_path: Path, make_fake_drive, monkeypatch
) -> None:
    from protonfs import index as index_mod
    from protonfs.index import IndexStore

    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive()
    ctx.drive.walk = _walk_then_wedge(20, wedge=False)
    monkeypatch.setattr(index_mod, "CHECKPOINT_INTERVAL_S", 10.0)
    monkeypatch.setattr(index_mod, "_monotonic", lambda: 0.0)  # no interval ever passes
    writes = []
    real_write = IndexStore._write_atomically
    monkeypatch.setattr(
        IndexStore, "_write_atomically",
        lambda self, data: (writes.append(1), real_write(self, data)),
    )

    result = refresh(ctx, None, prune=False)

    assert result.seeded == 20
    assert len(writes) <= 2


def test_an_interrupted_refresh_never_saves_its_frontier_ahead_of_the_index(
    tmp_path: Path, make_fake_drive, monkeypatch
) -> None:
    # a resume starts from the saved frontier, so it must never be past folders whose
    # seeded entries were not saved, or those entries are skipped for good
    import pytest

    from protonfs import index as index_mod
    from protonfs.drive import DriveThrottleError
    from protonfs.index import IndexStore

    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = make_fake_drive()
    ctx.drive.walk = _walk_then_wedge(5, wedge=True)
    monkeypatch.setattr(index_mod, "CHECKPOINT_INTERVAL_S", 10.0)
    monkeypatch.setattr(index_mod, "_monotonic", lambda: 0.0)

    with pytest.raises(DriveThrottleError):
        refresh(ctx, None, prune=False)

    reloaded = IndexStore(tmp_path)
    assert {f"run{i}/a" for i in range(5)} <= set(reloaded.all())
    saved = refreshstate.load_frontier(tmp_path, "/my-files/test")
    assert saved is not None and [tuple(x) for x in saved] == [("/my-files/test/run5", "uid5")]


def _drive_holding_one_folder(make_fake_drive):
    """A drive with `run5/{a,b}.ev` that, like proton-drive, refuses to list a file."""
    fake = make_fake_drive(
        walk_by_root={
            "/my-files/test/run5": [
                RemoteEntry("a.ev", is_dir=False, size=100),
                RemoteEntry("b.ev", is_dir=False, size=200),
            ]
        }
    )
    listed = fake.walk

    def walk(remote_root, **kwargs):
        if remote_root.endswith(".ev"):
            raise DriveNotAFolderError("Invalid link type. Expected: folder, found: file")
        return listed(remote_root, **kwargs)

    fake.walk = walk
    return fake


@pytest.mark.parametrize("persist", [True, False])
def test_refresh_file_only_another_machine_has_seeds_it(
    tmp_path: Path, make_fake_drive, persist: bool
) -> None:
    # Neither indexed nor on disk, so nothing local says the subpath is a file.
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = _drive_holding_one_folder(make_fake_drive)

    result = refresh(ctx, "run5/a.ev", prune=False, persist=persist)

    assert result.seeded == 1
    assert ctx.index.get("run5/a.ev").remote_path == "/my-files/test/run5/a.ev"
    assert ctx.index.get("run5/b.ev") is None


@pytest.mark.parametrize("command", ["pull --refresh", "pull --resolve", "ls --remote"])
def test_commands_accept_a_file_only_another_machine_has(
    tmp_path: Path, make_fake_drive, command: str
) -> None:
    init_config(tmp_path, "/my-files/test")
    ctx = load_context(tmp_path)
    ctx.drive = _drive_holding_one_folder(make_fake_drive)

    if command == "pull --refresh":
        assert pull(ctx, "run5/a.ev", None, dry_run=True, refresh=True).transferred_items == 1
    elif command == "pull --resolve":
        assert pull(ctx, "run5/a.ev", "remote", dry_run=True).transferred_items == 1
    else:
        assert list(remote_rel_paths(ctx, "run5/a.ev")) == ["run5/a.ev"]
