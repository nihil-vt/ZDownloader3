# Upstream merge policy

zDownloader³ is a snapshot fork of [Mister Download Manager](https://github.com/anefzaoui/misterdownloadmanager).
Upstream fixes are welcome, but no change reaches `fork` without a reviewed pull request and green
checks on the exact merge result. Run the process at least once per upstream minor release;
urgent upstream fixes may be synced sooner through the same gates.

This process blocks known build, test, lint, translation and test-removal regressions. It cannot
prove the absence of unknown bugs; conflict review and smoke tests cover that gap.

## One-time repository setup

The repository files cannot enable GitHub branch protection. Merge this policy through a reviewed
pull request first; until that happens `fork` remains unprotected. Then a maintainer must do this
once in **Settings → Rules → Rulesets → New branch ruleset**:

1. Target the `fork` branch.
2. Require a pull request before merging and require review conversations to be resolved.
3. Choose the review enforcement that fits the maintainer count:
   - **Solo maintainer (current):** require the PR and checks, then review the full diff or attach the
     agent's review report before clicking merge. Do not require a GitHub approving-review count:
     GitHub does not let a pull-request author approve their own pull request.
   - **Two or more trusted reviewers:** require one approval, require code-owner review, dismiss
     stale approvals, and require approval of the most recent reviewable push. A trusted review
     GitHub App may be added to `CODEOWNERS` if agent approval should count formally.
4. Require these status checks, using the exact names shown by GitHub Actions:
   - `ubuntu-latest` (includes the compiler-enumerated test-preservation guard)
   - `linux-arm64`
   - `translations`
   - `browser extension`
5. Require branches to be up to date before merging. GitHub's `pull_request` event checks out the
   PR merge ref, so CI tests the exact PR-plus-base result; guards compare against the event's
   immutable `pull_request.base.sha`. An advancing base makes the PR stale and requires fresh green
   checks.
6. Block force pushes and branch deletion.
7. Enforce the ruleset for administrators and do not add routine bypass actors.

GitHub's native merge queue is not available for repositories owned by personal accounts, so this
repository uses the up-to-date PR gate above. If ownership moves to an organization, a native queue
can be enabled later; that also requires restoring the `merge_group` CI trigger and using the
merge group's immutable `base_sha` for base comparisons.

`CODEOWNERS` assigns every path to `@nihil-vt` for review routing. In solo mode the maintainer
reviews before merge; an agent report is supporting evidence, not a GitHub approval. Formal
agent-only approval would require a separately authorized trusted GitHub App and an explicit
maintainer decision.

## Every upstream sync

### 1. Choose and record the upstream range

Fetch upstream and record the target commit:

```sh
git fetch upstream main
git rev-parse upstream/main
```

The original import baseline is
`1d151bede82a6c4d8ac182b279bee7d3855f9292`. The machine-readable import and last-integrated
commits are in [`tools/dev/upstream_baseline.json`](../tools/dev/upstream_baseline.json) and the
last-integrated target is also recorded in [`fork-divergence.md`](fork-divergence.md). Update both
in the same sync pull request that applies the target; a closed PR leaves `fork`'s records unchanged.

The snapshot fork and upstream have **no shared Git ancestry**. Do not start with a plain
`git merge upstream/main`: Git would treat the entire upstream tree as new and conflict with the
fork's renamed or rewritten files. Apply the upstream delta from the last integrated baseline
instead.

### 2. Create an integration branch

Never sync into `fork` directly:

```sh
git switch fork
git pull --ff-only origin fork
git switch -c chore/upstream-sync-$(git rev-parse --short upstream/main)
```

### 3. Apply the upstream delta

For a snapshot fork, create a binary patch between the last integrated upstream commit and the
new target, then apply it to the integration branch:

```sh
git diff --binary <last-integrated-upstream> upstream/main > /tmp/opencode/upstream-sync.patch
git apply --3way /tmp/opencode/upstream-sync.patch
```

Resolve conflicts on the integration branch only. For each conflict, record one decision:

- **accept upstream** — the fork had no intentional replacement;
- **keep fork** — upstream would restore a removed platform, undo identity changes, or replace a
  fork feature;
- **port manually** — both sides changed the same behavior and the fork behavior must survive.

Never resolve a conflict by deleting a fork feature or its tests just to make the patch apply.
Use [`fork-divergence.md`](fork-divergence.md) to identify the affected fork area, then inspect the
real call path and tests.

Commit the applied delta with the target hash in the message, for example:

```sh
git add -A
git commit -m "chore(upstream): sync through $(git rev-parse --short upstream/main)"
```

### 4. Review the complete change

Before opening the pull request:

```sh
git diff --stat fork...HEAD
git diff --name-status fork...HEAD
python3 tools/dev/test_guard.py --base origin/fork
python3 tools/dev/test_guard_test.py
```

The pull request must include:

- the previous and target upstream commit hashes;
- every conflict/rename/deletion decision;
- upstream tests added, renamed, removed or disabled by the target, and their disposition;
- upstream behavior intentionally not adopted;
- the affected fork customizations from `fork-divergence.md`;
- CI results;
- screenshots for UI changes;
- download/resume smoke results for engine or transfer changes;
- an updated divergence record.

Use `.github/pull_request_template.md`. An agent review should list concrete risks and missing
checks, not only say “looks good”.

### 5. Run the gates

The required automated gates are:

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
python3 tools/i18n/extract.py --check
node tools/extension/test.mjs
python3 tools/dev/test_guard.py --base origin/fork
python3 tools/dev/test_guard_test.py
```

CI runs the Rust suite on Linux x86_64 and ARM64, checks the browser extension, preserves reviewed
translations, and runs the test-preservation guard on x86_64 pull requests.

`test_guard.py` builds a compiler-enumerated inventory for the working tree and skips the base
build only when Rust, Cargo, custom-harness dependencies and doctest inputs are unchanged; every
tracked or untracked non-ignored file triggers comparison so all `include_str!` spellings and file
extensions are covered. Fixture-only edits still trigger comparison. It fails when an active test
disappears, including through deletion, rename, `#[ignore]`, removed `mod tests;`,
`autotests = false`, cfg changes or removed workspace members. Doctest identities are
line-independent active counts per rustdoc name; every file remains a trigger input. The guard protects doctest
presence, not assertion text: `cargo test` executes the content and review catches gutted checks.
Custom `harness = false` targets are tracked by the SHA-256 of the local source closure from rustc's
dependency file (root, modules and include fixtures) and are not executed a second time by the
inventory. Literal paths and symlink targets remain visible to change detection. A legitimate
replacement or custom-source/helper edit needs the reported `binary::test_name` entry with a reason
in `tools/dev/test_guard_allowlist.json` and maintainer approval. Do not add blanket exceptions.

For engine, resume, torrent, extraction or transfer changes, also run the existing end-to-end
suites explicitly and attach their results:

```sh
cargo test -p mdm-engine --test e2e --test fault --test server
cargo test -p mdm-app --test cli_json --test cli_crash
```

These use the local lab server and verify downloaded bytes, progress JSON, interruption and resume.
For UI changes, check light and dark themes, a long language and right-to-left layout. Significant
syncs should produce the Linux packages through the Release workflow before the next release.

### 6. Review and merge

1. Open the pull request against `fork`.
2. A maintainer or review agent inspects the full diff and writes the review summary.
3. The maintainer confirms the review; if formal approval is configured, the code owner approves.
   All conversations are resolved.
4. Required checks pass on the PR merge ref.
5. If `fork` advanced, update the integration branch and wait for fresh green checks.
6. Merge through GitHub only while the branch is up to date and every required check is green.

No direct push to `fork`, no force push, and no “fix forward” on the protected branch. If a
post-merge failure appears, open a revert pull request and keep the failed merge commit in history.

## After the merge

- Verify `tools/dev/upstream_baseline.json` and `fork-divergence.md` both name the merged target.
- Update `CONTRIBUTING.md`, roadmaps and `CHANGELOG.md` when the sync changes user-visible behavior.
- Keep the original import provenance in `NOTICE.md`; it describes where the fork started, not the
  latest sync.
- If the sync exposed a new fork-only file or invariant, add it to the divergence inventory and its
  protecting test in the same pull request.
