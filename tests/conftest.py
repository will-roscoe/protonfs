# tests/conftest.py
"""Shared test fixtures for protonfs command tests.

`FakeDrive` is a single configurable stand-in for `DriveClient` (D4.2), replacing
the per-file `_FakeDrive` copies. It is *configured*, never subclassed: pass an
`upload_result` to simulate an upload failure/skip, `walk_entries` (or
`walk_by_root`) for remote listings, `trash_listing` for `list("/trash")`, and
`version` / `authed` for the setup checks. Use the `make_fake_drive` fixture (a
factory) so tests need no imports.

`move` and `rename` relocate a landed file, keeping its revision and content, and
`trash` takes it out of its folder's listing (#197); `fail_trash` makes `trash` raise.
`fail_moves` / `fail_renames` make them raise; `ignored_moves` makes `move` report
success without moving anything, to exercise push's check of the listing afterwards.

Uploads follow proton-drive's real conflict rules (#144): an existing name with no
strategy fails as a name conflict, and a changed file only lands on its existing node
as a new revision (`merge`). Before #144 the fake let any upload overwrite, which is
how a push that never re-uploaded an appended file passed its regression test.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath

import pytest

from protonfs.drive import (
    DriveError,
    RemoteEntry,
    RemoteIdentity,
    TransferResult,
    downloaded_name,
)

# proton-drive 0.8.0's failure for an image this host has no codec to thumbnail (#183).
THUMBNAIL_ERROR = (
    "ValidationError: Failed to generate thumbnails (use --skip-thumbnails to upload "
    "without thumbnails): Image: format not supported on this machine (HEIC/AVIF/TIFF "
    "require the OS codec; AVIF encode needs an AV1 encoder)"
)


class FakeDrive:
    def __init__(
        self,
        *,
        walk_entries: list[RemoteEntry] | None = None,
        walk_by_root: dict[str, list[RemoteEntry]] | None = None,
        trash_listing: list[dict] | None = None,
        upload_result: TransferResult | None = None,
        download_result: TransferResult | None = None,
        dropped_files: set[str] | None = None,
        download_dropped_files: set[str] | None = None,
        remote_size_overrides: dict[str, int] | None = None,
        report_claimed_size: bool = True,
        version: str | None = "v0.4.6",
        authed: bool = True,
        folder_paths: dict[str, str] | None = None,
        node_uids: dict[str, str] | None = None,
        folder_search_complete: bool = True,
        no_thumbnail_codec: tuple[str, ...] = (),
        fail_moves: bool = False,
        fail_renames: bool = False,
        ignored_moves: bool = False,
        fail_trash: bool = False,
    ) -> None:
        # recorded calls
        self.upload_calls: list[tuple] = []
        self.download_calls: list[tuple] = []
        self.created_folders: list[tuple[str, str]] = []
        self.trashed: list[str] = []
        self.deleted: list[str] = []
        self.restored: list[str] = []
        self.emptied_trash_calls: int = 0
        self._folder_paths = folder_paths or {}
        self._node_uids = node_uids or {}
        self._folder_search_complete = folder_search_complete
        self.find_folder_calls: list[tuple[str, frozenset]] = []
        self.walk_roots: list[str] = []
        self.identity_calls: list[str] = []
        self.list_calls: list[str] = []
        # #183: the skip_thumbnails flag of each upload call, in order.
        self.thumbnail_skips: list[bool] = []
        # #185: the folder_strategy of each upload call ("merge" for a whole directory).
        self.folder_strategies: list[str | None] = []
        # #197: (sources, target_parent) per move call and (path, new_name) per rename.
        self.move_calls: list[tuple[tuple[str, ...], str]] = []
        self.rename_calls: list[tuple[str, str]] = []
        self._fail_moves = fail_moves
        self._fail_renames = fail_renames
        self._ignored_moves = ignored_moves
        self._fail_trash = fail_trash
        # configured responses
        self._walk_entries = walk_entries or []
        self._walk_by_root = walk_by_root
        self._trash_listing = trash_listing
        self._upload_result = upload_result
        self._download_result = download_result
        # #22 simulation: names proton-drive reports as transferred but that never land,
        # and per-name size overrides to simulate a truncated/partial upload on the remote.
        self._dropped_files = dropped_files or set()
        # #132 simulation: names proton-drive reports as transferred (not in
        # download_result.failures) but that never land locally.
        self._download_dropped_files = download_dropped_files or set()
        self._remote_size_overrides = remote_size_overrides or {}
        # #183 simulation: file suffixes (e.g. ".tif") this host has no thumbnail codec
        # for; such a file fails unless uploaded with skip_thumbnails.
        self._no_thumbnail_codec = no_thumbnail_codec
        # #144 simulation: a listing that carries no plaintext claimedSize (the shape the
        # #147 parse bug produced). Public so a test can flip it between two pushes.
        self.report_claimed_size = report_claimed_size
        # remote_parent -> {name: claimed_size} for files that actually landed.
        self._remote_files: dict[str, dict[str, int]] = {}
        # remote_parent -> {name: plaintext sha1} for files that landed with their real
        # content (not for a size override, whose content is unknown).
        self._remote_sha1: dict[str, dict[str, str]] = {}
        # "<remote_parent>/<name>" -> revision count of the node currently at that path.
        self.revisions: dict[str, int] = {}
        # "<remote_parent>/<name>" -> uid of the node's active revision (a fresh uid per
        # landed upload, as Drive assigns one per revision), and the landed bytes, so a
        # later download returns what was uploaded (#146: the remote manifest).
        self.revision_uids: dict[str, str] = {}
        self._remote_content: dict[str, bytes] = {}
        self._revision_counter = 0
        self._version = version
        self._authed = authed

    def version(self):
        return self._version

    def is_authenticated(self):
        return self._authed

    def upload(
        self, local_paths, remote_parent, file_strategy=None, folder_strategy=None,
        skip_thumbnails=False,
    ):
        self.upload_calls.append(
            (tuple(str(p) for p in local_paths), remote_parent, file_strategy)
        )
        self.thumbnail_skips.append(skip_thumbnails)
        self.folder_strategies.append(folder_strategy)
        # #185: a directory uploads recursively, each file into the matching subfolder
        # (proton-drive creates the folders; with -d merge it merges into existing ones).
        by_parent: dict[str, list[Path]] = {}
        for p in map(Path, local_paths):
            if p.is_dir():
                for f in sorted(p.rglob("*")):
                    if f.is_file():
                        sub = f.parent.relative_to(p.parent).as_posix()
                        by_parent.setdefault(f"{remote_parent}/{sub}", []).append(f)
            else:
                by_parent.setdefault(remote_parent, []).append(p)
        if self._upload_result is not None:
            for parent, paths in by_parent.items():
                self._land(paths, parent, file_strategy, self._upload_result, set(), {})
            return self._upload_result
        total = TransferResult(0, 0, 0, [])
        for parent, paths in by_parent.items():
            result = self._upload_into(paths, parent, file_strategy, skip_thumbnails)
            total.transferred_items += result.transferred_items
            total.skipped_items += result.skipped_items
            total.failed_items += result.failed_items
            total.failures += result.failures
        return total

    def _upload_into(self, local_paths, remote_parent, file_strategy, skip_thumbnails):
        bucket = self._remote_files.setdefault(remote_parent, {})
        unthumbnailable = [
            p for p in local_paths
            if not skip_thumbnails and Path(p).suffix.lower() in self._no_thumbnail_codec
        ]
        result, skipped, renamed = self._resolve_conflicts(
            [p for p in local_paths if p not in unthumbnailable], bucket, file_strategy
        )
        for p in unthumbnailable:
            result.failed_items += 1
            result.failures.append({"name": Path(p).name, "error": THUMBNAIL_ERROR})
        self._land(local_paths, remote_parent, file_strategy, result, skipped, renamed)
        return result

    def _land(self, local_paths, remote_parent, file_strategy, result, skipped, renamed):
        # Model what actually lands on the remote: every uploaded file EXCEPT the ones
        # proton-drive reported as failures and the ones configured as silently dropped.
        bucket = self._remote_files.setdefault(remote_parent, {})
        failed = {f["name"] for f in result.failures}
        sha1s = self._remote_sha1.setdefault(remote_parent, {})
        for p in local_paths:
            name = Path(p).name
            if name in failed or name in skipped or name in self._dropped_files:
                continue
            name = renamed.get(name, name)
            key = f"{remote_parent}/{name}"
            if file_strategy == "replace" and name in bucket:
                self.trashed.append(key)
                self.revisions[key] = 0
            self.revisions[key] = self.revisions.get(key, 0) + 1
            self._revision_counter += 1
            self.revision_uids[key] = f"rev-{self._revision_counter}"
            if name in self._remote_size_overrides:
                bucket[name] = self._remote_size_overrides[name]
                sha1s.pop(name, None)
                self._remote_content.pop(key, None)
            else:
                try:
                    data = Path(p).read_bytes()
                except OSError:
                    data = b""
                bucket[name] = len(data)
                sha1s[name] = hashlib.sha1(data).hexdigest()
                self._remote_content[key] = data

    def _resolve_conflicts(self, local_paths, bucket, file_strategy):
        """proton-drive's conflict semantics (cli-drive@0.5.0 under --json, #144): an
        upload onto an existing name with no strategy FAILS as a name conflict; `merge`
        adds a revision to the existing node; `replace` trashes it and creates a new one
        (see `upload`); `keep-both` lands under a free alternative name; `skip` leaves it.
        Returns ``(result, skipped_names, renamed)``."""
        failures, skipped_names, renamed = [], set(), {}
        for p in local_paths:
            name = Path(p).name
            if name not in bucket or file_strategy in ("merge", "replace"):
                continue
            if file_strategy == "skip":
                skipped_names.add(name)
            elif file_strategy == "keep-both":
                stem, dot, ext = name.partition(".")
                renamed[name] = f"{stem} (1){dot}{ext}"
            else:
                failures.append(
                    {"name": name, "error": f'Name conflict on "{name}" (file) already exists'}
                )
        result = TransferResult(
            len(local_paths) - len(failures) - len(skipped_names),
            len(skipped_names),
            len(failures),
            failures,
        )
        return result, skipped_names, renamed

    def remote_identities(self, remote_parent):
        self.identity_calls.append(remote_parent)
        bucket = self._remote_files.get(remote_parent, {})
        sha1s = self._remote_sha1.get(remote_parent, {})
        return {
            name: RemoteIdentity(
                claimed_size=size if self.report_claimed_size else None,
                sha1=sha1s.get(name) if self.report_claimed_size else None,
                revision=self.revision_uids.get(f"{remote_parent}/{name}"),
            )
            for name, size in bucket.items()
        }

    def list_with_backoff(self, remote_path, **_kwargs):
        """Raw `filesystem list` entries for one directory: sub-folders (created, or
        implied by files landed beneath them) and files, in cli-drive@0.8.0's shape."""
        path = remote_path.rstrip("/")
        self.list_calls.append(path)
        folders = {name for parent, name in self.created_folders if parent.rstrip("/") == path}
        for parent in self._remote_files:
            if parent.startswith(path + "/"):
                folders.add(parent[len(path) + 1:].split("/", 1)[0])
        entries = [
            {"name": {"ok": True, "value": name}, "type": "folder"} for name in sorted(folders)
        ]
        sha1s = self._remote_sha1.get(path, {})
        for name, size in self._remote_files.get(path, {}).items():
            rev = {"uid": self.revision_uids.get(f"{path}/{name}")}
            if self.report_claimed_size:
                rev["claimedSize"] = size
                if name in sha1s:
                    rev["claimedDigests"] = {"sha1": sha1s[name]}
            entries.append(
                {"name": {"ok": True, "value": name}, "type": "file", "activeRevision": rev}
            )
        return entries

    def download(
        self, remote_paths, local_folder, file_strategy=None, folder_strategy=None,
        payload_bytes=None,
    ):
        self.download_calls.append((tuple(remote_paths), str(local_folder), file_strategy))
        result = (
            self._download_result
            if self._download_result is not None
            else TransferResult(len(remote_paths), 0, 0, [])
        )
        failed = {f["name"] for f in result.failures}
        for remote_path in remote_paths:
            name = remote_path.rsplit("/", 1)[-1]
            if name in failed or name in self._download_dropped_files:
                continue
            content = self._remote_content.get(remote_path, b"downloaded")
            # proton-drive lands a file under a locally safe name (q?.dat -> q_.dat)
            (Path(local_folder) / downloaded_name(name)).write_bytes(content)
        return result

    def _relocate(self, parent: str, name: str, new_parent: str, new_name: str) -> None:
        """Move one landed file's node, keeping its revision and content."""
        old_key, new_key = f"{parent}/{name}", f"{new_parent}/{new_name}"
        self._remote_files.setdefault(new_parent, {})[new_name] = (
            self._remote_files[parent].pop(name)
        )
        sha1 = self._remote_sha1.get(parent, {}).pop(name, None)
        if sha1 is not None:
            self._remote_sha1.setdefault(new_parent, {})[new_name] = sha1
        for table in (self.revisions, self.revision_uids, self._remote_content):
            if old_key in table:
                table[new_key] = table.pop(old_key)

    def move(self, remote_paths, target_parent):
        """`filesystem move`: per-node results; a missing source or a name already taken
        at the target fails that node only."""
        self.move_calls.append((tuple(remote_paths), target_parent))
        if self._fail_moves:
            raise DriveError("simulated move failure")
        results = []
        for source in remote_paths:
            parent, name = source.rsplit("/", 1)
            if self._ignored_moves:
                results.append({"ok": True})
            elif name not in self._remote_files.get(parent, {}):
                results.append({"ok": False, "error": f"{source} not found"})
            elif name in self._remote_files.get(target_parent, {}):
                results.append({"ok": False, "error": f'"{name}" already exists'})
            else:
                self._relocate(parent, name, target_parent, name)
                results.append({"ok": True})
        return results

    def rename(self, remote_path, new_name):
        self.rename_calls.append((remote_path, new_name))
        if self._fail_renames:
            raise DriveError("simulated rename failure")
        parent, name = remote_path.rsplit("/", 1)
        bucket = self._remote_files.get(parent, {})
        if name not in bucket:
            raise DriveError(f"{remote_path} not found")
        if new_name in bucket:
            raise DriveError(f'"{new_name}" already exists')
        self._relocate(parent, name, parent, new_name)
        return {"ok": True}

    def create_folder(self, parent_path, name):
        self.created_folders.append((parent_path, name))
        return {}

    def walk(self, remote_root, on_directory=None, *, sleep=None, frontier=None, on_progress=None):
        self.walk_roots.append(remote_root)
        self.walk_frontier = frontier  # record what refresh passed (resume vs fresh)
        if self._walk_by_root is not None:
            entries = list(self._walk_by_root.get(remote_root, []))
        else:
            entries = list(self._walk_entries)
        # Simulate the per-directory seeding callback (#33): group file entries by parent
        # directory and invoke the callback once per group, so incremental-persistence
        # behaviour is exercised the same way the real walk drives it.
        if on_directory is not None:
            from collections import defaultdict

            groups: dict[str, list] = defaultdict(list)
            for entry in entries:
                if not entry.is_dir:
                    parent = entry.rel_path.rsplit("/", 1)[0] if "/" in entry.rel_path else ""
                    groups[parent].append(entry)
            for parent in groups or {"": []}:
                on_directory(groups[parent])
        # Simulate a walk that ran to completion: the frontier drains to empty, so a caller
        # persisting progress ends with an empty frontier (refresh then clears its state).
        if on_progress is not None:
            on_progress([])
        return entries

    def trash(self, remote_paths):
        if self._fail_trash:
            raise DriveError("simulated trash failure")
        self.trashed.extend(remote_paths)
        # #197: a trashed file leaves its folder's listing
        for path in remote_paths:
            parent, name = path.rsplit("/", 1)
            self._remote_files.get(parent, {}).pop(name, None)
            self._remote_sha1.get(parent, {}).pop(name, None)
        return [{"ok": True} for _ in remote_paths]

    def delete(self, remote_paths):
        self.deleted.extend(remote_paths)
        return [{"ok": True} for _ in remote_paths]

    def restore(self, remote_paths):
        self.restored.extend(remote_paths)
        return [{"ok": True} for _ in remote_paths]

    def list(self, remote_path):
        if remote_path == "/trash":
            if self._trash_listing is not None:
                return self._trash_listing
            return [
                {"name": {"ok": True, "value": PurePosixPath(p).name}, "type": "file"}
                for p in self.trashed
            ]
        return []

    def list_trash(self, timeout=None):
        return self.list("/trash")

    def node_uid(self, remote_path):
        return self._node_uids.get(remote_path)

    def find_folder_paths(self, root, wanted, **kwargs):
        self.find_folder_calls.append((root, frozenset(wanted)))
        found = {u: p for u, p in self._folder_paths.items() if u in wanted}
        return found, self._folder_search_complete

    def empty_trash(self):
        self.emptied_trash_calls += 1


@pytest.fixture
def make_fake_drive():
    """Factory fixture: `make_fake_drive(walk_entries=..., upload_result=...)`."""

    def _make(**kwargs) -> FakeDrive:
        return FakeDrive(**kwargs)

    return _make


@pytest.fixture
def first_index_save_fails(monkeypatch):
    """Fail the test's first index save with an I/O error and let later saves through,
    the way one rename on a FUSE mount failed mid-command (#170). Returns the list of
    attempted saves (``False`` = failed)."""
    import errno

    from protonfs.index import IndexStore

    real_write = IndexStore._write_atomically
    attempts: list[bool] = []

    def flaky(self, data):
        if not attempts:
            attempts.append(False)
            raise OSError(errno.EIO, "simulated failed index save")
        attempts.append(True)
        return real_write(self, data)

    monkeypatch.setattr(IndexStore, "_write_atomically", flaky)
    return attempts


class RecordingReporter:
    """A fake :class:`~protonfs.reporting.Reporter` that records every call it
    receives instead of rendering, so command-core tests can assert on narration
    without a real stream/TTY. Use via the `recording_reporter_cls` fixture."""

    def __init__(self):
        self.calls = []

    def phase(self, name, **f):
        self.calls.append(("phase", name))

    def progress(self, d, t, **f):
        self.calls.append(("progress", d, t))

    def show(self, p):
        return p

    def item(self, a, p, to=None):
        self.calls.append(("item", p if to is None else f"{p} -> {to}"))

    def warn(self, m, shown=None):
        self.calls.append(("warn", m))

    def done(self, m, **f):
        self.calls.append(("done", m))

    import contextlib

    @contextlib.contextmanager
    def timed(self, name):
        self.calls.append(("phase", name))
        yield
        self.calls.append(("done", name))


@pytest.fixture
def recording_reporter_cls():
    """Return the `RecordingReporter` class for tests to instantiate."""
    return RecordingReporter


@pytest.fixture(autouse=True)
def _reset_protonfs_logger():
    """Undo `configure_logging`'s global logger mutation after each test.

    `configure_logging` (protonfs.logs) clears and replaces the ``protonfs`` logger's
    handlers and sets ``propagate = False`` so console/event-log output doesn't leak
    to the real root logger. Any test that invokes the CLI (and so runs the group
    callback) leaves that mutation in place for the rest of the process, which breaks
    unrelated tests relying on ``caplog`` (attached to the root logger) to see
    ``protonfs.*`` records. Snapshot and restore around every test.
    """
    import logging

    logger = logging.getLogger("protonfs")
    handlers = list(logger.handlers)
    level = logger.level
    propagate = logger.propagate
    root_level = logging.getLogger().level
    yield
    logger.handlers[:] = handlers
    logger.setLevel(level)
    logger.propagate = propagate
    # -vvvv raises the ROOT logger to DEBUG; restore it too.
    logging.getLogger().setLevel(root_level)
    # And drop any Reporter a CLI test installed: it captured that test's (now dead)
    # stderr stream, and command cores resolve get_reporter() -- a leaked live
    # reporter would write into a closed CliRunner buffer in a later test.
    from protonfs.reporting import null_reporter, set_reporter

    set_reporter(null_reporter())


@pytest.fixture(autouse=True)
def no_real_proton_drive(request, monkeypatch, tmp_path_factory):
    """Fail any test that runs the real proton-drive binary.

    A test that loads a context and forgets to swap in ``make_fake_drive`` gets the real
    ``DriveClient``. On a machine with proton-drive installed that quietly talks to the
    developer's own Drive (and took minutes); without it, it degrades to a DriveError and
    passes, so CI never noticed. The default binary is pointed at a stub that records
    any call. ``test_live_*`` modules, which mean to reach Drive, are exempt.
    """
    if request.node.path.name.startswith("test_live"):
        yield
        return
    stub_dir = tmp_path_factory.mktemp("no-proton-drive")
    calls = stub_dir / "calls"
    stub = stub_dir / "proton-drive"
    stub.write_text(f"#!/bin/sh\necho \"$*\" >> '{calls}'\nexit 97\n")
    stub.chmod(0o755)
    monkeypatch.setenv("PROTONFS_DRIVE_BIN", str(stub))
    yield
    if calls.exists():
        pytest.fail(
            "test ran the proton-drive binary (use make_fake_drive): "
            + calls.read_text()[:300]
        )


@pytest.fixture(autouse=True)
def no_clock_probe(request, monkeypatch):
    """Keep upload's clock check off the network: Proton's clock reads the same as ours.

    Tests of the check patch ``protonfs.drive.proton_clock_offset`` themselves;
    ``test_live_*`` modules measure the real offset.
    """
    if not request.node.path.name.startswith("test_live"):
        monkeypatch.setattr("protonfs.drive.proton_clock_offset", lambda: 0.0)


@pytest.fixture(autouse=True)
def checkpoint_every_call(monkeypatch):
    """Make every IndexStore.checkpoint() save, as before 3.1.0 throttled it, so the
    tests of what each progress save records still see one per folder or batch. Tests
    of the throttle itself set CHECKPOINT_INTERVAL_S back."""
    monkeypatch.setattr("protonfs.index.CHECKPOINT_INTERVAL_S", 0.0)


@pytest.fixture(autouse=True)
def no_keyring_bootstrap(monkeypatch):
    """Keep the keyring bootstrap out of every test that does not target it.

    Without this, any test that exercises DriveClient would reach
    protonfs.secretservice, and on a developer's Linux box that can start a real
    dbus-daemon and gnome-keyring as a side effect of running the suite.
    tests/test_secretservice.py clears this to test the bootstrap itself.
    """
    monkeypatch.setenv("PROTONFS_NO_KEYRING_BOOTSTRAP", "1")


_BLOCKED_CRONTAB = """#!/bin/sh
echo "crontab is blocked in the test suite (tests/conftest.py); inject a runner" >&2
exit 1
"""


@pytest.fixture(scope="session")
def _blocked_crontab_dir(tmp_path_factory) -> Path:
    bin_dir = tmp_path_factory.mktemp("blocked-crontab")
    script = bin_dir / "crontab"
    script.write_text(_BLOCKED_CRONTAB)
    script.chmod(0o755)
    return bin_dir


@pytest.fixture(autouse=True)
def no_real_crontab(monkeypatch, _blocked_crontab_dir):
    """Put a failing ``crontab`` first on PATH, so no test can edit the user's crontab.

    Schedule tests inject a FakeCrontab; a test that reaches the real runner instead
    now fails on the blocked binary rather than appending a line that points at a
    pytest temp dir (239 such lines once piled up in a developer's crontab).
    """
    monkeypatch.setenv("PATH", f"{_blocked_crontab_dir}{os.pathsep}{os.environ.get('PATH', '')}")
