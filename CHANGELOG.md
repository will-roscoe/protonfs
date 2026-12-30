# Changelog

All notable changes to protonfs are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versioning
follows [Semantic Conventions](https://semver.org/) via the automated
`auto-release.yml` pipeline (issue #31): every merge to `main` is classified
from its Conventional Commit messages and, if warranted, tagged automatically.

## [Unreleased]

## [3.4.1] - 2026-12-30

### Bug fixes

- pull accepts Drive-only file paths, rm --force confirms the UID, schedule resolves its crontab runner at call time (#242)

## [3.4.0] - 2026-11-15

### Features

- storage analysis (du), store discovery from subdirectories, trash and migrate-lfs fixes (#238)

## [3.3.3] - 2026-11-12

### Bug fixes

- **pull**: verify downloads in staging, restore local deletions under --resolve (#229) (#230)

## [3.3.2] - 2026-11-12

### Bug fixes

- pull --refresh takes file PATHs and downloads files changed only on Drive (#228)

## [3.3.1] - 2026-10-31

### Bug fixes

- **paths**: expand quoted glob PATHs in status, ls, offload and prune (#225)

## [3.3.0] - 2026-10-31

### Features

- handle a host clock running ahead of Proton's (refuse, or correct with clock_skew) (#223)

### Build

- **ci**: test Python 3.14 and 3.15 (#224)

## [3.2.0] - 2026-10-24

### Features

- setup --remote-root PATH sets up a new store without a prompt (#222)

## [3.1.1] - 2026-10-23

### Bug fixes

- paths holding [ ] * ? { reach proton-drive literally, and a failed call is an error (#220)

## [3.1.0] - 2026-10-23

### Upgrade notes

- **Ignore and include rules now apply to downloads too.** `pull` never downloads a file the store's `.protonfs/ignore`/`include` rules exclude, and says how many it left on Drive; `refresh` never indexes one; `status` and `ls` leave them out, so an excluded file on Drive no longer makes `status` exit 1. Excluding files you already hold deletes nothing, locally or on Drive, and their index entries are kept so bringing them back into scope resumes where it left off.
- **`.git` no longer syncs.** protonfs never uploads, downloads or indexes a path with a `.git` segment (a repository's metadata, or a submodule's `.git` file) unless `.protonfs/include` names `.git`. A `.git` an earlier version pushed stays on Drive and is never pulled back; `protonfs rm -r .git` moves it to the Drive trash without touching the local repository.

### Features

- protonfs import and export (git <-> store), and the published 3.x contract (#208)

### Documentation

- date the #197 additions to 3.0.0, the release they shipped in (#204)

## [3.0.0] - 2026-10-20

### Upgrade notes

- **3.0.0 is a major release by accident.** A breaking change in #203 was withdrawn before merge, but its `BREAKING CHANGE:` footer stayed in the squash commit's message and the release tooling cut a major. Nothing breaks relative to 2.6.0; there is nothing to do when upgrading. Features documented as "added in 2.7.0" before this release shipped in 3.0.0; 2.7.0 was never released

### Bug fixes

- **pull**: a file the index records but the scan skipped while it still exists on disk (now ignored, say) is never downloaded over, so pull cannot overwrite it with Drive's copy (#197)

### Features

- **pull**: `--no-restore` leaves files this machine held that are now gone locally (deleted, or moved away) alone instead of downloading them back to their old paths, and counts them as `local-deleted=N` in the summary. A scheduled `sync` (pull, then push) with it no longer undoes local deletions and moves before push can apply them. A PATH given literally that names one such file is still restored. Restoring stays the default: without a Drive listing such a file is `remote-only` and `pull` brings it back, as before (#197)
- **push**: a file moved or renamed locally is moved or renamed on Drive (`filesystem move`/`rename`) instead of uploaded again at its new path, so no data is re-sent and the Drive node keeps its version history and share links. Push pairs each new file with a file this machine held that is now gone locally and has the same sha256, size and whole-second mtime (a move keeps the mtime; a file regenerated with the same bytes does not), one-to-one; empty files never pair: among identical files a pair with the same name wins, then one in the same folder, and anything still ambiguous is uploaded. Each move is checked against a listing of the target folder; one that fails or does not show there falls back to an upload, and the old path stays indexed. The index entry is re-keyed with its checksums kept, and the remote manifest drops the old path and records the new one. The summary counts them as `moved=N` A move that landed on Drive before an interrupted push saved its index is recognised on the next push, and a node whose rename failed after its move is moved back (#197)
- **push**: `--deletions trash` (or `defaults.deletions = "trash"`, or `schedule --deletions trash` for a push or sync job; deliberately no environment variable) moves the Drive copy of each file deleted locally to the Drive trash, confirms with a listing that it is gone, and drops it from the index and the remote manifest; the summary counts them as `trashed=N` and `--dry-run` lists them. The default stays `keep`. A path now ignored is never trashed. The trash step is refused, with nothing trashed and exit 1, when every file held in scope is gone, and, unless `--allow-mass-delete`, when a whole top-level directory vanished or a run would trash more than 500 files, or more than 10 and more than 5% of the files held on this machine (offloaded entries do not count) (#197)
- **schedule**: `--add --no-restore` passes `--no-restore` to a pull or sync job's pull. `--add` for a `sync` job prints a note on what its options leave implicit: without `--no-restore` each run's pull restores files deleted or moved locally, so push never sees them; with it, a `keep` deletion policy leaves files deleted locally on Drive; and without `--resolve` a file changed on both sides is reported and left alone each run (#197)
- **push**: the summary line also counts the files deleted locally that it left on Drive, as `local-deleted=N`, next to `moved=` and `trashed=`, so a scheduled run that touched many files shows in one line of its log (#197)
- apply local moves on Drive, opt-in trash for local deletions, and pull --no-restore (#203)

## [2.6.0] - 2026-10-15

### Features

- **doctor**: reports where proton-drive keeps its cache and which filesystem it is on, and warns when that is a network mount (GlusterFS, NFS, Lustre, GPFS, CIFS). proton-drive reads and writes its sqlite cache on every call; on an HPC login node with a GlusterFS home, a listing that took 8 s with the cache on local disk ran past a 600 s timeout (#178)
- **drive**: `PROTONFS_DRIVE_CACHE_HOME` moves proton-drive's cache to a local directory: protonfs passes it to proton-drive as `XDG_CACHE_HOME`, so the cache lands in `$PROTONFS_DRIVE_CACHE_HOME/proton-drive-cli`. proton-drive creates the directory itself, so a location under `/tmp` survives being wiped, which replaces the symlink and the `@reboot`/hourly `mkdir -p` crontab entries the affected host needed. `protonfs schedule --add` records the value and exports it from the job's wrapper, so cron jobs get it too; re-add existing jobs after setting it (#178)
- **doctor**: warn when proton-drive's cache is on a network filesystem, and let protonfs move it (#196)

## [2.5.1] - 2026-10-15

### Upgrade notes

- **proton-drive pin bump 0.8.0 -> 0.9.0**: new installs and `protonfs upgrade` now fetch proton-drive 0.9.0 (released 2026-10-05). The commands, options and `--json` output protonfs uses are unchanged from 0.8.0, so nothing in protonfs depends on the bump. 0.8.0 and older stay installable via `PROTONFS_DRIVE_VERSION`. SHA-512 pins come from downloading and hashing each supported platform build (linux-x64, linux-arm64, darwin-x64, darwin-arm64) and checking it against upstream's manifest

### Features

- **drive**: reading the installed proton-drive version no longer waits for proton-drive's own update check. Since cli-drive 0.8.0, `proton-drive version` prints its banner and then fetches proton.me's release manifest, with a 5 s timeout, to print an update hint; protonfs reads the version on every push and pull to choose its conflict-strategy names. It now stops after the banner, which takes 0.07 s instead of 0.2-0.3 s with 0.9.0 on a normal connection, and 0.11 s instead of 5.07 s when proton.me does not answer. `doctor` no longer repeats proton-drive's "a newer version is available" hint, which pointed past the version protonfs pins; its upstream check still reports newer releases

### Performance

- **drive**: pin proton-drive 0.9.0 and skip its update check when reading the version (#194)

## [2.5.0] - 2026-10-15

### Features

- **push**: `defaults.skip_thumbnails` (env `PROTONFS_SKIP_THUMBNAILS`) uploads every file without a thumbnail, passing proton-drive's `--skip-thumbnails`. Off by default (#183)

- **push**: a first push of many small folders starts far fewer proton-drive processes. A directory whose every file is new and being pushed, with nothing ignored, held back or already indexed in it, goes up whole in one `filesystem upload -d merge` call, several such directories sharing a call up to `batch_size` files as long as no file name repeats in it, and proton-drive creates the subfolders. A directory is checked again just before its call, and goes up file by file if anything appeared in it since the scan. Each remote folder is created at most once per push; before, every path segment was created again for every folder. Every file is still verified at its own path in a listing of its folder. Progress lines now also show bytes sent across the whole push. On a test tree of 3 date folders under `photos/2019/` with `batch_size` 4, a first push made 13 proton-drive calls, against 20 for the same tree with 2.4.1's per-folder push. For the reported library (17,700 files in 1,123 date folders) that is roughly 1,240 calls instead of 5,600 (#185)

### Bug fixes

- **push**: an image proton-drive cannot thumbnail on this host (HEIC, AVIF or TIFF with no OS codec) is uploaded again without a thumbnail, after a warning, instead of failing. Before, each such file failed on every push and never reached Drive: on a headless Debian server, 158 TIFF scans (about 19 GiB) were re-sent and refused on every scheduled run (#183)

- **drive**: an upload or download that runs out of time is no longer reported as throttling. Each call's timeout now grows with the data it carries, at least its size over `PROTONFS_TRANSFER_MIN_RATE` (default 512 KiB/s, so 1 GiB gets about 34 minutes), and `PROTONFS_TRANSFER_TIMEOUT` (default 300 s) is the minimum. A call that does time out is retried at once with twice the time; proton-drive skips the files that already landed, so only the one cut off is sent again. If every attempt times out, the error says how long it waited and how much data the call carried, and names the settings to change. Before, a batch holding several GiB over a slow uplink was retried with the same 300 s until it was abandoned as "remote is throttling" (#184)

### Documentation

- **reference**: `defaults.batch_size` and `PROTONFS_BATCH_SIZE` now have reference entries; the transfer-timeout error from #184 tells users to lower `PROTONFS_BATCH_SIZE`, and nothing documented it
- **reference**: document defaults.batch_size and PROTONFS_BATCH_SIZE
- **contributing**: say which commit messages decide a release

## [2.4.1] - 2026-10-09

### Bug fixes

- **drive**: transfers work with proton-drive 0.8.0, which renamed its conflict strategies. protonfs passed the 0.4.6-0.7.0 names, so every push that re-uploaded a changed file as a revision (`-f merge`, now `create-new-revision`) or updated the remote manifest aborted part-way, and every pull failed (`download -f replace`, now `remove`; `keep-both` is now `rename` in both directions). The names are now translated for 0.8.0 and later when the command is built; older binaries are unchanged (#179)
- **drive**: translate conflict-strategy names for proton-drive 0.8.0

### Documentation

- **changelog**: proton-drive 0.8.0 conflict-strategy names (#179)

## [2.4.0] - 2026-10-05

### Features

- **push**: `--min-age DURATION`, a settle window: a file modified more recently than this is held back (counted as `unsettled=`, not a failure) and pushed by a later run once it has settled, so a file still being written is never uploaded part-way and left as a permanent conflict (#168). `protonfs schedule --add --command push --min-age 2h` passes it to a scheduled push. Default `0` holds nothing back
- **verify**: `--index` checks this machine's index against Drive without reading local files, with one listing per remote directory and offloaded entries first. `--repair` applies what the check proves: an entry whose local copy is still here but whose Drive copy is missing or different is dropped, so the next push uploads it again. An entry whose file is gone but whose Drive copy is larger, such as a git-LFS stub indexed as content, is rewritten to describe Drive's copy. A Drive-only copy that is shorter, different or gone is reported and never rewritten (#169)
- **upgrade**: re-verifies an index recorded under an older check level against Drive, the same way `verify --index --repair` does. An index written by an earlier release is checked once. A release that makes a check stricter raises the level, so existing entries meet the stricter check too. A throttled Drive is reported, the rest of the upgrade stands, and the next upgrade tries again (#169)
- **push**, **offload**: the file PATHs given on one command line share a single pass. Each remote directory is listed once and the index is saved once per directory, instead of a full pass (an index scan, a listing and an index save) per file. Offloading a retention script's list of 256 files from one directory took about 64 s a file this way, against about 19 s for one pass. Directory and pattern PATHs are unchanged (#171)
- **push**: --min-age settle window holds back files still being written (#168)
- **cli**: push and offload handle all file PATHs in one pass (#171) (#174)
- **index**: re-verify entries recorded under weaker checks; verify --index (#169) (#176)

### Bug fixes

- **push**: a file whose first push under-delivered, because it grew during the upload or the transfer was cut short, no longer turns into a permanent conflict. The next push recognises the short copy on Drive as this file's own, either because it is a byte-prefix of the local file or because the failed push recorded the remote revision it uploaded, and uploads the local file as a new revision of it. Files already stuck this way are recovered by the prefix check, with no `--resolve` (#168)
- **index**: a save whose temp file is gone by the time of the rename, as happens on a glusterfs FUSE mount, is written again and retried instead of aborting the command. A save that still fails part-way through `push`, `pull` or `offload` is logged and the run carries on; the save at the end persists everything, and is the one that fails the command if it cannot (#170)
- **index**: retry a save whose temp file vanished, and make progress saves non-fatal (#170) (#173)
- **push**: replace this file's own short copy on Drive with a revision, not a permanent conflict (#168) (#175)

### Documentation

- point the docs badges at the ghtools status branch and put the logo on the card

### CI

- **ghtools**: adopt ghtools
- **codecov**: allow a 2-point project coverage drop, via ghtools's rendered policy

## [2.3.0] - 2026-09-24

### Features

- **manifest**: `defaults.manifest` is on by default. A repo without a manifest yet is warned by `push`/`rm` until `protonfs verify --repair` builds one; set it to `false` to opt out

### Bug fixes

- **schedule**: a push job whose scope merely overlaps an offload or prune job is a warning, not an error; only the identical scope is refused. A repo-wide push alongside a prune of finished runs is the normal setup, and the two already take turns under the repo lock

### Features

- **manifest**: maintain the remote manifest by default (#161)

### Bug fixes

- **schedule**: warn, not refuse, when a push job only overlaps an offload or prune (#162)

## [2.2.1] - 2026-09-24

### Bug fixes

- **status/ls**: a file this machine held that is now gone locally is `remote-only` again when Drive is not listed, as before 2.0.0, and `pull` restores it as before; 2.0.0 had renamed it `local-deleted`. `local-deleted` is back to meaning a local deletion seen against a Drive listing

### Bug fixes

- **status**: report a held file gone locally as remote-only again without a listing (#160)

## [2.2.0] - 2026-09-23

### Features

- **offload**: a settle window. A file modified within `--min-age` (default `1d`) is never offloaded and is reported as `skipped_unsettled`; a file pushed while still inside the window is re-verified against Drive even under `--no-verify` (#158)
- **prune**: new command, a retention policy through offload. It pushes first; then, per directory, it keeps the newest `--keep` (default 10) tracked files and offloads any other file unmodified for `--min-age`. Every deletion keeps offload's live verification and guards, and the run holds the repo lock (#158)
- **schedule**: `offload` and `prune` jobs with `--min-age`/`--keep`. A new job that would fight an existing one on overlapping files is refused, or added with a warning; the rules are in the command help and docs. Jobs on one repo now share a lock and take turns instead of failing on the repo lock (#158)

### Features

- **schedule**: schedule offload and a retention prune, with a settle rule and job-conflict checks (#159)

## [2.1.0] - 2026-09-23

### Features

- **manifest**: a remote manifest per synced root, `<remote_root>/.protonfs/manifest.json`, recording every file protonfs verified on Drive (plaintext size, sha256, sha1, the uid of the verified Drive revision) with a `generation` counter. It is a cache, never an authority. It is created only from a full listing (`protonfs verify --repair`). It is kept current by `push`/`rm` when `defaults.manifest` is on (off by default) and never records an unverified upload. `offload` never reads it (#146)
- **verify**: new command. It checks the manifest against a full remote listing (exit 1 when entries are missing from Drive or differ), reports files the manifest does not list, and says which generation this host's index was reconciled with. `--repair` rewrites the manifest to match Drive (#146)
- **pull**: with an empty index (a fresh clone), seeds the index from the remote manifest when there is one, instead of stopping with "run refresh first", and says that files the manifest does not list are not included. In a repo that maintains a manifest, notes when another host has changed it since this index was reconciled (#146)
- **config**: `defaults.manifest` / `PROTONFS_MANIFEST`, and `PROTONFS_NO_MANIFEST` to switch every manifest read and write off on one host (#146)

### Bug fixes

- **offload**, **refresh**, **status**/**ls**: nothing under `.protonfs/` is treated as data, so an older host that indexed the remote manifest cannot offload or report it (#146)

### Features

- **manifest**: keep a remote manifest of what protonfs verified on Drive (#157)

## [2.0.0] - 2026-09-23

### Upgrade notes

- **Breaking — sync-state vocabulary (#150)**: `synced` is renamed `locally-indexed` in `status` output, `status --format json` keys and `ls` output. Without `--remote` nothing is checked on Drive, and the old name read as "verified on Drive". `ls --state synced` is still accepted, with a warning, until the next major release. Exit codes are unchanged
- **Breaking — `remote-only` needs a remote view (#150)**: a file this machine held that is now missing locally is reported `local-deleted` when Drive was not checked; it used to be called `remote-only`, which claimed it was on Drive. `remote-only` is now only reported by `status --remote`/`ls --remote`. A bare `pull` restores these files exactly as before

### Features

- **status**: `--remote` walks Drive and classifies against it; a failed or throttled walk is an error rather than a silent fall-back to the index-only answer. `--format json` gains `"remote": true|false` (#150)

### Features

- **status**: name each sync state for what was actually checked (#156)

## [1.12.3] - 2026-09-23

### Bug fixes

- **push**: a file that changed locally since this machine pushed it is now re-uploaded as a new revision of its Drive file (proton-drive's `merge`), so version history keeps the earlier copy. Before, proton-drive rejected the upload as a name conflict and push reported "a different file already exists", so an appended file was never re-uploaded without `--resolve` (#144). A remote copy that changed too is still reported as a conflict
- **push**: a remote copy whose listing reports no plaintext size is no longer indexed (or adopted) as delivered. The file is still uploaded, but reported as an `unverified` failure (exit 1) and left out of the index, so `status` never counts it as `synced` and the next push retries it. Closes the last gap where push accepted an identity that `offload` refuses (#144)

### Bug fixes

- **push**: re-upload a changed file as a Drive revision, and never index one the listing cannot size (#155)

## [1.12.2] - 2026-09-23

### Bug fixes

- **setup**: gitignore the scheduler's per-device state (#154)

## [1.12.1] - 2026-08-24

### Bug fixes

- **config**: set up a freshly cloned repo instead of failing on its missing device_id (#151)
- **setup**: gitignore the scheduler's per-device state (`schedule.local.json`, `schedule/`), which showed as untracked in every repo with a scheduled job; `upgrade` backfills existing repos

### Bug fixes

- **config**: set up a freshly cloned repo instead of failing on its missing device_id (#153)

### Tests

- **push**: pin the append-then-push guarantee from #144 (#152)

## [1.12.0] - 2026-08-17

### Features

- **status**: add --remote so sync state can be checked against Drive *(reverted before this release; shipped in 2.0.0)*

### Bug fixes

- **push**: verify a skipped batch instead of refusing to look at it
- **pull**: walk the parent, not the file, when --resolve names one file
- **pull**: stage downloads so an interrupted pull leaves no partial file

## [1.11.3] - 2026-08-17

### Bug fixes

- **drive**: read claimedSize/claimedDigests from the revision, not the entry

## [1.11.2] - 2026-08-14

### Bug fixes

- **drive**: stop orphaning proton-drive, name the cache-lock fault, and distinguish phantom nodes (#143)

## [1.11.1] - 2026-08-14

### Bug fixes

- **pull**: honour the configured batch_size when sizing download calls (#140)

## [1.11.0] - 2026-08-14

### Features

- **cli**: expand PATH glob patterns in protonfs itself, so a scheduled job can use one (#135)

## [1.10.2] - 2026-08-13

### Bug fixes

- **pull**: verify downloads against the local filesystem instead of trusting counts (#133)

## [1.10.1] - 2026-08-12

### Bug fixes

- **ls**: resolve a file pathspec via its parent for --remote

### Tests

- local-only per-binary version matrix (offline + auth tiers) (#126)

## [1.10.0] - 2026-07-29

### Features

- **cli**: align push/pull --resolve on a shared remote|local|both vocabulary (#125)

## [1.9.0] - 2026-07-29

### Features

- **push/pull**: `--resolve` now shares one ``remote|local|both`` vocabulary across both
  commands. On push these map to proton-drive's upload strategies (``local``→replace,
  ``remote``→skip, ``both``→keep-both); the proton-drive strategy names
  (``merge|keep-both|replace|skip``) stay accepted as synonyms. On pull, ``replace`` is
  accepted as an alias for ``remote``. This also fixes the refresh "remote-changed" hint,
  which suggested the invalid ``pull --resolve=replace`` (#124).
- **credentials store**: on a headless Linux host where the freedesktop Secret Service
  cannot be made ready, protonfs now falls back automatically to a protonfs-managed
  `pass` ([password-store](https://www.passwordstore.org/)) credentials store — generating
  a passphrase-less GPG key and initializing the store on first `auth login` — instead of
  failing to persist the proton-drive session. The choice is sticky per host. Force it with
  `PROTONFS_CREDENTIALS_STORE=keychain|pass`; `protonfs doctor` reports the active store.
  The GPG key is generated with a portable `gpg --batch --gen-key` parameter file so it
  works on the older GnuPG (2.0.x) shipped by headless targets like CentOS 7, not just
  GnuPG 2.1+. Requires proton-drive >= 0.6.0: when the active store is `pass` but an older
  proton-drive is installed (which silently ignores the store selector), `protonfs doctor`
  now fails with an explicit fix (upgrade proton-drive, switch to keychain, or downgrade
  protonfs). The supported proton-drive version matrix is documented under
  `docs/upgrading.rst`.

### Changed

- **install**: bump the pinned/default `proton-drive` binary from `0.5.0` to `0.6.0`
  (upstream stable, released 2026-07-20) and add it to the support matrix, keeping the
  `0.5.0`/`0.4.6` pins for verifiable downgrades. SHA-512 pins were produced by
  independently downloading and hashing each supported platform build (linux-x64,
  linux-arm64, darwin-x64, darwin-arm64). Upstream `0.6.0` is a non-breaking release for
  protonfs: no CLI argv or `--json` shape changes, so the wrapper is unaffected. New
  installs and `protonfs upgrade` now fetch `0.6.0`.

### Features

- **credstore**: pass credentials-store autofallback + proton-drive 0.6.0 pin (#123)

## [1.8.0] - 2026-07-26

### Features

- **schedule**: new `protonfs schedule` command to install/list/remove cron jobs that run
  push/pull on a schedule. `--add --every hourly|daily|weekly|<N>h|<N>m` (or `--cron`/
  `--at`) installs a job (with `--command push|pull|sync`, `--path`, `--resolve`, `--label`)
  and prints a short id; `--uninstall <id>` (or a `--list` index, `-U`) removes one,
  `--all` removes all; bare `schedule` lists them. Each job runs a generated
  wrapper under `flock`, with an absolute `proton-drive` path (cron has no useful PATH) and
  tuned list/transfer timeouts, logging to `.protonfs/schedule/<id>.log` — the hard-won
  requirements for reliable unattended runs, baked in.

- **push/pull**: persistent per-file hash cache (`.protonfs/hashcache.json`, gitignored).
  Under `low_io`, a file whose size+mtime matches a cached hash is not re-hashed even when
  it is not in the sync index — so a resumed or repeated push no longer re-hashes the whole
  tree (the index-based reuse only covered already-synced files). The cache is written on
  every real hash and persisted periodically, so a scan killed partway keeps most of its
  work. A stale/corrupt/wrong-schema cache is a miss, never wrong or fatal.
- **push/pull**: per-file hashing progress during the local scan (shown at `-v`), so the
  otherwise-silent multi-minute pre-upload hash of a large tree shows movement instead of
  appearing hung.
- **push/pull**: Ctrl+C during a transfer now saves index progress and exits cleanly
  (code 130) with a resumable message, instead of Click's bare `Aborted!` that discarded
  in-flight progress. Files already uploaded-and-verified stay recorded, so a re-run
  resumes rather than restarting.

### Features

- **cli**: resumable Ctrl+C for push/pull (save progress, exit 130) (#117)
- **scan**: per-file hashing progress at -v (#118)
- **scan**: persistent per-file hash cache (#119)
- **schedule**: protonfs schedule command for cron-managed push/pull (#120)

### Tests

- **schedule**: cover CLI command + fix --all removal flag

## [1.7.0] - 2026-07-24

### Features

- **push**: self-heal by adopting files already on the remote. When a file is present on
  Drive but missing from the local index (an earlier push uploaded it but was interrupted
  before saving the index), proton-drive refuses to re-upload it with a name-conflict.
  Push now verifies the remote copy matches the local file (size, and sha1 when both
  expose one) and records it in the index without re-uploading, instead of failing it on
  every run. A remote copy that differs is reported as a genuine conflict. New
  `adopted=` count in the push summary.

### Features

- **push**: self-heal by adopting files already on the remote (#116)

## [1.6.0] - 2026-07-23

### Features

- **push**: `defaults.batch_size` config (env `PROTONFS_BATCH_SIZE`) sets the number of
  files per `filesystem upload`/`download` call. Lower it on a slow or throttled link so
  each transfer call stays under `PROTONFS_TRANSFER_TIMEOUT`; a batch that times out is
  retried whole, so smaller batches also lose less work per retry.

### Bug fixes

- **drive**: the verify-after-push remote listing (`remote_identities`) now uses the
  throttle-resilient `list_with_backoff` instead of an unbounded `list`, so a throttled
  Drive is retried with bounded backoff (and fails cleanly past the retry budget) rather
  than hanging indefinitely on the post-upload verify step.

### Features

- **push**: configurable batch size + throttle-resilient verify listing (#115)

## [1.5.2] - 2026-07-23

### Bug fixes

- **push**: accept file and glob pathspecs, error on missing paths (#114)

### Style

- **status**: remove background border, widen canvas to 1200, repin version
- **status**: wrap description, revert canvas to 900, cap README img at 900px

## [1.5.1] - 2026-07-19

### Bug fixes

- **status**: inline header logo as data URI so it renders under GitHub CSP

### Documentation

- unify command reference + auto-link command mentions (#112)

### CI

- generate the status graphic from workflow results (#113)

## [1.5.0] - 2026-07-18

### Features

- protonfs completions command (shell completion for bash/zsh/fish) (#111)

### Documentation

- **config**: define operational/tuning env vars as envvar targets (#110)

## [1.4.1] - 2026-07-18

### Bug fixes

- **docs**: pin Sphinx to 8.x so the sphinx-click build passes in CI (#109)

### Documentation

- **logo**: normalize to 100x100 canvas and add tile/cutout/dark variants
- CLI/API documentation semantic layer (sphinx-click, confval/envvar, cross-refs, strict build) (#107)
- version directives across the codebase + forward rule (#108)

## [1.4.0] - 2026-07-17

### Features

- position-independent flags, readable large-transfer logs, project logo (#106)

## [1.3.0] - 2026-07-17

### Features

- layered -v verbosity, progress styles, and a rotating event log (#105)

### Documentation

- restore 100% docstrings, correct --visual sizing wording, add task-guide rows (#104)

## [1.2.0] - 2026-07-17

### Features

- **ls**: --visual treemap|waffle storage charts (#94) (#103)

### Documentation

- link task-guide "Run" commands to their reference sections + hover previews (#95)

### Tests

- **coverage**: cover doctor/setup/cli orchestration paths (#88) (#91)

## [1.1.0] - 2026-07-16

### Features

- **cli**: accept multiple pathspecs on PATH-taking commands (#92)
- **transfer**: show batch progress on interactive push/pull (#93)
- **ls**: --dirs aggregation with sizes, --state filter, --format on ls/status (#97, #94)

### Tests

- **live**: add end-to-end command workflow suite (dev-machine only)
- **pull**: single-file pathspec downloads only that file (#96 follow-up)

## [1.0.3] - 2026-07-16

### Bug fixes

- **pull**: scope pull/status to the given subpath (#96) (#98)

### Documentation

- docstring coverage 48→98%, task guide, README↔docs sync, furo fix (#89)
- add GitHub community-standards files (#90)

## [1.0.2] - 2026-07-16

### Bug fixes

- **ci**: remove workflow code injection; least-privilege GITHUB_TOKEN defaults (#87)

## [1.0.1] - 2026-07-16

### Bug fixes

- **release**: require +:<spec> directives to stand alone on their own line (#86)

## [1.0.0] - 2026-07-16

protonfs 1.0.0 — the initial stable release. The command-line surface frozen in
[`docs/stability.rst`](docs/stability.rst) — every command, option name, exit
code, config location, and environment variable documented there — is now a
stable contract for the whole `1.x` series. This entry also collects the
v0.18.0–v0.25.0 changes (released earlier the same day) that led up to it.

### Added

- `protonfs upgrade [--check] [--drive-only|--repo-only]`: upgrades the
  proton-drive binary to this release's highest supported version
  (SHA-512-verified before an atomic swap, session checked afterwards) and runs
  pending repo-state migrations. When upstream ships something newer than this
  release supports, `upgrade` says so and installs nothing — upgrading protonfs
  itself is the path to a newer proton-drive. `--check` previews everything and
  exits `0`/`1` for scripts (#66; v0.23.0).
- Explicit proton-drive support matrix per protonfs release:
  `SUPPORTED_DRIVE_VERSIONS` / `highest_supported()` / `is_supported()`, plus
  `DriveClient.drive_version()`, documented as a table in the stability page
  (#65; v0.18.0).
- Versioned repo-state migrations since 0.2.0, runnable via `protonfs upgrade`:
  index schema re-save, `device_id` relocation to `config.local.json`, and
  control-file backfill, each idempotent and probing real on-disk state. A
  `layout_version` marker in `config.local.json` records the migrated level
  (#67; v0.19.0).
- `protonfs trash list` / `protonfs trash empty`: inspect Drive's trash
  (including same-named duplicate counts — the ambiguity that can block
  `restore`) and empty it behind an explicit typed confirmation (#70; v0.22.0).
- `protonfs deinit [--dry-run] [--yes]`: clean teardown of a protonfs root —
  removes `.protonfs/` bookkeeping only, never synced payload files, and
  reports (never runs) the follow-up git steps (#71; v0.21.0).
- Throttle backoff for upload/download at parity with `list`: transient Proton
  API throttling mid-push/pull is retried with bounded exponential backoff
  instead of failing the run; new `PROTONFS_TRANSFER_TIMEOUT/RETRIES/BACKOFF/
  BACKOFF_CAP` env knobs (#69; v0.20.0).
- `protonfs doctor` now includes a pre-upgrade advisor: installed proton-drive
  version vs the support matrix, an upstream-ahead advisory, index-schema
  currency, pending migrations, and config-layering sanity, as non-fatal
  `[warn]` findings (#73; v0.24.0).
- macOS CI: `macos-latest` (arm64) and `macos-15-intel` runners now execute the
  full suite, backing the pinned darwin binaries with real coverage, with
  per-arch README badges (#72).
- Docs: `docs/upgrading.rst` — the full upgrade story (pip, binary, migrations,
  session caveat) (#68).
- `+:<spec>` release-override directives, the SemVer 2.0.0 pre-release ladder
  (`alpha` → `beta` → `rc`), and auto-generated, type-grouped release notes
  (#85; see below).

### Upgrade notes

- **Coming from any 0.x**: run `protonfs upgrade --check` inside each protonfs
  repo to preview pending repo-state migrations, then `protonfs upgrade` to
  apply them. Old repos keep working unmigrated — every consumer still migrates
  what it reads on the fly — but migrating makes the on-disk state current in
  one step. See the [Upgrading](https://will-roscoe.github.io/protonfs/upgrading.html)
  docs page.
- **Versioning from here**: 1.0.0 makes the stability contract binding — a
  breaking change to anything in `docs/stability.rst` now bumps the major
  version (the pre-1.0 demotion of breaking→minor no longer applies).

### Features

- **release**: +:<spec> version directives, prerelease ladder, generated release notes (#85)

### Documentation

- upgrade guide for protonfs upgrade + support matrix (#83)

### Tests

- **live**: poll for post-restore visibility instead of asserting at t=0 (#84)

## [0.17.0] - 2026-07-16

### Added

- `protonfs config` command plus layered config resolution: env vars >
  `.protonfs/config.local.json` (per-device, gitignored) >
  `.protonfs/config.json` (per-repo, committed) >
  `~/.config/protonfs/config.json` (global user defaults) > built-in defaults
  (#61).

### Upgrade notes

- **Config layering / `device_id` migration**: previously `device_id` lived in
  the committed `.protonfs/config.json`. It now belongs in the per-device,
  gitignored `.protonfs/config.local.json`. Existing repos keep working
  unchanged — resolution still reads `device_id` from either file (local
  wins) — and running `protonfs setup` again on an existing repo opportunistically
  migrates an embedded `device_id` from `config.json` into `config.local.json`
  for you, with no change to the resolved config. `.protonfs/.gitignore` is
  updated at the same time to ignore `config.local.json`.

## [0.16.0] - 2026-07-16

### Added

- `.protonfs/include`: a first-class allowlist file for cases the `ignore`
  pathspec can't express cleanly, e.g. re-including a few files under an
  otherwise-excluded directory (#59).

## [0.15.1] - 2026-07-16

### Fixed

- `protonfs auth status` is now implemented locally instead of forwarding to
  `proton-drive`, which had inconsistent behavior across pinned versions
  (#60).

## [0.15.0] - 2026-07-16

### Added

- CI: proton-drive pin badge and per-architecture Linux build badges (#58).

## [0.14.1] - 2026-07-16

### Fixed

- `restore`: translate original paths to `/trash` entries for
  `proton-drive >= 0.5.0`, which stopped accepting original-path restores
  (#57, regression from the 0.5.0 pin bump in #54, caught by the live
  release gate from #11).

### Upgrade notes

- **proton-drive 0.5.0 restore semantics**: upstream 0.5.0 removed
  original-path restore — `filesystem restore` now only accepts `/trash/<name>`
  paths, resolved by decrypted name with first-match-wins (node UIDs are
  rejected under `/trash`, so same-named trash entries can't be disambiguated
  by UID). protonfs handles this transparently from this version onward: it
  tries the original-path form first (so `PROTONFS_DRIVE_BIN` downgrades to
  0.4.6 keep working unchanged), falls back to resolving the `/trash` entry
  by (basename, parent UID) on newer versions, and refuses to act when a
  stale same-named trash entry would shadow the intended one rather than
  silently restoring the wrong node.

## [0.14.0] - 2026-07-16

### Added

- Install: pin proton-drive **0.5.0** for all platforms (linux-x64,
  linux-arm64, darwin-x64, darwin-arm64), each pin independently verified
  against the upstream release manifest and a downloaded binary hash. Windows
  scope for 1.0 is WSL-only — native Windows stays unsupported since
  protonfs's Secret Service keyring integration and POSIX path handling are
  untested there (#54, closes #8, #9, #10).
- CI: gate release tags on the full test matrix passing with an 80% coverage
  floor, plus a live-suite release gate for milestone/manual releases (#55,
  issue #11).

### Upgrade notes

- **proton-drive pin bump 0.4.6 -> 0.5.0**: the CLI surface protonfs uses
  (`filesystem list/upload/download/trash/restore/delete/create-folder`,
  `auth`, `version`) is unchanged between 0.4.6 and 0.5.0 except for an added
  `sharing leave` subcommand that protonfs does not use. The one behavioral
  break upstream introduced — `restore` no longer accepting original paths —
  surfaced immediately in the live release gate and is fixed transparently in
  0.14.1 (see above); no action is needed on the strength of this release
  alone if you upgrade straight to 0.14.1+.

## [0.13.0] - 2026-07-16

### Added

- `setup`/`push`: subdir-safe setup (skips the repo-wide git-LFS migration
  when the protonfs root is a subdirectory of a larger git repo rather than
  the git toplevel), LFS-exempt control files, and auto-creation of the
  configured `remote_root` on Drive (#53, closes #17, #19, #20).

### Upgrade notes

- **`.protonfs/.gitignore` and `.protonfs/.gitattributes` control files**:
  `protonfs setup` now writes `.protonfs/.gitattributes` so protonfs's own
  control files are exempt from git-LFS (a clone without an LFS pull
  previously got 130-byte pointer stubs instead of real config), and
  `.protonfs/.gitignore` so the local-only `index.json` and
  `refresh-state.json` stay untracked while `config.json` and `ignore`
  remain tracked. Both are written idempotently and preserve any
  user-added lines, so re-running `setup` on an existing repo is safe.

## [0.12.0] - 2026-07-16

### Added

- `refresh`: resumable BFS-frontier persistence, so an interrupted remote
  walk resumes from where it left off instead of restarting (#52, closes
  #33 item 2).

## [0.11.0] - 2026-07-16

### Added

- `pull`: `--resolve=remote|local|both` to control how local/remote
  divergence is resolved (#49).

## [0.10.0] - 2026-07-16

### Added

- `offload`: reclaim local disk space for tracked files already verified
  present on the remote (#51, closes #25).

## [0.9.0] - 2026-07-16

### Added

- `lfs`: detect git-LFS pointer stubs during scan/classify and never push a
  stub over real remote content (#50, closes #32).

## [0.8.0] - 2026-07-16

### Added

- `status`: distinct exit codes for clean/drift/conflict states, so scripts
  can branch on sync state without parsing output (#48, closes #7).

## [0.7.0] - 2026-07-16

### Added

- `diff`: direction-aware sync states and local-deletion detection (#47,
  closes #24).

### Docs

- `rm`: document the permanent-delete duplicate-basename limitation, plus a
  uid-probe test (#46, closes #6).

## [0.6.0]–[0.6.1] - 2026-07-16

### Added

- `locking`: an advisory repo lock held around index-mutating commands, so
  concurrent protonfs invocations against the same repo don't race on the
  index (#38, closes #2).

### Fixed

- Release pipeline: pass the version tag explicitly through `workflow_call`
  and drop a stray tag on `main`, plus disable PEP 740 attestations so the
  auto-release path can publish to PyPI (#44, #45 — follow-ups to #31).

## [0.3.1]–[0.5.0] - 2026-07-15 to 2026-07-16

Four rapid successive merges landed as separate patch/minor releases within
minutes of each other during initial hardening; grouped here as one entry.

### Added

- `index`: schema versioning and a forward migration path, so future index
  format changes don't strand existing repos (#41, closes #4).
- `refresh`: incremental persistence and throttle backoff for the remote
  walk, so a long walk survives interruption and backs off under rate
  limiting (#42, closes #33).
- `push`/`pull`: resumable, idempotent transfers via per-group persistence,
  so a batch that fails partway can be safely re-run (#43, closes #3).
- CI: auto-bump + auto-tag SemVer on merge to `main` — the automation this
  changelog process itself now plugs into (#34, closes #31).

### Fixed

- `index`: write the index atomically via a temp file + `os.replace`, so a
  crash mid-write can't corrupt it (#35, closes #1).
- `push`: verify uploads against what the remote actually reports rather
  than trusting `proton-drive`'s own counts (#36, closes #22).

## [0.3.0] - 2026-07-15

Initial hardened release. protonfs's core command surface, established over
the preceding development history and its first tagged release:

### Added

- Core commands: `config`, `index`, `ignore`, `drive` (subprocess wrapper),
  `localscan`, `diff`, `context`, `status`, `ls`, `push`, `pull`, `rm`/
  `restore`, `setup` (with git-LFS migration), `refresh`, and recursive
  `ls --remote` / `RemoteEntry` remote listing.
- `setup`: self-diagnosing proton-drive installer with auth passthrough.
- CI/release scaffolding: package CI, PyPI release workflow, docs, and a
  version badge resolved from git tags.

### Fixed

- `secretservice`: wait for `gnome-keyring` to claim the D-Bus name, making
  proton-drive usable on headless hosts.
- hatch-vcs configured to exclude local version identifiers, restoring PyPI
  compatibility.
- Assorted final-review hardening: drive-error boundary, `.gitignore`
  line-matching, git-mutation error wrapping, `pathspec` deprecation, subpath
  prune data-loss fix.

[Unreleased]: https://github.com/will-roscoe/protonfs/compare/v3.4.1...HEAD
[3.4.1]: https://github.com/will-roscoe/protonfs/compare/v3.4.0...v3.4.1
[3.4.0]: https://github.com/will-roscoe/protonfs/compare/v3.3.3...v3.4.0
[3.3.3]: https://github.com/will-roscoe/protonfs/compare/v3.3.2...v3.3.3
[3.3.2]: https://github.com/will-roscoe/protonfs/compare/v3.3.1...v3.3.2
[3.3.1]: https://github.com/will-roscoe/protonfs/compare/v3.3.0...v3.3.1
[3.3.0]: https://github.com/will-roscoe/protonfs/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/will-roscoe/protonfs/compare/v3.1.1...v3.2.0
[3.1.1]: https://github.com/will-roscoe/protonfs/compare/v3.1.0...v3.1.1
[3.1.0]: https://github.com/will-roscoe/protonfs/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/will-roscoe/protonfs/compare/v2.6.0...v3.0.0
[2.6.0]: https://github.com/will-roscoe/protonfs/compare/v2.5.1...v2.6.0
[2.5.1]: https://github.com/will-roscoe/protonfs/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/will-roscoe/protonfs/compare/v2.4.1...v2.5.0
[2.4.1]: https://github.com/will-roscoe/protonfs/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/will-roscoe/protonfs/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/will-roscoe/protonfs/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/will-roscoe/protonfs/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/will-roscoe/protonfs/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/will-roscoe/protonfs/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/will-roscoe/protonfs/compare/v1.12.3...v2.0.0
[1.12.3]: https://github.com/will-roscoe/protonfs/compare/v1.12.2...v1.12.3
[1.12.2]: https://github.com/will-roscoe/protonfs/compare/v1.12.1...v1.12.2
[1.12.1]: https://github.com/will-roscoe/protonfs/compare/v1.12.0...v1.12.1
[1.12.0]: https://github.com/will-roscoe/protonfs/compare/v1.11.3...v1.12.0
[1.11.3]: https://github.com/will-roscoe/protonfs/compare/v1.11.2...v1.11.3
[1.11.2]: https://github.com/will-roscoe/protonfs/compare/v1.11.1...v1.11.2
[1.11.1]: https://github.com/will-roscoe/protonfs/compare/v1.11.0...v1.11.1
[1.11.0]: https://github.com/will-roscoe/protonfs/compare/v1.10.2...v1.11.0
[1.10.2]: https://github.com/will-roscoe/protonfs/compare/v1.10.1...v1.10.2
[1.10.1]: https://github.com/will-roscoe/protonfs/compare/v1.10.0...v1.10.1
[1.10.0]: https://github.com/will-roscoe/protonfs/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/will-roscoe/protonfs/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/will-roscoe/protonfs/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/will-roscoe/protonfs/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/will-roscoe/protonfs/compare/v1.5.2...v1.6.0
[1.5.2]: https://github.com/will-roscoe/protonfs/compare/v1.5.1...v1.5.2
[1.5.1]: https://github.com/will-roscoe/protonfs/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/will-roscoe/protonfs/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/will-roscoe/protonfs/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/will-roscoe/protonfs/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/will-roscoe/protonfs/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/will-roscoe/protonfs/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/will-roscoe/protonfs/compare/v1.0.3...v1.1.0
[1.0.3]: https://github.com/will-roscoe/protonfs/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/will-roscoe/protonfs/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/will-roscoe/protonfs/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/will-roscoe/protonfs/compare/v0.17.0...v1.0.0
[0.17.0]: https://github.com/will-roscoe/protonfs/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/will-roscoe/protonfs/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/will-roscoe/protonfs/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/will-roscoe/protonfs/compare/v0.14.1...v0.15.0
[0.14.1]: https://github.com/will-roscoe/protonfs/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/will-roscoe/protonfs/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/will-roscoe/protonfs/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/will-roscoe/protonfs/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/will-roscoe/protonfs/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/will-roscoe/protonfs/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/will-roscoe/protonfs/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/will-roscoe/protonfs/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/will-roscoe/protonfs/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/will-roscoe/protonfs/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/will-roscoe/protonfs/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/will-roscoe/protonfs/compare/v0.3.1...v0.5.0
[0.3.1]: https://github.com/will-roscoe/protonfs/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/will-roscoe/protonfs/releases/tag/v0.3.0
</content>
